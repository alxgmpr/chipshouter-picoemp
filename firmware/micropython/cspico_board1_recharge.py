# CSPico Minimal MicroPython Driver Program
# Copyright (C) Colin O'Flynn, 2021
# CC-SA 3.0 License

# Board #1 recharge v2. Charger and nominal trigger timing from upstream 48bae807.
import machine
import json
import os
from machine import ADC, Pin, PWM, Signal
import utime

def pwm_off():
    """Turn HV Transformer Off"""
    hvpwm = Pin(16, Pin.OUT)
    hvpwm.low()

def pwm_on():
    """Turn HV Transformer On"""
    hvpwm = PWM(Pin(16))
    # The duty cycle & frequency have been emperically tuned
    # here to maximize the HV charge. This results in around
    # 250V on the HV capacitor. Setting duty cycle higher generally
    # just causes more current flow/waste in the HV transformer.
    hvpwm.freq(2500)
    hvpwm.duty_u16(800) #range 0 to 65535, 800 = 1.22% duty cycle

#hvpwm pin drives the HV transformer
pwm_off()

# Status LEDs:
ledHv = Signal(Pin(28, Pin.OUT)) #HV 'on' LED (based on feedback)
ledArm = Signal(Pin(27, Pin.OUT)) #Arm 'on' LED
ledStatus = Signal(Pin(22, Pin.OUT)) #Simple status LED
ledStatus.on()

# Due to original PCB being single-layer milled board, these buttons
# used different "active" status to simplify the board routing. This
# was left the same for final PCB.
buttonArm = Signal(Pin(20,  Pin.IN, pull=Pin.PULL_DOWN))
pulseButtonPin = Pin(11, Pin.IN, pull=Pin.PULL_UP)
buttonPulse = Signal(pulseButtonPin, invert=True)

# Capture short taps even while the main loop is reporting an event.
# The IRQ only latches a request; it never drives HVPULSE.
press_seen = False

def pulse_pressed(pin):
    global press_seen
    press_seen = True

pulseButtonPin.irq(handler=pulse_pressed, trigger=Pin.IRQ_FALLING, hard=True)

# Both pads share CHARGED. ADC(26) disables GP26's reset pull-down;
# GP18 stays the active-low digital decision. ADC is diagnostic only.
chargeSense = ADC(26)
chargePin = Pin(18, Pin.IN, pull=None)
charged = Signal(chargePin, invert=True)
charge_changed = False
charge_dropped = False

def charge_edge(pin):
    global charge_changed, charge_dropped
    charge_changed = True
    if pin.value():
        charge_dropped = True

chargePin.irq(handler=charge_edge, trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING, hard=True)

# The 'pulseOut' pin drives the gate of the switch via transformer.
pulse_out_pin = 14
pulseOut = Pin(pulse_out_pin, Pin.OUT)

# Originally 'pulseOut' directly drove the transformer so we increased
# slew rate & drive. This wasn't enough so MOSFET was added to design,
# but the high slew & drive is left set. Potentially we could modulate
# the drive signal slightly by adjusting drive strength?
machine.mem32[0x4 + 0x04*pulse_out_pin + 0x4001c000] = 0b1110011
pulseOut.low()

enabled = False
oldButtonArm = False

timeout_start = utime.ticks_ms()
last_pulse = None
charge_since = None
drop_observed = False
old_pulse = False
button_ready = True
released_since = None
old_charged = None
pulse_count = 0
status_until = None
drop_reported = False
press_count = 0
arm_release_since = None
SERIAL_DEBUG = False  # Enable only for a USB-only diagnostic session.

# RAM history survives disarm, but not reset. Inspect with mpremote resume.
events = []

def report(event, value):
    entry = (utime.ticks_ms(), event, value)
    if len(events) == 64:
        events.pop(0)
    events.append(entry)
    if SERIAL_DEBUG:
        print(entry)

def save_log():
    # Save only with charging stopped and GP14 low. This survives the required
    # bench-power disconnect before USB readback. Never write during a trigger.
    if not (press_count or pulse_count):
        return
    try:
        with open("picoemp-last-run.json.tmp", "w") as output:
            json.dump({"firmware": "board1-recharge-v2", "presses": press_count,
                       "triggers": pulse_count, "events": events}, output)
        os.rename("picoemp-last-run.json.tmp", "picoemp-last-run.json")
    except OSError as error:
        report("LOG_WRITE_FAILED", str(error))

report("BOOT", ("board1-recharge-v2", chargeSense.read_u16()))

