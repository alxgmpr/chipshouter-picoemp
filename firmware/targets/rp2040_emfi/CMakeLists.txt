cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD pico CACHE STRING "RP2040 target board")
include(${CMAKE_CURRENT_LIST_DIR}/../../c/pico_sdk_import.cmake)

project(rp2040_emfi_target C CXX ASM)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(rp2040_emfi_target
    main.c
)

target_compile_options(rp2040_emfi_target PRIVATE
    -O2
    -Wall
    -Wextra
    -Werror
)

target_compile_definitions(rp2040_emfi_target PRIVATE
    PICO_STDIO_USB_CONNECT_WAIT_TIMEOUT_MS=0
    PICO_ENABLE_USB_RESET_VIA_BAUD_RATE=0
)

target_link_libraries(rp2040_emfi_target PRIVATE
    pico_stdlib
    pico_multicore
    hardware_clocks
    hardware_sync
    hardware_watchdog
)

pico_enable_stdio_usb(rp2040_emfi_target 1)
pico_enable_stdio_uart(rp2040_emfi_target 0)
pico_add_extra_outputs(rp2040_emfi_target)
