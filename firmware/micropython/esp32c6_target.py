"""Standalone ESP32-C6 EMFI target. Install as main.py; emits JSON lines."""
import machine
import time
import json

# Fixed expectations also checked by the host, independently of target state.
N = 10000
EXPECTED_COUNT = 10000
EXPECTED_SUM = 49995000


def compute():
    count = 0
    total = 0
    for i in range(N):
        count += 1
        total += i
    return count, total


def main():
    print(json.dumps({'event': 'boot', 'reset_cause': machine.reset_cause(),
                      'expected_count': EXPECTED_COUNT, 'expected_sum': EXPECTED_SUM}))
    seq = 0
    faults = 0
    while True:
        count, total = compute()
        if count != EXPECTED_COUNT or total != EXPECTED_SUM:
            faults += 1
        print(json.dumps({'event': 'heartbeat', 'seq': seq, 'count': count,
                          'sum': total, 'faults': faults, 'ms': time.ticks_ms()}))
        seq += 1
        time.sleep_ms(10)


main()
