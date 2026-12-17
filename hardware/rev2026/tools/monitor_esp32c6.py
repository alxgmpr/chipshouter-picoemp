#!/usr/bin/env python3
"""Capture ESP32-C6 target without resetting it; verify results on the host.

uv run --with pyserial monitor_esp32c6.py PORT LOG [SECONDS]
Omit SECONDS to monitor until Ctrl-C. A serial failure ends capture, not proof
of a target fault. Boot lines, sequence discontinuities and silence are distinct.
"""
import json
import sys
import time
import serial


def main():
    port, path = sys.argv[1:3]
    duration = float(sys.argv[3]) if len(sys.argv) > 3 else float('inf')
    stream = serial.Serial()
    stream.port = port
    stream.baudrate = 115200
    stream.timeout = 1
    stream.dtr = False
    stream.rts = False
    stream.open()
    start = last_rx = last_report = time.monotonic()
    blocks = faults = boots = malformed = gaps = 0
    previous = None
    silent = False
    with stream, open(path, 'a', buffering=1) as log:
        try:
            while time.monotonic() - start < duration:
                raw = stream.readline()
                now = time.monotonic()
                if raw:
                    last_rx = now
                    silent = False
                    text = raw.decode('utf-8', errors='replace').strip()
                    log.write(json.dumps({'host_time': time.time(), 'raw': text}) + '\n')
                    try:
                        item = json.loads(text)
                        if item['event'] == 'boot':
                            boots += 1
                            previous = None
                            print('BOOT', text, flush=True)
                        elif item['event'] == 'heartbeat':
                            seq = item['seq']
                            if previous is not None and seq != previous + 1:
                                gaps += 1
                                print('SEQUENCE DISCONTINUITY', previous, seq, flush=True)
                            previous = seq
                            blocks += 1
                            if item['count'] != 10000 or item['sum'] != 49995000:
                                faults += 1
                                print('RESULT MISMATCH', text, flush=True)
                    except (ValueError, KeyError, TypeError):
                        malformed += 1
                        print('NON-HEARTBEAT', text, flush=True)
                if now - last_rx > 3 and not silent:
                    print('NO DATA for 3 seconds: target hang or connection issue', flush=True)
                    silent = True
                if now - last_report >= 5:
                    print('blocks=%d mismatches=%d boots=%d gaps=%d other=%d' %
                          (blocks, faults, boots, gaps, malformed), flush=True)
                    last_report = now
        except KeyboardInterrupt:
            pass
    print('FINAL blocks=%d mismatches=%d boots=%d gaps=%d other=%d' %
          (blocks, faults, boots, gaps, malformed), flush=True)


if __name__ == '__main__':
    main()
