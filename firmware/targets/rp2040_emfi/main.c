#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "hardware/clocks.h"
#include "hardware/structs/watchdog.h"
#include "hardware/sync.h"
#include "hardware/watchdog.h"
#include "pico/multicore.h"
#include "pico/platform.h"
#include "pico/stdlib.h"

#define TARGET_VERSION "rp2040-emfi-target-v1.0.0"

#define LED_PERIOD_MS 1000u
#define LED_PULSE_MS 60u
#define STATUS_PERIOD_MS 1000u
#define CORE1_STALL_MS 250u
#define WATCHDOG_TIMEOUT_MS 750u

#define PERSIST_MAGIC 0x454d4631u
#define PERSIST_XOR 0xa17e5eedu

#define FLASH_SEED 0x31415926u
#define FLASH_EXPECTED 0x8a63080cu
#define SRAM_SEED 0x27182818u
#define SRAM_EXPECTED 0x64aab957u
#define BRANCH_SEED 0xc001d00du
#define BRANCH_EXPECTED 0x1ef7c70du

#define RAM_WORDS 512u

enum fault_code {
    FAULT_NONE = 0,
    FAULT_FLASH_SIGNATURE = 1,
    FAULT_SRAM_SIGNATURE = 2,
    FAULT_BRANCH_SIGNATURE = 3,
    FAULT_RAM_PATTERN_A = 4,
    FAULT_RAM_PATTERN_B = 5,
    FAULT_CORE1_STALL = 6,
    FAULT_PERSIST_CORRUPT = 7,
    FAULT_WATCHDOG_RESET = 8,
};

struct persistent_state {
    uint32_t boots;
    uint32_t faults;
    uint32_t code;
    uint32_t observed;
    uint32_t expected;
    uint32_t context;
};

struct pending_fault {
    volatile uint32_t ready;
    volatile uint32_t code;
    volatile uint32_t observed;
    volatile uint32_t expected;
    volatile uint32_t context;
};

static struct persistent_state g_persist;
static struct pending_fault g_pending;

static volatile uint32_t g_flash_seed = FLASH_SEED;
static volatile uint32_t g_sram_seed = SRAM_SEED;
static volatile uint32_t g_branch_seed = BRANCH_SEED;
static volatile uint32_t g_core0_blocks;
static volatile uint32_t g_core1_blocks;
static volatile uint32_t g_core1_heartbeat;
static volatile uint32_t g_fault_seen_mask;
static volatile uint32_t g_ram[RAM_WORDS] __attribute__((aligned(256)));

static inline uint32_t rol32(uint32_t value, uint32_t count) {
    return (value << count) | (value >> (32u - count));
}

__attribute__((noinline))
static uint32_t flash_workload(uint32_t seed) {
    uint32_t x = seed;
    uint32_t y = seed ^ 0xa5a5a5a5u;

    for (uint32_t i = 0; i < 256u; ++i) {
        x += 0x9e3779b9u + i;
        x = rol32(x, ((i >> 1u) & 15u) + 1u);
        x ^= y;
        y = y * 1664525u + 1013904223u + x;
        y ^= y >> 11u;
    }

    return x ^ rol32(y, 7u);
}

static uint32_t __no_inline_not_in_flash_func(sram_workload)(uint32_t seed) {
    uint32_t x = seed;
    uint32_t a = 0x243f6a88u;
    uint32_t b = 0x85a308d3u;

    for (uint32_t i = 0; i < 384u; ++i) {
        a += x ^ (i * 0x0045d9f3u);
        a = rol32(a, (i & 7u) + 3u);
        b ^= a + 0x9e3779b9u;
        b *= 0x27d4eb2du;
        x ^= rol32(a + b, ((i >> 3u) & 15u) + 1u);
    }

    return x ^ a ^ rol32(b, 11u);
}

__attribute__((noinline))
static uint32_t branch_workload(uint32_t seed) {
    uint32_t x = seed;
    uint32_t signature = 0x13579bdfu;

    for (uint32_t i = 0; i < 512u; ++i) {
        x ^= x << 13u;
        x ^= x >> 17u;
        x ^= x << 5u;

        switch ((x >> 5u) & 3u) {
            case 0:
                signature += x ^ i;
                break;
            case 1:
                signature = rol32(signature ^ x, 3u);
                break;
            case 2:
                signature = signature * 33u + (x >> 7u);
                break;
            default:
                signature -= x ^ (i * 17u);
                break;
        }

        if ((x & 0x80000000u) != 0u) {
            signature ^= 0x6d2b79f5u;
        } else {
            signature += 0x1b873593u;
        }
    }

    return signature ^ x;
}

static inline uint32_t ram_pattern(uint32_t index) {
    uint32_t value = index * 0x9e3779b9u + 0x7f4a7c15u;
    return value ^ rol32(value, (index & 15u) + 1u);
}

