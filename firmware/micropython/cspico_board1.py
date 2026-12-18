"""PicoEMP board #1 controller with charge-gated, responsive pulsing.

Board #1 has an active-high ARM switch. Rev B changed ARM to active-low, so
this file must not be installed on a Rev B board without changing ARM_ACTIVE.
"""

from machine import ADC, Pin, PWM
import machine
import utime


PIN_HV_LED = 28
PIN_STATUS_LED = 22
PIN_PULSE_SW = 11
PIN_HVPULSE = 14
PIN_CHARGED = 18
PIN_HVPWM = 16
PIN_CHARGED_ADC = 26
PIN_ARM_LED = 27
PIN_ARM_SW = 20

PWM_FREQ_HZ = 2500
PWM_DUTY_U16 = 800
PULSE_US = 5
DEBOUNCE_MS = 5
AUTO_DISARM_MS = 60000

# CHARGED is active when the optocoupler pulls this net low. The two
# thresholds provide hysteresis through the otherwise ambiguous middle band.
CHARGED_MAX_V = 1.0
# Board #1 has been observed at 2.77 V idle. Keep this above the RP2040's
# 2.31 V minimum-high level, but below that measured idle voltage.
IDLE_MIN_V = 2.4

# Board #1 only: ARM closes to +3V3. PULSE closes to GND.
ARM_ACTIVE = 1
PULSE_ACTIVE = 0


class DebouncedButton:
    def __init__(self, pin, active):
        self.pin = pin
        self.active = active
        self.raw = pin.value()
        self.stable = self.raw
        self.changed_at = utime.ticks_ms()
        self.pressed_edge = False

    @property
    def pressed(self):
        return self.stable == self.active

    def update(self, now):
        self.pressed_edge = False
        raw = self.pin.value()
        if raw != self.raw:
            self.raw = raw
            self.changed_at = now
        elif raw != self.stable and \
                utime.ticks_diff(now, self.changed_at) >= DEBOUNCE_MS:
            self.stable = raw
            self.pressed_edge = self.pressed


class ChargeSense:
    def __init__(self):
        # Both Pico pads on CHARGED must be configured. ADC disables GP26's
        # default digital pull-down; leaving it enabled corrupts the reading.
        self.adc = ADC(PIN_CHARGED_ADC)
        Pin(PIN_CHARGED, Pin.IN, None)
        # None is fail-safe at startup: an ambiguous sense voltage neither
        # charges nor permits a pulse until it reaches a valid band.
        self.charged = None

    def update(self):
        volts = self.adc.read_u16() * 3.3 / 65535
        if volts <= CHARGED_MAX_V:
            self.charged = True
        elif volts >= IDLE_MIN_V:
            self.charged = False
        return self.charged


class Charger:
    def __init__(self):
        self.pwm = None
        self.stop()

    def start(self):
        if self.pwm is None:
            self.pwm = PWM(Pin(PIN_HVPWM))
            self.pwm.freq(PWM_FREQ_HZ)
            self.pwm.duty_u16(PWM_DUTY_U16)

    def stop(self):
        if self.pwm is not None:
            self.pwm.deinit()
            self.pwm = None
        Pin(PIN_HVPWM, Pin.OUT).low()


def main():
    arm_led = Pin(PIN_ARM_LED, Pin.OUT, value=0)
    hv_led = Pin(PIN_HV_LED, Pin.OUT, value=0)
    Pin(PIN_STATUS_LED, Pin.OUT, value=1)

    arm = DebouncedButton(Pin(PIN_ARM_SW, Pin.IN, Pin.PULL_DOWN), ARM_ACTIVE)
    pulse = DebouncedButton(Pin(PIN_PULSE_SW, Pin.IN, Pin.PULL_UP),
                            PULSE_ACTIVE)
    pulse_out = Pin(PIN_HVPULSE, Pin.OUT, value=0)
    machine.mem32[0x4 + 0x04 * PIN_HVPULSE + 0x4001c000] = 0b1110011

    sense = ChargeSense()
    charger = Charger()
    enabled = False
    pulse_requested = False
    # True initially permits the first pulse. After firing, the sense line
    # must show discharged before another charged state can permit a pulse.
    discharged_since_pulse = True
    activity_at = utime.ticks_ms()

    try:
        while True:
            now = utime.ticks_ms()
            arm.update(now)
            pulse.update(now)
            charged = sense.update()
            hv_led.value(charged is True)

            if arm.pressed_edge:
                enabled = not enabled
                arm_led.value(enabled)
                activity_at = now
                if not enabled:
                    pulse_requested = False
                    charger.stop()

            # Latch even a brief valid press. If charging is still underway,
            # the request waits and fires once CHARGED is genuinely asserted.
            if pulse.pressed_edge and (enabled or charged is True):
                pulse_requested = True
                activity_at = now

            if charged is False:
                discharged_since_pulse = True

            # A held button requests the next pulse only after the preceding
            # pulse was observed to discharge and the rail has recharged.
            if charged is True and discharged_since_pulse \
                    and pulse.pressed:
                pulse_requested = True

            # Match the proven upstream charging behavior: keep PWM running
            # while armed. Stopping at CHARGED lets the rail bleed below the
            # sense threshold and makes the HV LED cycle like a thermostat.
            # Pulse permission remains independently gated by CHARGED below.
            if enabled:
                charger.start()
            else:
                charger.stop()

            if charged is True and discharged_since_pulse \
                    and pulse_requested:
                charger.stop()
                pulse_out.high()
                utime.sleep_us(PULSE_US)
                pulse_out.low()
                pulse_requested = False
                discharged_since_pulse = False
                activity_at = now

            if enabled and utime.ticks_diff(now, activity_at) > AUTO_DISARM_MS:
                enabled = False
                pulse_requested = False
                arm_led.low()
                charger.stop()

            utime.sleep_ms(1)
    finally:
        pulse_out.low()
        charger.stop()
        arm_led.low()


main()
