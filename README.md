# LabTrace AI

Explore an ESP32 firmware failure one piece of evidence at a time. Compare source and serial output, test an address hypothesis, and inspect the rerun after a one-line fix.

**[Open the ESP32 demo](https://huyvv533.github.io/labtrace-ai/)**

## Try the case

1. Select **Two-address probe**. Compare the firmware address with the two I²C probe results.
2. Choose **Check chip ID** to reveal the separate register read. Choose **Review fix** for the changed configuration and two sensor samples.
3. Select **Incomplete probe** or **Bus timeout**. Each illustrates a different reason to collect more evidence. Changing the input resets the replay.

The case is a hand-authored **synthetic fixture**. The address diagnosis runs deterministic rules on the source and log. The identity check and rerun replay prepared evidence. The demo needs no model, API key, board, or account.

## Analyze your own firmware and log

From the repository root, use Python 3.10 or later. This example analyzes the bench firmware against a synthetic UART log and opens a standalone English report:

```sh
python -m labtrace analyze --firmware hardware/bme280/main/sensor.c --log cases/esp32-bme280/example-boot.log --open
```

Replace the paths with your own UTF-8 C/C++ source, headers or configuration files and a UART text log from one boot. Supply multiple files after `--firmware`. To use the command from any directory, install the checkout with `python -m pip install .`, then run:

```sh
labtrace analyze --firmware main.c sensor.h --log boot.log --output incident.html --open
```

Each citation opens the original numbered line in an embedded snapshot. The report includes the full selected files and their SHA-256 hashes. Review it before sharing. Omit `--open` for headless use. Omitting `--output` creates a new, uniquely named HTML file in the current directory.

The offline check recognizes literal `BME280_ADDR` definitions, LabTrace boot headers, ESP-IDF-style `probe 0x76 -> ESP_ERR_NOT_FOUND` lines, chip-ID reads and common ESP32 panic signatures. Macro expansion, compiled binaries and arbitrary SDK log formats need additional evidence. A missing probe, timeout, conflicting configuration or multiple boots produces a next measurement to try.

### Optional model analysis

For a different firmware problem, run a local [Ollama](https://docs.ollama.com/api/chat) service with an installed model. Preview the selected filenames, line IDs and exact text first. Replace `MODEL_NAME` with your installed model name:

```sh
labtrace analyze --firmware main.c sensor.h --log boot.log --preview
labtrace analyze --firmware main.c sensor.h --log boot.log --model MODEL_NAME --open
```

Only `--model` sends the numbered snapshots to the Ollama service at `127.0.0.1:11434`. Model input is limited to 32,000 serialized characters. Each model citation must reference a real line and quote text from it. The report labels the interpretation as a hypothesis. If the service fails or its citations do not match, the CLI saves the offline report, explains the failure and exits with code 1. Input or output errors exit with code 2.

## Run locally

For bench captures, follow the [ESP32 + BME280 hardware runbook](hardware/bme280/README.md). Paired firmware builds and a UART recorder are available for the classic ESP32, with separate logs for the wrong-address and corrected runs.

Open **docs/index.html** in a browser, including offline. It is a self-contained build. To edit or run tests, install Node.js 22+ and use:

```sh
npm ci
npm test
```

The TypeScript viewer and its styles live in **viewer/**. **cases/esp32-bme280/incident.json** contains only initial evidence. **resolution.json** holds the identity check and post-fix evidence. **npm run build** packages both into the portable viewer. GitHub Pages serves **main /docs**.

## Contributing

Try the three inputs first. For a hardware reproduction, include the board and breakout revision, ESP-IDF version, SDA/SCL wiring, observed addresses, firmware revision and separate before/after logs. Remove private details from captures and identify the capture as measured or simulated. Include the permission to redistribute any contributed fixture.

[Bosch BME280 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf) · [Espressif I²C probe API](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32/api-reference/peripherals/i2c.html)

MIT licensed. See [LICENSE](LICENSE).