static uint32_t persist_checksum(const struct persistent_state *state) {
    return PERSIST_MAGIC ^ state->boots ^ state->faults ^ state->code ^
           state->observed ^ state->expected ^ state->context ^ PERSIST_XOR;
}

static void persist_write(void) {
    watchdog_hw->scratch[0] = PERSIST_MAGIC;
    watchdog_hw->scratch[1] = g_persist.boots;
    watchdog_hw->scratch[2] = g_persist.faults;
    watchdog_hw->scratch[3] = g_persist.code;
    watchdog_hw->scratch[4] = g_persist.observed;
    watchdog_hw->scratch[5] = g_persist.expected;
    watchdog_hw->scratch[6] = g_persist.context;
    watchdog_hw->scratch[7] = persist_checksum(&g_persist);
}

static bool persist_load(void) {
    struct persistent_state candidate = {
        .boots = watchdog_hw->scratch[1],
        .faults = watchdog_hw->scratch[2],
        .code = watchdog_hw->scratch[3],
        .observed = watchdog_hw->scratch[4],
        .expected = watchdog_hw->scratch[5],
        .context = watchdog_hw->scratch[6],
    };

    bool valid = watchdog_hw->scratch[0] == PERSIST_MAGIC &&
                 watchdog_hw->scratch[7] == persist_checksum(&candidate);
    if (valid) {
        g_persist = candidate;
    } else {
        g_persist = (struct persistent_state){0};
    }
    return valid;
}

static void latch_fault(uint32_t code, uint32_t observed,
                        uint32_t expected, uint32_t context) {
    uint32_t seen_bit = code < 32u ? (1u << code) : 0u;
    if (seen_bit != 0u && (g_fault_seen_mask & seen_bit) != 0u) {
        return;
    }
    g_fault_seen_mask |= seen_bit;

    ++g_persist.faults;
    g_persist.code = code;
    g_persist.observed = observed;
    g_persist.expected = expected;
    g_persist.context = context;
    persist_write();

    printf("FAULT code=%" PRIu32 " observed=%08" PRIx32
           " expected=%08" PRIx32 " context=%08" PRIx32
           " total=%" PRIu32 "\n",
           code, observed, expected, context, g_persist.faults);
}

static void publish_core1_fault(uint32_t code, uint32_t observed,
                                uint32_t expected, uint32_t context) {
    if (g_pending.ready != 0u) {
        return;
    }
    g_pending.code = code;
    g_pending.observed = observed;
    g_pending.expected = expected;
    g_pending.context = context;
    __dmb();
    g_pending.ready = 1u;
}

static void run_ram_test(void) {
    for (uint32_t i = 0; i < RAM_WORDS; ++i) {
        g_ram[i] = ram_pattern(i);
    }
    __dmb();
    for (uint32_t i = 0; i < RAM_WORDS; ++i) {
        uint32_t expected = ram_pattern(i);
        uint32_t observed = g_ram[i];
        if (observed != expected) {
            publish_core1_fault(FAULT_RAM_PATTERN_A, observed, expected, i);
            break;
        }
    }

    for (uint32_t i = RAM_WORDS; i-- > 0u;) {
        g_ram[i] = ~ram_pattern(i);
    }
    __dmb();
    for (uint32_t i = RAM_WORDS; i-- > 0u;) {
        uint32_t expected = ~ram_pattern(i);
        uint32_t observed = g_ram[i];
        if (observed != expected) {
            publish_core1_fault(FAULT_RAM_PATTERN_B, observed, expected, i);
            break;
        }
    }
}

static void core1_entry(void) {
    while (true) {
        uint32_t observed = branch_workload(g_branch_seed);
        if (observed != BRANCH_EXPECTED) {
            publish_core1_fault(FAULT_BRANCH_SIGNATURE, observed,
                                BRANCH_EXPECTED, g_core1_blocks);
        }

        run_ram_test();
        ++g_core1_blocks;
        ++g_core1_heartbeat;
    }
}

static void update_led(uint32_t now_ms) {
    uint32_t phase = now_ms % LED_PERIOD_MS;
    bool on = phase < LED_PULSE_MS;

    if (g_persist.faults != 0u) {
        on = on ||
             (phase >= 2u * LED_PULSE_MS && phase < 3u * LED_PULSE_MS) ||
             (phase >= 4u * LED_PULSE_MS && phase < 5u * LED_PULSE_MS);
    }

    gpio_put(PICO_DEFAULT_LED_PIN, on);
}

static void clear_faults(void) {
    g_fault_seen_mask = 0;
    g_persist.faults = 0;
    g_persist.code = FAULT_NONE;
    g_persist.observed = 0;
    g_persist.expected = 0;
    g_persist.context = 0;
    persist_write();
    printf("CLEARED faults=0\n");
}

