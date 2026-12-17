"""Execute the actual firmware loop with simulated pins; never access hardware."""
import ast
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'cspico_board1_recharge.py'

class Board:
    def __init__(self, now=0):
        self.now = now
        self.pins = {}
        self.pulses = []
        self.requested_delays = []
        self.logs = []
        self.adc_pins = []
        self.files = {}
        board = self
        class Pin:
            IN, OUT, PULL_UP, PULL_DOWN, IRQ_FALLING, IRQ_RISING = 0, 1, 2, 3, 4, 8
            def __new__(cls, number, *args, **kwargs):
                if number not in board.pins:
                    obj = super().__new__(cls)
                    obj.number, obj.level, obj.handler = number, int(number in (11,18)), None
                    board.pins[number] = obj
                return board.pins[number]
            def __init__(self, number, *args, **kwargs):
                self.pull = kwargs.get('pull')
            def value(self): return self.level
            def high(self):
                self.level = 1
                if self.number == 14: board.pulses.append(board.now)
            def low(self): self.level = 0
            def irq(self, handler, **kwargs): self.handler = handler
        class ADC:
            def __init__(self, number): board.adc_pins.append(number)
            def read_u16(self): return 60000 if board.pins[18].level else 1000
        class Signal:
            def __init__(self, pin, invert=False): self.pin, self.invert = pin, invert
            def value(self): return self.pin.value() ^ self.invert
            def on(self): self.pin.high()
            def off(self): self.pin.low()
        class PWM:
            def __init__(self,pin): self.pin=pin; pin.high()
            def freq(self,v): assert v == 2500
            def duty_u16(self,v): assert v == 800
        def diff(a,b): return (a-b+(1<<29))%(1<<30)-(1<<29)
        class SavedFile(io.StringIO):
            def __init__(self, path): super().__init__(); self.path=path
            def close(self):
                board.files[self.path] = self.getvalue()
                super().close()
        def open_log(path, mode):
            assert mode == 'w'
            assert board.pins[20].level == 0, 'flash write while charger on'
            assert board.pins[14].level == 0, 'flash write while pulse high'
            return SavedFile(path)
        def rename_log(src,dst): board.files[dst]=board.files.pop(src)
        self.ns = dict(ADC=ADC, Pin=Pin, Signal=Signal, PWM=PWM,
            json=json, os=SimpleNamespace(rename=rename_log), open=open_log,
            machine=SimpleNamespace(mem32={},disable_irq=lambda:0,enable_irq=lambda x:None),
            utime=SimpleNamespace(ticks_ms=lambda: self.now, ticks_diff=diff,
                                 sleep_us=self.requested_delays.append),
            print=self.logs.append)
        tree = ast.parse(SOURCE.read_text())
        startup = [n for n in tree.body if not isinstance(n,(ast.Import,ast.ImportFrom,ast.Try))]
        main_try = next(n for n in tree.body if isinstance(n,ast.Try))
        loop = next(n for n in main_try.body if isinstance(n,ast.While))
        exec(compile(ast.Module(body=startup,type_ignores=[]),'startup','exec'),self.ns)
        self.loop = compile(ast.Module(body=loop.body,type_ignores=[]),'loop','exec')
        self.cleanup = compile(ast.Module(body=main_try.finalbody,type_ignores=[]),'cleanup','exec')
    def charge(self, ready):
        pin=self.pins[18]
        changed=pin.level != int(not ready)
        pin.level=int(not ready)
        if changed and pin.handler: pin.handler(pin)
    def step(self,ms=1,charged=None,held=None,arm=None,tap=False):
        self.now = (self.now+ms)%(1<<30)
        if charged is not None: self.charge(charged)
        if arm is not None: self.pins[28].level=int(arm)
        if held is not None:
            old=self.pins[11].level
            self.pins[11].level=int(not held)
            if old and held: self.pins[11].handler(self.pins[11])
        if tap: self.pins[11].handler(self.pins[11])
        try:
            exec(self.loop,self.ns)
        except BaseException:
            exec(self.cleanup,self.ns)
            raise
    def ready(self):
        self.step(arm=True,charged=True)
        self.step(arm=False)
        self.step(ms=20)
    def events(self,name): return [e[2] for e in self.ns['events'] if e[1]==name]

