"""Offline ESP32 findings. Every citation is a one-based snapshot line."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


@dataclass
class Snapshot:
    key: str
    name: str
    sha256: str
    lines: list[str]

    @classmethod
    def read(cls, key: str, path: Path, *, uart: bool = False):
        data = path.read_bytes()
        if b"\0" in data and not uart:
            raise ValueError(f"{path.name}: select firmware source text, not a binary image")
        try:
            text = data.decode("utf-8-sig", errors="replace" if uart else "strict")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{path.name}: firmware source must be UTF-8 text") from exc
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.removesuffix("\n").split("\n") if normalized else []
        return cls(key, path.name, hashlib.sha256(data).hexdigest(), lines)

    def numbered(self):
        return ((f"{self.key}-L{i}", s) for i, s in enumerate(self.lines, 1))


@dataclass
class Finding:
    title: str
    detail: str
    next_check: str
    refs: list[str]


ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
PROBE = re.compile(r"\bprobe (0x[\da-f]+) -> (ESP_OK|ESP_ERR_NOT_FOUND|ESP_ERR_TIMEOUT)$", re.I)
CHIP = re.compile(r"\bread (0x[\da-f]+) reg 0xd0 -> (0x[\da-f]{2})$", re.I)
DEFINE = re.compile(r"^\s*#\s*define\s+BME280_ADDR\s+\(?\s*(0x[\da-f]+|\d+)\s*\)?[uUlL]*\s*$", re.I)
HEADER = re.compile(r"^LABTRACE BEGIN address=(0x[\da-f]+)\b", re.I)


def diagnose(sources: list[Snapshot], log: Snapshot) -> Finding:
    lines = [(ref, ANSI.sub("", line).strip()) for ref, line in log.numbered()]
    markers = [i for i, (_, s) in enumerate(lines) if s.startswith("LABTRACE BEGIN")]
    boots = [i for i, (_, s) in enumerate(lines) if re.match(r"(?:rst:0x|ESP-ROM:)", s, re.I)]
    boot_types = [lines[i][1].split(":", 1)[0].lower() for i in boots]
    if len(markers) > 1 or (not markers and len(set(boot_types)) != len(boot_types)):
        return Finding("Multiple boots in one log", "Probe results from different boots cannot establish one address mismatch.",
                       "Select one boot and analyze it separately.", [lines[i][0] for i in (markers or boots)[:4]])
    config = []
    if markers:
        lines = lines[markers[0]:]
        end = next((i for i, (_, s) in enumerate(lines[1:], 1)
                    if s.startswith(("LABTRACE END", "rst:0x", "ESP-ROM:"))), len(lines))
        lines = lines[:end]
        header = HEADER.match(lines[0][1])
        if header:
            config.append((lines[0][0], int(header[1], 16)))
    elif boots:
        lines = lines[boots[-1]:]

    context = []
    conditional = []
    for source in sources:
        # Elide C comments without moving line boundaries.
        clean = re.sub(r"/\*[\s\S]*?(?:\*/|$)|//[^\n]*", lambda m: " " + "\n" * m[0].count("\n"), "\n".join(source.lines))
        depth = 0
        for i, line in enumerate(clean.split("\n"), 1):
            ref = f"{source.key}-L{i}"
            if re.match(r"^\s*#\s*(if|ifdef|ifndef)\b", line):
                depth += 1
            if re.match(r"^\s*#\s*endif\b", line):
                depth = max(0, depth - 1)
            match = DEFINE.fullmatch(line)
            if match:
                literal = match[1]
                if depth or re.fullmatch(r"0\d+", literal):
                    conditional.append(ref)
                else:
                    config.append((ref, int(literal, 0)))
            elif re.search(r"\bBME280_ADDR\b", line) and len(context) < 2:
                context.append(ref)

    addrs = {addr for _, addr in config}
    cfg_refs = [ref for ref, _ in config]
    if conditional and not markers:
        return Finding("Active build configuration needed", "The source contains an address definition that requires build context.",
                       "Capture the configured address at boot or supply the active preprocessed source.", cfg_refs + conditional)
    if len(addrs) > 1:
        return Finding("Conflicting address settings", "The supplied build and source evidence contains different address values.",
                       "Check the active preprocessor definitions and capture the boot header from the flashed build.", cfg_refs)

    addr = next(iter(addrs), None)
    probes = [(ref, int(m[1], 16), m[2].upper()) for ref, s in lines if (m := PROBE.search(s))]
    chips = [(ref, int(m[1], 16), int(m[2], 16)) for ref, s in lines if (m := CHIP.search(s))]
    faults = [(ref, s) for ref, s in lines if re.search(r"Guru Meditation Error|Brownout detector was triggered|Task watchdog got triggered|panic'ed", s, re.I)]
    if addr is None or not probes:
        if faults:
            return Finding("Runtime fault reported", "The log contains a runtime fault signature. Its underlying cause is unresolved.",
                           "Capture a complete boot and decode the backtrace against the ELF from that build.", [r for r, _ in faults[:5]])
        return Finding("More evidence needed", "A usable configured address and a matching I²C probe trace are needed for the offline address check.",
                       "Include the active BME280_ADDR definition or LABTRACE BEGIN header and the probe return codes for both addresses.",
                       cfg_refs + context + [p[0] for p in probes[:4]])
    targets = [(r, result) for r, a, result in probes if a == addr]
    other = 0x77 if addr == 0x76 else 0x76
    alternate = [(r, result) for r, a, result in probes if a == other and addr in (0x76, 0x77)]
    refs = cfg_refs + context
    for group in (targets, alternate):
        first_by_result = {}
        for ref, result in group:
            first_by_result.setdefault(result, ref)
        refs.extend(first_by_result.values())
    states = {s for _, s in targets}
    if len(states) > 1 or len({s for _, s in alternate}) > 1:
        return Finding("Inconsistent probe results", "An address produced different responses in the selected trace.",
                       "Repeat both probes on one boot and inspect bus stability.", refs)
    if "ESP_ERR_TIMEOUT" in states:
        return Finding("Configured probe timed out", f"The transfer to 0x{addr:02X} timed out; device presence is unresolved.",
                       "Check SDA/SCL levels and pull-ups, then repeat the probe.", refs)
    if "ESP_OK" in states:
        ids = [(r, value) for r, a, value in chips if a == addr]
        if ids:
            values = {v for _, v in ids}
            title = "Chip ID matches the BME280" if values == {0x60} else "Unexpected chip identity"
            return Finding(title, f"The configured address acknowledged. Observed chip ID values: {', '.join(hex(v) for v in sorted(values))}.",
                           "Check the part marking and compare register 0xD0 with the sensor datasheet before evaluating sample output.",
                           refs + [r for r, _ in ids[:8]])
        return Finding("Configured address responds", f"An I²C device acknowledged at 0x{addr:02X}.",
                       "Read register 0xD0 to check the identity of the responding device.", refs)
    if "ESP_ERR_NOT_FOUND" in states and any(s == "ESP_OK" for _, s in alternate):
        return Finding("Possible I²C address mismatch", f"The configuration selects 0x{addr:02X}. Its probe returned no ACK, while 0x{other:02X} acknowledged.",
                       f"Read register 0xD0 at 0x{other:02X}. A BME280 should return 0x60.", refs)
    return Finding("More probe evidence needed", f"The trace does not establish an address mismatch for 0x{addr:02X}.",
                   "Collect both address probes on the same boot, including each return code.", refs)
