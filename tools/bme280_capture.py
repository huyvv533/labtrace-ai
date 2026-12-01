"""Capture one bounded ESP32 UART run, or compare two capture folders."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import time
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
ADDRESSES = {"before": "0x76", "after": "0x77", "baseline": "0x77"}
START = "LABTRACE BEGIN "
END = "LABTRACE END result="


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_kit(folder):
    image_hash = digest((folder / "firmware.bin").read_bytes())
    if (folder / "firmware.sha256").read_text().split() != [image_hash, "firmware.bin"]:
        raise ValueError("Firmware image checksum mismatch")
    elf = (folder / "elf.sha256").read_text().strip()
    revision = (folder / "revision.txt").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{64}", elf) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid build identity in the firmware kit")
    return {"image_sha256": image_hash, "elf_sha256": elf, "revision": revision}


def validate(raw, phase, elf):
    lines = raw.decode("utf-8", "replace").splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(START)]
    if len(starts) != 1:
        raise ValueError("Expected one complete boot frame. Check reset and baud rate.")
    frame = lines[starts[0]:]
    address = ADDRESSES[phase]
    header = f"{START}address={address} target=esp32 sda=21 scl=22 sdk="
    if not re.fullmatch(re.escape(header) + r"v5\.4\.3[^ ]* elf=" + re.escape(elf), frame[0]):
        raise ValueError("Wrong variant, SDK, wiring declaration or ELF identity")
    # The ESP-IDF driver can also emit diagnostics. Only the fixture application
    # owns these exact prefixes. Check their order and preserve all bytes on disk.
    evidence = [s for s in frame[1:] if s.startswith(("probe ", "read ", "sample ", END))]
    expected = ["probe 0x76 -> ESP_ERR_NOT_FOUND", "probe 0x77 -> ESP_OK"]
    if phase == "before":
        if evidence != expected + [END + "ESP_ERR_NOT_FOUND"]:
            raise ValueError("The observed run does not establish the planned address failure")
        return
    if (len(evidence) != 6 or evidence[:3] != expected + ["read 0x77 reg 0xD0 -> 0x60"]
            or evidence[-1] != END + "ESP_OK"):
        raise ValueError("Incomplete probe, chip identity or conversion evidence")
    for number, sample in enumerate(evidence[3:5], 1):
        match = re.fullmatch(rf"sample {number} temp_adc=(\d+) humidity_adc=(\d+)", sample)
        if not match:
            raise ValueError(f"Missing ADC sample {number}")
        temp, hum = map(int, match.groups())
        if temp > 0xfffff or hum > 0xffff or temp == 0x80000 or hum == 0x8000:
            raise ValueError(f"Invalid ADC sample {number}")


def capture(args):
    import serial
    kit = read_kit(args.kit)
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=args.phase + "-", dir=args.out))
    print(f"Capture folder: {folder}", flush=True)
    meta = dict(kit, phase=args.phase, board=args.board, module=args.module, port=args.port,
                utc=datetime.now(timezone.utc).isoformat(), status="incomplete")
    raw_path = folder / "uart.log"
    try:
        with raw_path.open("xb") as stream, serial.Serial(port=None, baudrate=115200, timeout=0.5) as uart:
            uart.port = args.port
            uart.dtr = False
            uart.rts = False
            uart.open()
            uart.reset_input_buffer()
            print("Capture ready. Press EN on the ESP32 once.", flush=True)
            deadline = time.monotonic() + 60
            pending = b""
            while time.monotonic() < deadline:
                chunk = uart.read_until(b"\n", size=4096)
                stream.write(chunk)
                pending += chunk
                if pending.endswith(b"\n"):
                    if pending.startswith(END.encode()):
                        break
                    pending = b""
            else:
                raise ValueError("Timed out before the end marker. Raw bytes retained.")
        validate(raw_path.read_bytes(), args.phase, kit["elf_sha256"])
        meta["status"] = "matched"
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        meta["error"] = str(exc) or "Interrupted"
        raise
    finally:
        meta["uart_sha256"] = digest(raw_path.read_bytes()) if raw_path.exists() else None
        (folder / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print("Observed UART matches the expected evidence.")


def compare(before, after):
    runs = []
    for phase, folder in [("before", before), ("after", after)]:
        meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        raw = (folder / "uart.log").read_bytes()
        if meta["status"] != "matched" or meta["phase"] != phase or digest(raw) != meta["uart_sha256"]:
            raise ValueError(f"{phase} capture is incomplete, modified or mislabeled")
        validate(raw, phase, meta["elf_sha256"])
        runs.append(meta)
    first, second = runs
    for key in ("revision", "board", "module"):
        if first[key] != second[key]:
            raise ValueError(f"Capture pair differs in {key}")
    if first["elf_sha256"] == second["elf_sha256"] or first["image_sha256"] == second["image_sha256"]:
        raise ValueError("The before and after builds must differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="list serial ports without opening them")
    take = sub.add_parser("record", help="record one physical UART run")
    take.add_argument("phase", choices=ADDRESSES)
    for name in ("port", "board", "module"):
        take.add_argument("--" + name, required=True)
    take.add_argument("--kit", type=Path, required=True)
    take.add_argument("--out", type=Path, default=ROOT / ".build" / "bme280-captures")
    pair = sub.add_parser("compare", help="verify saved before/after logs and build identity")
    pair.add_argument("before", type=Path)
    pair.add_argument("after", type=Path)
    args = parser.parse_args()
    if args.cmd == "ports":
        from serial.tools import list_ports
        devices = list(list_ports.comports())
        for device in devices:
            print(device.device, device.description)
        if not devices:
            print("No serial ports enumerated.")
    elif args.cmd == "record":
        capture(args)
    else:
        compare(args.before, args.after)
        print("Pair matches the planned address change and both recorded outcomes.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, ImportError) as problem:
        sys.exit(str(problem))
