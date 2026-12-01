# Thu log BME280 trên ESP32 DevKit

Dùng một ESP32 **classic** (ví dụ DevKit dùng ESP32-WROOM-32), một breakout BME280 tương thích mức 3,3 V và cáp USB có dữ liệu. Hai ảnh firmware build từ cùng source bằng ESP-IDF 5.4.3. Tham số biên dịch `BME280_ADDR` chọn địa chỉ ứng dụng.

## Nối dây và xác nhận board

Ngắt nguồn trước khi nối. Kiểm tra pinout đúng phiên bản breakout, đặc biệt là jumper chọn địa chỉ và các điện trở kéo lên có sẵn.

| ESP32 | BME280 |
|---|---|
| 3V3 / GND | Nguồn 3,3 V phù hợp breakout / GND chung |
| GPIO21 | SDA hoặc SDI |
| GPIO22 | SCL hoặc SCK |
| 3V3 (VDDIO) | CSB ở mức cao để dùng I²C, SDO ở mức cao để chọn địa chỉ 7-bit `0x77` |

Dùng jumper theo tài liệu module nếu SDO đã được nối cứng. SDA/SCL cần điện trở kéo lên 3,3 V. Chỉ nối một cảm biến vào bus cho ca này. Ghi lại tên board, mã breakout, chân, jumper và loại pull-up. Giữ nguyên chúng trong suốt phép thử. [Bosch BME280 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf) · [ESP-IDF I²C](https://docs.espressif.com/projects/esp-idf/en/v5.4.3/esp32/api-reference/peripherals/i2c.html)

Từ thư mục gốc repo, dùng PowerShell. Phần chuẩn bị môi trường chỉ cần chạy một lần:

```powershell
python -m venv .build/bme280-env
$py = '.\.build\bme280-env\Scripts\python.exe'
& $py -m pip install pyserial==3.5 esptool==4.8.1
& $py tools/bme280_capture.py ports
```

Đối chiếu danh sách trước và sau khi cắm cáp. Chọn cổng USB xuất hiện theo board. Với board thử nghiệm, kiểm tra chip bằng lệnh dưới đây trước khi nạp. Thay các mô tả trong dấu ngoặc bằng thông tin trên thiết bị. Đóng Serial Monitor để giải phóng cổng.

```powershell
$port = Read-Host 'Cong USB COM cua board'
$board = Read-Host 'Ten va revision ESP32 DevKit'
$module = Read-Host 'Ma breakout BME280 va cach dat SDO/CSB'
& $py -m esptool --port $port chip_id
```

## Lấy hai ảnh cùng lần build

Tải cả hai artifact của một lần chạy thành công trong [BME280 firmware](https://github.com/huyvv533/labtrace-ai/actions/workflows/bme280.yml). Giải nén vào `.build/bme280-kits/esp32-bme280-0x76` và `.build/bme280-kits/esp32-bme280-0x77`. Mỗi thư mục chứa firmware.bin, firmware.sha256, elf.sha256 và revision.txt. So sánh revision của cả hai trước khi nạp.

```powershell
$bad = '.build/bme280-kits/esp32-bme280-0x76'
$good = '.build/bme280-kits/esp32-bme280-0x77'
if ((Get-Content "$bad/revision.txt") -ne (Get-Content "$good/revision.txt")) { throw 'Different source revisions' }
foreach ($kit in @($bad, $good)) {
    $hash = (Get-FileHash -Algorithm SHA256 "$kit/firmware.bin").Hash
    if ($hash -ne ((Get-Content "$kit/firmware.sha256") -split '\s+')[0]) { throw "Checksum mismatch: $kit" }
}
```

## Thu trên cùng một bộ phần cứng

Các lệnh nạp dưới đây ghi ảnh gộp từ offset 0, gồm bootloader, bảng phân vùng và ứng dụng. Dùng board classic dành cho thử nghiệm mà bạn có thể ghi đè, hoặc sao lưu flash hiện tại trước. Cấp nguồn lại bộ thử để cảm biến khởi động ở trạng thái mặc định. Với từng lượt, chờ esptool báo thành công, mở recorder rồi **nhấn EN một lần khi thấy “Capture ready”**. Giữ nguyên nguồn, dây, jumper khi chuyển giữa các bản.

1. **Baseline.** Nạp ảnh đúng để xác nhận phần cứng và chip ID trước khi tạo lỗi.
2. **Before.** Nạp ảnh thử địa chỉ sai. Kỳ vọng NACK tại `0x76`, ACK tại `0x77`, kết thúc với `ESP_ERR_NOT_FOUND`.
3. **After.** Nạp lại ảnh đúng. Kỳ vọng cùng kết quả probe, đọc thành công `0xD0 = 0x60` tại `0x77` và hai lần chuyển đổi riêng biệt. Log ghi số đếm ADC thô của nhiệt độ và độ ẩm. Hai mẫu hợp lệ có thể trùng giá trị.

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

Mỗi lần chạy tạo một thư mục riêng dưới `.build/bme280-captures/`, giữ nguyên byte UART trong `uart.log` và lưu thời gian UTC, board/module do người vận hành ghi, phiên bản source, hash ELF/ảnh/log và trạng thái trong `metadata.json`. Đổi dây, board hoặc module cần thu lại cặp. Timeout, sai ID, ảnh không khớp hoặc log bị cắt đều cần được giữ để chẩn đoán. Khi đủ hai lượt, thay hai đường dẫn sau bằng đúng tên recorder in ra:

```powershell
& $py tools/bme280_capture.py compare '.build/bme280-captures/before-…' '.build/bme280-captures/after-…'
```

Kiểm tra thủ công cả hai log trước khi đưa dữ liệu vào repo công khai. Công cụ so khớp nội dung và metadata, còn việc giữ nguyên bộ phần cứng được xác nhận bởi người thực hiện. Demo trình duyệt tiếp tục dùng dữ liệu mô phỏng cho tới khi có một cặp đo được duyệt.

## Build lại từ source

Trong ESP-IDF 5.4.3 shell, chạy từ thư mục này:

```sh
idf.py -B build-before -D IDF_TARGET=esp32 -D BME280_ADDR=0x76 build
idf.py -B build-after -D IDF_TARGET=esp32 -D BME280_ADDR=0x77 build
```

Workflow trong repo cũng đóng gói ảnh và hash dùng cho recorder. Kiểm thử recorder trên log mô phỏng từ thư mục gốc bằng `python -m unittest discover -s tests -p test_bme280_capture.py`.
