import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

module_path = Path(__file__).resolve().parents[1] / "tools/bme280_capture.py"
spec = importlib.util.spec_from_file_location("capture", module_path)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def trace(phase, elf):
    lines = [
        f"LABTRACE BEGIN address={capture.ADDRESSES[phase]} target=esp32 sda=21 scl=22 sdk=v5.4.3 elf={elf}",
        "probe 0x76 -> ESP_ERR_NOT_FOUND",
        "probe 0x77 -> ESP_OK",
    ]
    if phase == "before":
        lines.append("LABTRACE END result=ESP_ERR_NOT_FOUND")
    else:
        lines.extend(["read 0x77 reg 0xD0 -> 0x60", "sample 1 temp_adc=500200 humidity_adc=26000",
                      "sample 2 temp_adc=500201 humidity_adc=26001", "LABTRACE END result=ESP_OK"])
    return ("\r\n".join(lines) + "\r\n").encode()


class TestCapture(unittest.TestCase):
    def test_missing_and_contradictory_evidence(self):
        elf = "a" * 64
        good = trace("after", elf)
        for raw in [good + good, good.replace(b"0x60", b"0x58"),
                    good.replace(b"ESP_ERR_NOT_FOUND", b"ESP_ERR_TIMEOUT"),
                    good.replace(b"temp_adc=500201", b"temp_adc=524288"),
                    good[:good.index(b"LABTRACE END")], good.replace(b"sample 2", b"sample 1"),
                    good.replace(elf.encode(), b"0" * 64)]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                capture.validate(raw, "after", elf)

    def test_serial_fixtures_preserve_bytes_pair_and_failed_attempt(self):
        # Exercise the recorder from open to close using a simulated serial device.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = []
            for phase in ("before", "after", "after"):
                elf = ("a" if phase == "before" else "b") * 64
                image = phase.encode()
                (root / "firmware.bin").write_bytes(image)
                (root / "firmware.sha256").write_text(capture.digest(image) + "  firmware.bin")
                (root / "revision.txt").write_text("c" * 40)
                (root / "elf.sha256").write_text(elf)
                raw = b"Boot\xff\r\n" + trace(phase, elf)
                if len(saved) == 2:
                    raw = raw.replace(b"0x60", b"0x58")
                port = mock.MagicMock()
                port.__enter__.return_value = port
                src = io.BytesIO(raw)
                port.read_until.side_effect = lambda ending, size: src.readline(size)
                args = SimpleNamespace(kit=root, phase=phase, board="fixture", module="fixture",
                                       port="test", out=root / "captures")
                previous = set(args.out.glob("*"))
                with mock.patch.dict("sys.modules", serial=SimpleNamespace(Serial=lambda **kw: port)):
                    if len(saved) == 2:
                        with self.assertRaises(ValueError):
                            capture.capture(args)
                    else:
                        capture.capture(args)
                folder, = set(args.out.glob("*")) - previous
                self.assertEqual((folder / "uart.log").read_bytes(), raw)
                saved.append(folder)
            capture.compare(saved[0], saved[1])
            with self.assertRaises(ValueError):
                capture.compare(saved[0], saved[2])
            (saved[1] / "uart.log").write_bytes(b"altered")
            with self.assertRaises(ValueError):
                capture.compare(saved[0], saved[1])

    def test_timeout_retains_partial_record(self):
        elf = "a" * 64
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = SimpleNamespace(kit=folder, phase="before", board="B", module="M",
                                   port="test", out=folder)
            port = mock.MagicMock()
            port.__enter__.return_value = port
            port.read_until.return_value = b"LABTRACE BE"
            with mock.patch.dict("sys.modules", serial=SimpleNamespace(Serial=lambda **kw: port)), \
                    mock.patch.object(capture, "read_kit", return_value={"elf_sha256": elf}), \
                    mock.patch.object(capture.time, "monotonic", side_effect=[0, 1, 61]), \
                    self.assertRaises(ValueError):
                capture.capture(args)
            result, = folder.iterdir()
            self.assertEqual((result / "uart.log").read_bytes(), b"LABTRACE BE")
            self.assertEqual(json.loads((result / "metadata.json").read_text())["status"], "incomplete")


if __name__ == "__main__":
    unittest.main()