try:
    while True:
        # Arm button 'toggles' output on/off
        if buttonArm.value() and oldButtonArm == False:
            oldButtonArm = True

            if enabled == False:
                enabled = True
                report("ARM", 1)
                ledArm.on()
                timeout_start = utime.ticks_ms()
            else:
                enabled = False
                report("ARM", 0)
                ledArm.off()
                pwm_off()
                timeout_start = utime.ticks_ms()
                save_log()

        if buttonArm.value():
            arm_release_since = None
        elif arm_release_since is None:
            arm_release_since = utime.ticks_ms()
        elif utime.ticks_diff(utime.ticks_ms(), arm_release_since) >= 20:
            oldButtonArm = False

        now = utime.ticks_ms()
        irq_state = machine.disable_irq()
        pressed = press_seen
        sense_changed = charge_changed
        sense_dropped = charge_dropped
        press_seen = False
        charge_changed = False
        charge_dropped = False
        machine.enable_irq(irq_state)
        held = bool(buttonPulse.value())
        new_press = button_ready and (pressed or (held and not old_pulse))
        if new_press:
            button_ready = False
            press_count += 1
            report("BUTTON_PRESS", (press_count, int(held)))
        if old_pulse and not held:
            report("BUTTON_RELEASE", 0)
        old_pulse = held
        # Require a stable release before another tap can be accepted (switch bounce).
        if held or pressed:
            released_since = None
        elif released_since is None:
            released_since = now
        elif utime.ticks_diff(now, released_since) >= 20:
            button_ready = True

        is_charged = bool(charged.value())
        if sense_changed or is_charged != old_charged:
            charge_since = None
            report("CHARGED", (int(is_charged), chargeSense.read_u16()))
            old_charged = is_charged
        if sense_dropped or not is_charged:
            drop_observed = True
        if not is_charged:
            charge_since = None
        elif charge_since is None:
            charge_since = now
        qualified = (charge_since is not None
                     and utime.ticks_diff(now, charge_since) >= 20)
        cooldown_done = (last_pulse is None
                         or utime.ticks_diff(now, last_pulse) >= 250)
        # A missing feedback transition is evidence to investigate, not a permanent
        # firing lock. CHARGED is a threshold, not a complete-discharge detector.
        if last_pulse is not None and cooldown_done and not drop_reported:
            report("DISCHARGE_FEEDBACK", (pulse_count, int(drop_observed), chargeSense.read_u16()))
            drop_reported = True
            if not enabled:
                save_log()

        # A fresh disarmed tap still permits discharging below the threshold.
        # No tap is queued for a later recharge after the user releases PULSE.
        manual_discharge = new_press and not enabled
        if new_press and not cooldown_done:
            report("PRESS_NOT_FIRED", "minimum_spacing")
        elif new_press and not (qualified or manual_discharge):
            report("PRESS_NOT_FIRED", "waiting_for_CHARGED")
        if (new_press or held) and cooldown_done and (qualified or manual_discharge):
            # Recheck immediately before triggering: an edge during diagnostics
            # invalidates the earlier qualification. No printing with GP14 high.
            adc_before = chargeSense.read_u16()
            irq_state = machine.disable_irq()
            can_fire = ((new_press or buttonPulse.value()) and
                        (manual_discharge or (qualified and charged.value() and not charge_changed)))
            if can_fire:
                charge_dropped = False
                try:
                    pulseOut.high()
                    utime.sleep_us(5)
                finally:
                    pulseOut.low()
                    machine.enable_irq(irq_state)
                last_pulse = utime.ticks_ms()
                timeout_start = last_pulse
                charge_since = None
                drop_observed = False
                drop_reported = False
                pulse_count += 1
                ledStatus.off()
                status_until = last_pulse
                report("PULSE", (pulse_count, int(qualified), int(manual_discharge), adc_before, chargeSense.read_u16()))
            else:
                machine.enable_irq(irq_state)
                if new_press:
                    report("PRESS_NOT_FIRED", "CHARGED_changed")

        if status_until is not None and utime.ticks_diff(now, status_until) >= 100:
            ledStatus.on()
            status_until = None

        if charged.value() == False:
            ledHv.off()

            if enabled == True:
                pwm_on()

        else:
            ledHv.on()

        # Turn off HV if no activity after 60 seconds
        if enabled:
            if utime.ticks_diff(utime.ticks_ms(), timeout_start) > 60000:
                enabled = False
                report("ARM", 0)
                pwm_off()
                ledArm.off()
                save_log()

finally:
    pulseButtonPin.irq(handler=None)
    chargePin.irq(handler=None)
    pulseOut.low()
    pwm_off()
    ledArm.off()
    ledStatus.off()
    save_log()