class RechargeTests(unittest.TestCase):
    def test_two_sense_pads_are_configured(self):
        b=Board()
        self.assertEqual(b.adc_pins,[26]); self.assertIsNone(b.pins[18].pull)
    def test_hold_waits_for_stable_charged(self):
        b=Board(); b.ready(); b.step(held=True)
        b.step(charged=False); b.step(ms=2000)
        self.assertEqual(len(b.pulses),1)
        b.step(charged=True); b.step(ms=19)
        self.assertEqual(len(b.pulses),1)
        b.step(); self.assertEqual(len(b.pulses),2)
        # Verifies requested delay, not actual electrical GP14 high duration.
        self.assertEqual(b.requested_delays,[5,5]); self.assertEqual(b.pins[14].level,0)
    def test_missing_drop_is_reported_without_permanent_lockout(self):
        b=Board(); b.ready(); b.step(held=True)
        b.step(ms=20); b.step(ms=230)
        self.assertEqual(len(b.pulses),2)
        self.assertEqual(b.events('DISCHARGE_FEEDBACK')[0][1],0)
    def test_short_ready_tap_between_polls_is_latched(self):
        b=Board(); b.ready(); b.step(tap=True)
        self.assertEqual(len(b.pulses),1)
    def test_unready_tap_does_not_fire_after_release_and_recharge(self):
        b=Board(); b.step(arm=True,charged=False); b.step(arm=False,tap=True)
        b.step(ms=250,charged=True); b.step(ms=20)
        self.assertEqual(len(b.pulses),0)
        self.assertIn('waiting_for_CHARGED',b.events('PRESS_NOT_FIRED'))
    def test_cooldown_tap_is_reported_and_not_queued(self):
        b=Board(); b.ready(); b.step(tap=True)
        b.step(ms=20); b.step(ms=20); b.step(tap=True)
        b.step(ms=300)
        self.assertEqual(len(b.pulses),1)
        self.assertIn('minimum_spacing',b.events('PRESS_NOT_FIRED'))
    def test_disarmed_tap_dumps_below_threshold_but_hold_does_not_repeat(self):
        b=Board(); b.step(held=True,charged=False)
        b.step(ms=3000)
        self.assertEqual(len(b.pulses),1); self.assertEqual(b.pins[20].level,0)
        b.step(held=False); b.step(ms=20); b.step(held=True)
        self.assertEqual(len(b.pulses),2)
    def test_button_bounce_does_not_make_extra_disarmed_pulse(self):
        b=Board(); b.step(held=True)
        for _ in range(4): b.step(held=False); b.step(held=True)
        b.step(ms=300)
        self.assertEqual(len(b.pulses),1)
    def test_arm_bounce_does_not_toggle_off(self):
        b=Board(); b.step(arm=True,charged=False)
        for _ in range(4): b.step(arm=False); b.step(arm=True)
        self.assertTrue(b.ns['enabled'])
        b.step(arm=False); b.step(ms=20); b.step(arm=True)
        self.assertFalse(b.ns['enabled']); self.assertEqual(b.pins[20].level,0)
    def test_release_stops_repeats(self):
        b=Board(); b.ready(); b.step(held=True)
        b.step(held=False); b.step(ms=300)
        self.assertEqual(len(b.pulses),1)
    def test_charge_edge_between_polls_resets_qualification(self):
        b=Board(); b.ready(); b.step(held=True)
        b.step(ms=20); b.charge(False); b.charge(True); b.step(ms=300)
        self.assertEqual(len(b.pulses),1)
        b.step(ms=20); self.assertEqual(len(b.pulses),2)
        self.assertEqual(b.events('DISCHARGE_FEEDBACK')[0][1],1)
    def test_final_charge_recheck_prevents_stale_qualification(self):
        b=Board(); b.ready(); b.step(held=True); b.step(ms=20)
        original=b.ns['report']
        def report(event,value):
            original(event,value)
            if event=='DISCHARGE_FEEDBACK': b.charge(False)
        b.ns['report']=report
        b.step(ms=250)
        self.assertEqual(len(b.pulses),1)
    def test_final_button_recheck_prevents_repeat_after_release(self):
        b=Board(); b.ready(); b.step(held=True); b.step(ms=20)
        original=b.ns['report']
        def report(event,value):
            original(event,value)
            if event=='DISCHARGE_FEEDBACK': b.pins[11].level=1
        b.ns['report']=report
        b.step(ms=250)
        self.assertEqual(len(b.pulses),1)
    def test_ticks_wrap(self):
        b=Board((1<<30)-100); b.ready(); b.step(held=True)
        b.step(ms=150,charged=False); b.step(ms=150,charged=True); b.step(ms=20)
        self.assertEqual(len(b.pulses),2)
    def test_timeout_stops_charger(self):
        b=Board(); b.step(arm=True,charged=False); b.step(arm=False)
        b.step(ms=60001)
        self.assertFalse(b.ns['enabled']); self.assertEqual(b.pins[20].level,0)
    def test_exception_during_trigger_leaves_both_outputs_low(self):
        b=Board(); b.step(arm=True,charged=False); b.step(arm=False,charged=True); b.step(ms=20)
        def fail(_): raise RuntimeError('simulated interruption')
        b.ns['utime'].sleep_us=fail
        with self.assertRaises(RuntimeError): b.step(held=True)
        self.assertEqual(b.pins[14].level,0); self.assertEqual(b.pins[20].level,0)
        self.assertIsNone(b.pins[11].handler); self.assertIsNone(b.pins[18].handler)
    def test_disarm_saves_counts_and_events_after_outputs_are_off(self):
        b=Board(); b.ready(); b.step(held=True)
        b.step(held=False,charged=False); b.step(ms=250)
        b.step(arm=True)
        record=json.loads(b.files['picoemp-last-run.json'])
        self.assertEqual(record['firmware'],'board1-recharge-v2')
        self.assertEqual(record['triggers'],1); self.assertEqual(record['presses'],1)
        self.assertTrue(any(e[1]=='PULSE' for e in record['events']))
    def test_disarmed_pulse_feedback_is_saved_without_rearming(self):
        b=Board(); b.step(tap=True); b.step(ms=250)
        record=json.loads(b.files['picoemp-last-run.json'])
        self.assertEqual(record['triggers'],1)
        self.assertTrue(any(e[1]=='DISCHARGE_FEEDBACK' for e in record['events']))
    def test_failed_log_write_does_not_raise_or_turn_outputs_on(self):
        b=Board(); b.step(tap=True)
        def fail(*args): raise OSError('simulated full filesystem')
        b.ns['open']=fail; b.step(ms=250)
        self.assertTrue(b.events('LOG_WRITE_FAILED'))
        self.assertEqual(b.pins[14].level,0); self.assertEqual(b.pins[20].level,0)
    def test_diagnostics_are_bounded_and_do_not_print_by_default(self):
        b=Board()
        for _ in range(100): b.step(charged=True); b.step(charged=False)
        self.assertEqual(len(b.ns['events']),64); self.assertFalse(b.logs)

if __name__=='__main__': unittest.main(verbosity=2)
