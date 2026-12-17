# RP2040 EMFI target

This firmware turns a standard Raspberry Pi Pico into a deterministic EMFI
target. It does not control the PicoEMP.

Both RP2040 cores continuously run checked workloads:

- core 0 executes independent signatures from flash and SRAM;
- core 1 exercises control flow and a 2 KiB SRAM region;
- a watchdog records hangs as resets;
- watchdog scratch registers retain boot, reset, and first-order fault details
  across warm resets;
- USB serial emits one `STATUS` line per second and immediate `FAULT` lines.

The onboard LED gives one short flash per second when no fault is latched and
three short flashes per second after a fault or watchdog reset. USB commands
are `s` for an immediate status line and `c` to clear the retained fault state.

The firmware uses the normal 125 MHz RP2040 clock. Establish a clean run at
this clock before intentionally reducing timing margin with an overclocked
build.

Build with an official Pico SDK:

```sh
PICO_SDK_PATH=/path/to/pico-sdk cmake -S . -B build -G Ninja
cmake --build build
```

Hold BOOTSEL while connecting the target Pico, then copy
`build/rp2040_emfi_target.uf2` to the `RPI-RP2` volume.