static void print_status(uint32_t now_ms, uint32_t c0_rate,
                         uint32_t c1_rate) {
    printf("STATUS version=%s uptime_ms=%" PRIu32
           " clock_hz=%" PRIu32 " boots=%" PRIu32
           " faults=%" PRIu32 " last_code=%" PRIu32
           " c0_blocks=%" PRIu32 " c1_blocks=%" PRIu32
           " c0_rate=%" PRIu32 " c1_rate=%" PRIu32 "\n",
           TARGET_VERSION, now_ms, clock_get_hz(clk_sys), g_persist.boots,
           g_persist.faults, g_persist.code, g_core0_blocks, g_core1_blocks,
           c0_rate, c1_rate);
}

int main(void) {
    stdio_init_all();

    gpio_init(PICO_DEFAULT_LED_PIN);
    gpio_set_dir(PICO_DEFAULT_LED_PIN, GPIO_OUT);
    gpio_put(PICO_DEFAULT_LED_PIN, false);

    bool watchdog_reboot = watchdog_caused_reboot();
    bool persist_valid = persist_load();
    ++g_persist.boots;

    if (!persist_valid && watchdog_hw->scratch[0] == PERSIST_MAGIC) {
        ++g_persist.faults;
        g_persist.code = FAULT_PERSIST_CORRUPT;
    }
    if (watchdog_reboot) {
        ++g_persist.faults;
        g_persist.code = FAULT_WATCHDOG_RESET;
        g_persist.observed = 1u;
        g_persist.expected = 0u;
        g_persist.context = g_persist.boots;
    }
    persist_write();

    multicore_launch_core1(core1_entry);
    watchdog_enable(WATCHDOG_TIMEOUT_MS, true);

    printf("BOOT version=%s clock_hz=%" PRIu32 " boots=%" PRIu32
           " watchdog_reboot=%u faults=%" PRIu32
           " commands=s,c\n",
           TARGET_VERSION, clock_get_hz(clk_sys), g_persist.boots,
           watchdog_reboot ? 1u : 0u, g_persist.faults);

    uint32_t last_status_ms = to_ms_since_boot(get_absolute_time());
    uint32_t last_core1_check_ms = last_status_ms;
    uint32_t last_c0_blocks = 0;
    uint32_t last_c1_blocks = 0;
    uint32_t last_core1_heartbeat = g_core1_heartbeat;

    while (true) {
        uint32_t flash_observed = flash_workload(g_flash_seed);
        if (flash_observed != FLASH_EXPECTED) {
            latch_fault(FAULT_FLASH_SIGNATURE, flash_observed,
                        FLASH_EXPECTED, g_core0_blocks);
        }

        uint32_t sram_observed = sram_workload(g_sram_seed);
        if (sram_observed != SRAM_EXPECTED) {
            latch_fault(FAULT_SRAM_SIGNATURE, sram_observed,
                        SRAM_EXPECTED, g_core0_blocks);
        }
        ++g_core0_blocks;

        if (g_pending.ready != 0u) {
            __dmb();
            latch_fault(g_pending.code, g_pending.observed,
                        g_pending.expected, g_pending.context);
            g_pending.ready = 0u;
        }

        uint32_t now_ms = to_ms_since_boot(get_absolute_time());
        update_led(now_ms);
        watchdog_update();

        if ((uint32_t)(now_ms - last_core1_check_ms) >= CORE1_STALL_MS) {
            uint32_t heartbeat = g_core1_heartbeat;
            if (heartbeat == last_core1_heartbeat) {
                latch_fault(FAULT_CORE1_STALL, heartbeat,
                            last_core1_heartbeat + 1u, now_ms);
            }
            last_core1_heartbeat = heartbeat;
            last_core1_check_ms = now_ms;
        }

        int input = getchar_timeout_us(0);
        if (input == 'c' || input == 'C') {
            clear_faults();
        } else if (input == 's' || input == 'S') {
            print_status(now_ms, 0, 0);
        }

        uint32_t elapsed_ms = now_ms - last_status_ms;
        if (elapsed_ms >= STATUS_PERIOD_MS) {
            uint32_t c0_now = g_core0_blocks;
            uint32_t c1_now = g_core1_blocks;
            uint32_t c0_rate = (uint32_t)(((uint64_t)(c0_now - last_c0_blocks) *
                                           1000u) / elapsed_ms);
            uint32_t c1_rate = (uint32_t)(((uint64_t)(c1_now - last_c1_blocks) *
                                           1000u) / elapsed_ms);
            print_status(now_ms, c0_rate, c1_rate);
            last_c0_blocks = c0_now;
            last_c1_blocks = c1_now;
            last_status_ms = now_ms;
        }
    }
}
