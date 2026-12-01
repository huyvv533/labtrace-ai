declare const caseData: [Incident, Resolution];
function startReplay() {
  const [incident, resolution] = caseData;
  const byId = (id: string) => document.getElementById(id)!;
  const variantSelect = byId("variant") as HTMLSelectElement;
  const stepButtons = Array.from(document.querySelectorAll<HTMLButtonElement>("[data-step]"));
  let step = 0;
  let unlocked = 0;

  function row(text: string, number: string, style = "") {
    const line = document.createElement("div");
    line.className = "row " + style;
    const label = document.createElement("em");
    label.textContent = number;
    line.append(label, document.createTextNode(text));
    return line;
  }

  function render(announce = true) {
    const variant = variantSelect.value as Variant;
    const initial = diagnose(incident.source, incident.runs[variant]);
    const candidate = initial.state === "candidate";
    const fixed = step === 2;
    const logs = step === 0 ? incident.runs[variant] : fixed ? resolution.after : resolution.verification;
    stepButtons.forEach((button, i) => {
      button.disabled = i > unlocked;
      if (i === step) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
    });
    const sourceLines = (fixed ? resolution.fixedSource : incident.source).flatMap((line, i) => {
      if (fixed && line !== incident.source[i])
        return [row("− " + incident.source[i], String(i + 1), "del"), row("+ " + line, String(i + 1), "add")];
      return [row(line, String(i + 1), i === initial.sourceLine ? "hit" : "")];
    });
    byId("source").replaceChildren(...sourceLines);
    byId("logs").replaceChildren(...logs.map((line, i) => row(line, String(i + 1),
      /ERR_/.test(line) ? "bad" : /ESP_OK|0x60|sample/.test(line) ? "hit" : "")));
    byId("log-name").textContent = ["boot.log", "identify.log", "fixed.log"][step];
    const shownProbes = fixed ? diagnose(resolution.fixedSource, logs).probes : initial.probes;
    byId("trace").replaceChildren(...shownProbes.map(p => {
      const el = document.createElement("div");
      el.className = "track";
      el.dataset.result = p.result;
      const addr = document.createElement("span");
      addr.textContent = "0x" + p.address.toString(16).toUpperCase();
      const bus = document.createElement("div");
      bus.className = "bus";
      const origin = document.createElement("button");
      origin.type = "button";
      origin.textContent = (fixed ? "fixed.log" : "boot.log") + " · L" + (p.line + 1);
      origin.setAttribute("aria-label", "Show source line in " + origin.textContent);
      origin.addEventListener("click", () => {
        if (step === 1) { step = 0; render(); }
        const line = byId("logs").children[p.line] as HTMLElement;
        line.tabIndex = -1;
        line.focus();
      });
      bus.append(origin);
      const result = document.createElement("span");
      result.textContent = p.result === "ESP_OK" ? "ACK" : p.result === "ESP_ERR_TIMEOUT" ? "TIMEOUT" : "NACK";
      el.append(addr, bus, result);
      return el;
    }));
    let title: string, description: string;
    if (fixed) {
      title = "Updated address returns sensor samples";
      description = "In this simulated rerun, only the configured address changes. The device now acknowledges the probe, returns chip ID 0x60 and produces two readings.";
    } else if (step === 1) {
      title = "Chip ID matches the BME280";
      description = "The simulated read of register 0xD0 at 0x77 returned 0x60, consistent with the Bosch datasheet. Change the configured address and inspect the rerun.";
    } else if (candidate) {
      title = "A device responds at a different address";
      description = "Line 1 configures 0x76. The probe finds no device there, but 0x77 acknowledges. Read chip ID register 0xD0 at 0x77 to check what responded.";
    } else if (initial.state === "timeout") {
      title = "The probe timed out";
      description = "A timeout leaves device presence unresolved. Check SDA/SCL levels and pull-ups, then repeat the probe before changing the address.";
    } else {
      title = "More probe evidence is needed";
      description = "0x76 returned no ACK. The trace contains no probe at 0x77. Probe that address and record the result before identifying the sensor.";
    }
    byId("finding-label").textContent = ["HYPOTHESIS","IDENTIFICATION","SIMULATED RERUN"][step];
    byId("finding-title").textContent = title;
    byId("finding-body").textContent = description;
    byId("advance").textContent = !candidate ? "Open complete trace"
      : ["Check chip ID", "Review fix", "Restart replay"][step];
    if (announce) byId("status").textContent = title;
  }
  function reset() { step = 0; unlocked = 0; render(); }
  stepButtons.forEach((button, i) => button.addEventListener("click", () => { step = i; render(); }));
  byId("advance").addEventListener("click", () => {
    if (variantSelect.value !== "mismatch") { variantSelect.value = "mismatch"; reset(); return; }
    if (step === 2) { reset(); return; }
    step++;
    unlocked = Math.max(unlocked, step);
    render();
  });
  variantSelect.addEventListener("change", reset);
  render(false);
}
if (typeof document !== "undefined") startReplay();
