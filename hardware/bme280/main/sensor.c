#include <stdio.h>
#include "driver/i2c_master.h"
#include "esp_app_desc.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define SDA_PIN 21
#define SCL_PIN 22
#define IO_TIMEOUT_MS 100

static esp_err_t read_reg(i2c_master_dev_handle_t dev, uint8_t reg,
                          uint8_t *data, size_t len)
{
    return i2c_master_transmit_receive(dev, &reg, 1, data, len, IO_TIMEOUT_MS);
}

static esp_err_t write_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t value)
{
    uint8_t cmd[] = {reg, value};
    return i2c_master_transmit(dev, cmd, sizeof(cmd), IO_TIMEOUT_MS);
}

static esp_err_t check_sample(i2c_master_dev_handle_t dev, int sample)
{
    // Humidity oversampling takes effect with the following ctrl_meas write.
    esp_err_t err = write_reg(dev, 0xf2, 0x01);
    if (err != ESP_OK) return err;
    err = write_reg(dev, 0xf4, 0x21);  // temperature x1, pressure skipped, forced
    if (err != ESP_OK) return err;
    vTaskDelay(pdMS_TO_TICKS(30) + 1);
    for (int poll = 0; poll < 10; ++poll) {
        uint8_t status;
        err = read_reg(dev, 0xf3, &status, 1);
        if (err != ESP_OK) return err;
        if (!(status & 0x09)) {  // measuring and NVM copy both finished
            uint8_t raw[5];
            err = read_reg(dev, 0xfa, raw, sizeof(raw));
            if (err != ESP_OK) return err;
            unsigned temp = ((unsigned)raw[0] << 12) | (raw[1] << 4) | (raw[2] >> 4);
            unsigned hum = (raw[3] << 8) | raw[4];
            if (temp == 0x80000 || hum == 0x8000) return ESP_ERR_INVALID_RESPONSE;
            printf("sample %d temp_adc=%u humidity_adc=%u\n", sample, temp, hum);
            return ESP_OK;
        }
        vTaskDelay(pdMS_TO_TICKS(10) + 1);
    }
    return ESP_ERR_TIMEOUT;
}

static esp_err_t run(i2c_master_bus_handle_t bus)
{
    esp_err_t configured = ESP_FAIL;
    for (unsigned address = 0x76; address <= 0x77; ++address) {
        esp_err_t probe = i2c_master_probe(bus, address, IO_TIMEOUT_MS);
        printf("probe 0x%02x -> %s\n", address, esp_err_to_name(probe));
        if (address == BME280_ADDR) configured = probe;
    }
    if (configured != ESP_OK) return configured;

    i2c_device_config_t config = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = BME280_ADDR,
        .scl_speed_hz = 100000,
    };
    i2c_master_dev_handle_t dev;
    esp_err_t err = i2c_master_bus_add_device(bus, &config, &dev);
    if (err != ESP_OK) return err;
    uint8_t id;
    err = read_reg(dev, 0xd0, &id, 1);
    if (err == ESP_OK) {
        printf("read 0x%02x reg 0xD0 -> 0x%02x\n", BME280_ADDR, (unsigned)id);
        if (id != 0x60) err = ESP_ERR_INVALID_RESPONSE;
    }
    for (int sample = 1; sample <= 2 && err == ESP_OK; ++sample)
        err = check_sample(dev, sample);
    i2c_master_bus_rm_device(dev);
    return err;
}

void app_main(void)
{
    const esp_app_desc_t *app = esp_app_get_description();
    printf("LABTRACE BEGIN address=0x%02x target=esp32 sda=21 scl=22 sdk=%s elf=",
           BME280_ADDR, app->idf_ver);
    for (size_t i = 0; i < sizeof(app->app_elf_sha256); ++i)
        printf("%02x", app->app_elf_sha256[i]);
    printf("\n");
    i2c_master_bus_config_t cfg = {
        .i2c_port = I2C_NUM_0, .sda_io_num = SDA_PIN, .scl_io_num = SCL_PIN,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
    };
    i2c_master_bus_handle_t bus;
    esp_err_t err = i2c_new_master_bus(&cfg, &bus);
    if (err == ESP_OK) {
        err = run(bus);
        i2c_del_master_bus(bus);
    }
    printf("LABTRACE END result=%s\n", esp_err_to_name(err));
    fflush(stdout);
}
