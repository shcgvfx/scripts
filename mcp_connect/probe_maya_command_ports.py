"""Read-only probes of Maya's existing command ports; no UI automation."""
import socket
import struct
import argparse
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--attempts', type=int, default=1)
parser.add_argument('--ports', type=int, nargs='+', default=[7001, 7002])
args = parser.parse_args()
deadline = time.monotonic() + 10
failures = 0

for index in range(args.attempts):
  for port in args.ports:
    if time.monotonic() >= deadline:
        print('FAIL: no verified command response within 10 seconds')
        raise SystemExit(1)
    command = b'print("MCA_PROBE_24681357");\n' if port != 7002 else b'print("MCA_PROBE_24681357")\n'
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=3) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
            sock.settimeout(3)
            sock.sendall(command + b'\x00')
            response = sock.recv(4096)
            if response or args.attempts == 1:
                print(index, port, repr(response))
            if b'MCA_PROBE_24681357' in response:
                raise SystemExit(0)
    except OSError as error:
        failures += 1
        if args.attempts == 1:
            print(port, type(error).__name__, str(error))
print('FAIL: no verified command response; socket errors:', failures)
raise SystemExit(1)
