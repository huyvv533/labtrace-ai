# Capture BME280 logs on an ESP32 DevKit

Use a **classic ESP32** (such as an ESP32-WROOM-32 DevKit), a 3.3 V-compatible BME280 breakout, and a USB data cable. Both firmware images use the same source and ESP-IDF 5.4.3. The build setting `BME280_ADDR` selects the sensor address the application uses.

## Wire the sensor and identify the board

Disconnect power before wiring. Check the pinout for your breakout revision, including the address jumper and any onboard pull-up resistors.

| ESP32 | BME280 |
|---|---|
| 3V3 / GND | 3.3 V supply input for the breakout / common ground |
| GPIO21 | SDA or SDI |
| GPIO22 | SCL or SCK |
| 3V3 (VDDIO) | Pull CSB high to select I²C and SDO high to select the 7-bit address `0x77`. |

If the breakout straps SDO onboard, follow its documentation to set the address jumper. SDA and SCL need pull-ups to 3.3 V. Connect one sensor to the bus for this case. Record the board model, breakout model, pin assignments, jumper settings and pull-up configuration before the first run. Use the same setup for all three captures. [Bosch BME280 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf) · [ESP-IDF I²C](https://docs.espressif.com/projects/esp-idf/en/v5.4.3/esp32/api-reference/peripherals/i2c.html)

Open PowerShell at the repository root. Set up the Python environment once, then list the available ports.

```powershell
python -m venv .build/bme280-env
$py = '.\.build\bme280-env\Scripts\python.exe'
& $py -m pip install pyserial==3.5 esptool==4.8.1
& $py tools/bme280_capture.py ports
```

Run the port listing again after plugging in the board. Select the COM port that appeared. Close any serial monitor using it, enter the details from your hardware when prompted, and check the chip identity before flashing.

```powershell
$port = Read-Host 'USB COM port for the board'
$board = Read-Host 'ESP32 DevKit model and revision'
$module = Read-Host 'BME280 breakout model and SDO/CSB settings'
& $py -m esptool --port $port chip_id
```

## Download and verify both firmware images

Download both artifacts from the same successful workflow run. Extract them into `.build/bme280-kits/esp32-bme280-0x76` and `.build/bme280-kits/esp32-bme280-0x77`. Each directory contains `firmware.bin`, `firmware.sha256`, `elf.sha256` and `revision.txt`. Verify that the revisions match and that each image has the expected checksum before flashing. [BME280 firmware builds](https://github.com/huyvv533/labtrace-ai/actions/workflows/bme280.yml)

```powershell
$bad = '.build/bme280-kits/esp32-bme280-0x76'
$good = '.build/bme280-kits/esp32-bme280-0x77'
if ((Get-Content "$bad/revision.txt") -ne (Get-Content "$good/revision.txt")) { throw 'Different source revisions' }
foreach ($kit in @($bad, $good)) {
    $hash = (Get-FileHash -Algorithm SHA256 "$kit/firmware.bin").Hash
    if ($hash -ne ((Get-Content "$kit/firmware.sha256") -split '\s+')[0]) { throw "Checksum mismatch: $kit" }
}
```

## Capture all three runs on the same hardware

The flash command writes a merged image at offset zero, including the bootloader, partition table and application. Use a spare classic ESP32 that you can overwrite, or back up its flash first. Power-cycle the setup before the baseline so the sensor starts in its default state. For each run, wait for esptool to finish successfully, then **press EN once when the recorder displays “Capture ready.”** Keep the power supply, wiring and jumpers in place between builds.

1. **Baseline.** Flash the `0x77` image to verify the hardware and chip ID before introducing the fault.
2. **Before.** Flash the image configured for the wrong address. Expect a NACK at `0x76`, an ACK at `0x77`, and a final result of `ESP_ERR_NOT_FOUND`.
3. **After.** Flash the `0x77` image again. Expect the same probe results, a successful read of chip ID `0x60` from register `0xD0` at `0x77`, and two separate conversions. The log records raw temperature and humidity ADC counts. The two conversions can yield identical values.

```powershell
function Record-LabTrace($phase, $kit) {
    & $py -m esptool --chip esp32 --port $port write_flash 0x0 "$kit/firmware.bin"
    if ($LASTEXITCODE -ne 0) { throw 'Flash failed' }
    & $py tools/bme280_capture.py record $phase --port $port --board $board --module $module --kit $kit
    if ($LASTEXITCODE -ne 0) { throw 'Inspect the retained UART log and metadata before continuing' }
}
Record-LabTrace baseline $good
Record-LabTrace before $bad
Record-LabTrace after $good
```

Each run gets its own directory under `.build/bme280-captures/`. The recorder saves the original UART bytes in `uart.log`. The accompanying `metadata.json` records the UTC timestamp, board and module details you entered, source revision, ELF, image and log hashes, and capture status. If you change the wiring, board or module, capture a new pair. Keep logs from timeouts, unexpected chip IDs, mismatched images or interrupted captures for troubleshooting.

Compare the before and after runs using the exact directory names printed by the recorder in place of the placeholders below.

```powershell
& $py tools/bme280_capture.py compare '.build/bme280-captures/before-…' '.build/bme280-captures/after-…'
```

Review both logs before publishing them. The comparison checks the log contents and metadata. The operator confirms that both runs used the same hardware. The browser demo uses simulated data until a measured pair has been reviewed and approved.

## Rebuild from source

From this directory, run the following commands in an ESP-IDF 5.4.3 shell.

```sh
idf.py -B build-before -D IDF_TARGET=esp32 -D BME280_ADDR=0x76 build
idf.py -B build-after -D IDF_TARGET=esp32 -D BME280_ADDR=0x77 build
```

The firmware workflow also packages the images and hashes used by the recorder. To test the recorder with simulated logs, run `python -m unittest discover -s tests -p test_bme280_capture.py` from the repository root.
