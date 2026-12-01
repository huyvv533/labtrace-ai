declare const caseData: [Incident, Resolution];
function startReplay() {
  const [incident, resolution] = caseData;
  const byId = (id: string) => document.getElementById(id)!;
  const variantSelect = byId("variant") as HTMLSelectElement;
  const stepButtons = Array.from(document.querySelectorAll<HTMLButtonElement>("[data-step]"));
  let vi = navigator.language.toLowerCase().startsWith("vi");
  let step = 0;
  let unlocked = 0;
  const t = (en: string, vn: string) => vi ? vn : en;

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
    document.documentElement.lang = vi ? "vi" : "en";
    document.querySelectorAll<HTMLElement>("[data-en]").forEach(el => {
      el.textContent = vi ? el.dataset.vi! : el.dataset.en!;
    });
    byId("language").textContent = vi ? "English" : "Tiếng Việt";
    variantSelect.setAttribute("aria-label", t("Input trace","Log đầu vào"));
    byId("steps").setAttribute("aria-label", t("Replay steps","Các bước phát lại"));
    document.querySelector(".evidence")!.setAttribute("aria-label",t("Evidence","Bằng chứng"));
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
      origin.setAttribute("aria-label", t("Show source line in ", "Xem dòng nguồn trong ") + origin.textContent);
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
      title = t("Updated address returns sensor samples", "Địa chỉ mới trả về dữ liệu cảm biến");
      description = t("In this simulated rerun, only the configured address changes. The device now acknowledges the probe, returns chip ID 0x60 and produces two readings.",
        "Trong lần chạy mô phỏng này, chỉ địa chỉ cấu hình thay đổi. Thiết bị phản hồi, trả về chip ID 0x60 và hai mẫu đo.");
    } else if (step === 1) {
      title = t("Chip ID matches the BME280", "Chip ID khớp với BME280");
      description = t("The simulated read of register 0xD0 at 0x77 returned 0x60, consistent with the Bosch datasheet. Change the configured address and inspect the rerun.",
        "Lần đọc mô phỏng thanh ghi 0xD0 tại 0x77 trả về 0x60, phù hợp với datasheet Bosch. Bước tiếp theo là đổi địa chỉ và xem log chạy lại.");
    } else if (candidate) {
      title = t("A device responds at a different address", "Có thiết bị phản hồi ở địa chỉ khác");
      description = t("Line 1 configures 0x76. The probe finds no device there, but 0x77 acknowledges. Read chip ID register 0xD0 at 0x77 to check what responded.",
        "Dòng 1 cấu hình 0x76. Lần dò không thấy thiết bị ở đó nhưng 0x77 có phản hồi. Hãy xem giá trị thanh ghi nhận dạng 0xD0 tại 0x77.");
    } else if (initial.state === "timeout") {
      title = t("The probe timed out", "Lần dò đã hết thời gian chờ");
      description = t("A timeout leaves device presence unresolved. Check SDA/SCL levels and pull-ups, then repeat the probe before changing the address.",
        "Timeout chưa cho biết thiết bị có ở địa chỉ này hay không. Kiểm tra mức tín hiệu và điện trở kéo lên SDA/SCL, sau đó dò lại.");
    } else {
      title = t("More probe evidence is needed", "Cần thêm kết quả dò");
      description = t("0x76 returned no ACK. The trace contains no probe at 0x77. Probe that address and record the result before identifying the sensor.",
        "0x76 không trả ACK. Log thiếu kết quả dò 0x77. Hãy dò địa chỉ đó và ghi lại kết quả trước khi nhận dạng cảm biến.");
    }
    byId("finding-label").textContent = [t("HYPOTHESIS","GIẢ THUYẾT"),t("IDENTIFICATION","NHẬN DẠNG"),t("SIMULATED RERUN","CHẠY LẠI MÔ PHỎNG")][step];
    byId("finding-title").textContent = title;
    byId("finding-body").textContent = description;
    byId("advance").textContent = !candidate ? t("Open complete trace","Mở log đầy đủ")
      : [t("Check chip ID","Kiểm tra chip ID"), t("Review fix","Xem bản sửa"), t("Restart replay","Xem lại từ đầu")][step];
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
  byId("language").addEventListener("click", () => { vi = !vi; render(); });
  variantSelect.addEventListener("change", reset);
  render(false);
}
if (typeof document !== "undefined") startReplay();
