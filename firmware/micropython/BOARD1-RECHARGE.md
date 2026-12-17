# Board #1 recharge firmware, revision 2

`cspico_board1_recharge.py` starts from upstream
`48bae807fe2135945906239e97a58674e99ff5c6:firmware/micropython/cspico_simple.py`.
It does not use the failed `cspico_board1.py` experiment. Revision 1 is backed up
locally at `/private/tmp/picoemp-recharge-v1.py`; the original upstream baseline
is at `/private/tmp/picoemp-board1-upstream-main.py` and remains recoverable from git.

## Behavior and limits

ARM is GP28 active-high with pull-down. PULSE is GP11 active-low with pull-up.
Both buttons accept a press promptly and require a stable 20 ms release before
another press. Short PULSE presses are latched by a hardware interrupt. They
are detected even if the press/release occurs between main-loop polls.

When charging is enabled, a tap fires if CHARGED is currently asserted and has
been stable for 20 ms, and at least 250 ms has elapsed since the previous
trigger. Holding PULSE repeats under the same rules. Unready taps are explicitly
recorded as PRESS_NOT_FIRED rather than queued for a surprise shot after release.
Holding continues to request a shot when readiness returns. A fresh tap while
disarmed preserves stored-charge discharge below the CHARGED threshold; it still
respects the 250 ms minimum spacing. Held repeats never get this bypass.

GP18 remains the active-low digital CHARGED decision. GP18's pulls are explicitly
disabled; ADC(26) disables the second shared pad's reset pull-down. ADC readings
are diagnostic only: no new ADC voltage threshold controls charging or pulsing.
MicroPython v1.28.0's Pin(18, IN) already clears GP18 pulls; the earlier bring-up
log's two-pull-down voltage-divider explanation should not be assumed to apply
unchanged to that version. GP26's untouched default pull-down was the remaining
configuration concern. Removing it needs verification on this physical board.

A GPIO interrupt records charge transitions that could otherwise be missed
between polls. Any observed transition resets the 20 ms qualification period.
CHARGED and the held button are rechecked immediately before the trigger.
A missing charge-drop observation is diagnostic information, not a permanent
lockout as in revision 1. Consequently, a stuck-asserted sensor or a discharge
that stays above the threshold can still permit repeats about every 250 ms.
The firmware cannot distinguish those conditions from sufficient remaining
charge using this digital input alone. Read DISCHARGE_FEEDBACK and ADC evidence;
never interpret the repeat policy as proof of a full-energy pulse.

Charger frequency 2500 Hz, duty_u16 800, GP14 pad drive setting, nominal
sleep_us(5), and 60-second auto-disarm remain. Charging starts when enabled and
not charged, and keeps running across CHARGED assertion as in upstream. Do not
increase drive duration to compensate for missing ESP32 faults. The software
5 us delay is not a measurement of GPIO high time or magnetic pulse duration.
A pulse-local finally lowers GP14; outer cleanup disables the charger and GP14
on interruption/error.

## Indicators and saved evidence

HV LED follows actual CHARGED. It is never forced off to suggest discharge.
STATUS normally stays on and goes off for 100 ms for each issued GP14 trigger.
This indicates a software trigger attempt, not a measured electrical pulse.

The most recent 64 events and total accepted press/trigger counts are saved to
`picoemp-last-run.json` on the Pico when the operator disarms, at auto-disarm,
or when execution is interrupted. Disarmed pulse feedback is also saved after
250 ms. Writes happen with charging stopped and GP14 low, using a temporary
file followed by rename. Power loss before saving can lose the current run;
a failed save is recorded as LOG_WRITE_FAILED in RAM and the prior saved file
remains. A saved file can therefore describe an earlier run. Flash errors or
loss of power are not detected visually.

For a bench run, release PULSE and allow at least 250 ms for feedback reporting,
then press ARM to stop charging. After the save completes, disconnect bench
power before connecting Pico USB. Read the JSON file with mpremote; unlike RAM
history it survives the power swap. No combined bench/USB connection is needed.

Event values:

- BOOT: firmware revision and raw ADC count.
- ARM: charging-enabled state (0 or 1).
- BUTTON_PRESS: accepted press sequence and current held level. A short press
  can already be released (level 0) by the time the main loop handles it.
- BUTTON_RELEASE: release observed by polling; very short complete taps may
  only have a BUTTON_PRESS event.
- CHARGED: logical active-low sense state and raw ADC count.
- PRESS_NOT_FIRED: minimum_spacing, waiting_for_CHARGED, or CHARGED_changed.
- PULSE: trigger sequence, qualified flag, disarmed-bypass flag, raw ADC before,
  raw ADC immediately after. No ADC read or log allocation occurs while GP14 is high.
- DISCHARGE_FEEDBACK: trigger sequence, whether a deassertion was observed
  within the first 250 ms, and raw ADC at reporting. A noisy transition is not
  proof of complete discharge; lack of a transition is not proof of no output.

Raw ADC counts span 0–65535; approximate volts = count * 3.3 / 65535 on the
low-voltage CHARGED sense net, not the HV capacitor. Supply/reference tolerance
applies. Serial printing defaults off so a stalled host cannot block the control
loop. SERIAL_DEBUG can be enabled in the file for a USB-only diagnostic session.

## Verification

Run `python3 firmware/micropython/tests/test_board1_recharge.py`.
The tests execute the real loop against simulated pins/time/interrupt events and
check charge gating, edge capture, bounce, released taps, disarmed discharge,
minimum spacing, final input rechecks, timeout/wraparound, error cleanup, and
saved logs with power outputs low. They verify the requested 5 us delay, not
actual electrical timing or capacitor discharge. Physical validation is still
required before attributing any difference to firmware or the target.

## Revision 2 installation, 2026-09-14

Twenty host simulations passed. Installed as main.py on RPI_PICO v1.28.0 and
read back byte-for-byte; SHA-256:
`5d4c253ad8dad48e24a392e4a78b64aa043a0bad52b641e5377c40ca3317b7d6`.
The installed file compiled on MicroPython without execution. Previous installed
file: `/private/tmp/picoemp-before-recharge-v2-device.py`.

With GP20 and GP14 held low, raw GP18 was 1 before and after configuring GP26.
After 100 ms settling, five ADC counts were 63343–63823 (approximately
3.19–3.21 V at a nominal 3.3 V reference), all with GP18=1 / not charged.
This confirms a plausible idle sense level; it does not demonstrate the old
configuration failed in this session or validate charged/discharge transitions.
No charging or firing was performed. Pico left stopped at REPL.
