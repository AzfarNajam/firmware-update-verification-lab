// QEMU only. input is a host-preloaded trace. marker survives resets.
#include <stdio.h>
#include <string.h>
#include "esp_ota_ops.h"
#include "esp_app_desc.h"
#include "esp_efuse.h"
#include "esp_secure_boot.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"
#include "pulse.h"
#include "release.h"

#define EVENT(...) do { printf("LAB " __VA_ARGS__); printf("\n"); fflush(stdout); } while (0)
typedef struct {
    uint32_t magic;
    uint8_t policy, reset, n, reserved;
    uint32_t deadline_us;
    uint16_t gaps_us[100];
} trace_t;

static void checked(const char *action, esp_err_t rc) {
    EVENT("api action=%s rc=%s", action, esp_err_to_name(rc));
    ESP_ERROR_CHECK(rc);
}

static const esp_partition_t *data(const char *label) {
    const esp_partition_t *p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
                                                       ESP_PARTITION_SUBTYPE_ANY, label);
    ESP_ERROR_CHECK(p ? ESP_OK : ESP_ERR_NOT_FOUND);
    return p;
}

static void confirm(uint8_t reset) {
    checked("confirm", esp_ota_mark_app_valid_cancel_rollback());
    EVENT("confirmed floor=%u", (unsigned)esp_efuse_read_secure_version());
    if (reset == 3) {
        EVENT("reset point=after_confirm");
        esp_restart();
    }
}

static void service(const trace_t *t) {
    counter_t c = {0};
    EVENT("ready build=%s", RELEASE);
    for (int i = 0; i < t->n; ++i) {
        esp_rom_delay_us(t->gaps_us[i]);
        pulse(&c, FAULT);
    }
    esp_ota_img_states_t state = ESP_OTA_IMG_UNDEFINED;
    const esp_partition_t *p = esp_ota_get_running_partition();
    checked("state", esp_ota_get_state_partition(p, &state));
    EVENT("window build=%s slot=%s state=%d seen=%u count=%u floor=%u", RELEASE, p->label,
          (int)state, (unsigned)c.seen, (unsigned)c.counted, (unsigned)esp_efuse_read_secure_version());
}

void app_main(void) {
    const esp_partition_t *run = esp_ota_get_running_partition();
    const esp_partition_t *marker = data("marker");
    uint32_t used;
    checked("marker_read", esp_partition_read(marker, 0, &used, sizeof(used)));
    esp_ota_img_states_t state = ESP_OTA_IMG_UNDEFINED;
    esp_err_t rc = esp_ota_get_state_partition(run, &state);
    EVENT("boot build=%s slot=%s state=%d rc=%s sec=%u floor=%u secure=%d marker=%08x reason=%d",
          RELEASE, run->label, (int)state, esp_err_to_name(rc),
          (unsigned)esp_app_get_description()->secure_version,
          (unsigned)esp_efuse_read_secure_version(), esp_secure_boot_enabled(),
          (unsigned)used, (int)esp_reset_reason());

    trace_t t;
    const esp_partition_t *input = data("input");
    checked("config", esp_partition_read(input, 0, &t, sizeof(t)));
    if (strcmp(RELEASE, "A") == 0 && t.magic == UINT32_MAX) {
        if (rc == ESP_ERR_NOT_FOUND || state == ESP_OTA_IMG_UNDEFINED) {
            checked("seed", esp_ota_set_boot_partition(run));
            esp_restart();
        }
        ESP_ERROR_CHECK(rc);
        if (state == ESP_OTA_IMG_PENDING_VERIFY) confirm(0);
        if (used == UINT32_MAX) {
            used = 0xabcdef01;
            checked("marker_write", esp_partition_write(marker, 0, &used, sizeof(used)));
        }
        EVENT("seeded marker=%08x floor=%u", (unsigned)used, (unsigned)esp_efuse_read_secure_version());
        return;
    }
    ESP_ERROR_CHECK(rc);
    if (t.magic != 0x504c5345 || t.policy > 1 || t.n == 0 || t.n > 100 || t.reset > 3) {
        EVENT("error kind=config");
        return;
    }
    if (strcmp(RELEASE, "A") == 0 && used == 0xabcdef01) {
        used = 0;
        checked("consume", esp_partition_write(marker, 0, &used, sizeof(used)));
        const esp_partition_t *b = esp_ota_get_next_update_partition(run);
        EVENT("attempt policy=P%d target=%s", t.policy, b->label);
        rc = esp_ota_set_boot_partition(b);
        EVENT("selection rc=%s", esp_err_to_name(rc));
        if (rc == ESP_OK) {
            if (t.reset == 1) EVENT("reset point=after_select");
            esp_restart();
        }
    }
    if (state == ESP_OTA_IMG_PENDING_VERIFY) {
        if (t.reset == 2) {
            EVENT("reset point=before_confirm");
            esp_restart();
        }
        if (t.policy == 0) confirm(t.reset);
        int64_t start = esp_timer_get_time();
        trace_t check;
        rc = esp_partition_read(input, 0, &check, sizeof(check));
        bool loaded = rc == ESP_OK && memcmp(&check, &t, sizeof(t)) == 0;
        unsigned got = diagnostic(FAULT);
        unsigned elapsed = (unsigned)(esp_timer_get_time() - start);
        bool pass = loaded && got == 20 && elapsed <= t.deadline_us;
        EVENT("diagnostic rc=%s loaded=%d count=%u us=%u pass=%d", esp_err_to_name(rc),
              loaded, got, elapsed, pass);
        if (t.policy == 1) {
            if (!pass) {
                EVENT("revert eligible=%d", esp_ota_check_rollback_is_possible());
                rc = esp_ota_mark_app_invalid_rollback_and_reboot();
                EVENT("error kind=rollback rc=%s", esp_err_to_name(rc));
                return;
            }
            confirm(t.reset);
        }
    }
    service(&t);
}
