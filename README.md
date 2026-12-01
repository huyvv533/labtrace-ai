# LabTrace AI

Explore an ESP32 firmware failure one piece of evidence at a time. Compare source and serial output, test an address hypothesis, and inspect the rerun after a one-line fix.

**[Open the ESP32 demo](https://huyvv533.github.io/labtrace-ai/)** · English / Tiếng Việt

## Try the case

1. Select **Two-address probe**. Compare the firmware address with the two I²C probe results.
2. Choose **Check chip ID** to reveal the separate register read. Choose **Review fix** for the changed configuration and two sensor samples.
3. Select **Incomplete probe** or **Bus timeout**. Each illustrates a different reason to collect more evidence. Changing the input resets the replay.

The case is a hand-authored **synthetic fixture**. The address diagnosis runs deterministic rules on the source and log. The identity check and rerun replay prepared evidence. This milestone needs no model, API key, board, or account. The source shown is a focused C excerpt. Physical capture and model-based analysis of user files are planned milestones.

## Run locally

For bench captures, follow the [ESP32 + BME280 hardware runbook (Vietnamese)](hardware/bme280/README.md). Paired firmware builds and a UART recorder are available for the classic ESP32, with separate logs for the wrong-address and corrected runs.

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
