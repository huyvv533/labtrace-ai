type Variant = "mismatch" | "partial" | "timeout";
type Incident = {
  schemaVersion: 1; provenance: "synthetic"; board: string;
  source: string[]; runs: Record<Variant, string[]>;
};
type Resolution = {
  schemaVersion: 1; provenance: "synthetic";
  verification: string[]; fixedSource: string[]; after: string[];
};
type Evidence = {line: number; address: number; result: string};
type Diagnosis = {state: "candidate" | "timeout" | "incomplete" | "responding"; probes: Evidence[]; configured: number | null; sourceLine: number};

// Stage one only accepts incident evidence. The answer and later reads are separate inputs.
function diagnose(source: string[], log: string[]): Diagnosis {
  const sourceLine = source.findIndex(line => /^\s*#define\s+BME280_ADDR\s+(0x[\da-f]+)\s*$/i.test(line));
  const configured = sourceLine < 0 ? null : Number(source[sourceLine].trim().split(/\s+/)[2]);
  const probes: Evidence[] = [];
  log.forEach((text, line) => {
    const m = text.match(/\bprobe (0x[\da-f]+) -> (ESP_OK|ESP_ERR_NOT_FOUND|ESP_ERR_TIMEOUT)\s*$/i);
    if (m) probes.push({line, address: Number(m[1]), result: m[2].toUpperCase()});
  });
  const targeted = probes.filter(p => p.address === configured);
  let state: Diagnosis["state"] = "incomplete";
  if (targeted.some(p => p.result === "ESP_ERR_TIMEOUT")) state = "timeout";
  else if (targeted.some(p => p.result === "ESP_OK")) state = "responding";
  else if (targeted.some(p => p.result === "ESP_ERR_NOT_FOUND")
      && probes.some(p => p.result === "ESP_OK" && p.address === (configured === 0x76 ? 0x77 : 0x76))
      && (configured === 0x76 || configured === 0x77)) state = "candidate";
  return {state, probes, configured, sourceLine};
}
