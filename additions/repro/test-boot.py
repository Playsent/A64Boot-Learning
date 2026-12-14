#!/usr/bin/env python3
"""Boot the real Buildroot system and execute a command at its serial shell."""
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

repo = Path(__file__).resolve().parent.parent
proc = subprocess.Popen(['bash', str(repo / 'repro/run-qemu.sh')], stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
sel = selectors.DefaultSelector()
sel.register(proc.stdout, selectors.EVENT_READ)
log = bytearray()
deadline = time.monotonic() + int(os.environ.get('A64_BOOT_TIMEOUT', '120'))
stage = 0
try:
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f'QEMU exited with {proc.returncode}')
        for key, _ in sel.select(timeout=0.5):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                raise RuntimeError('QEMU output closed')
            log.extend(chunk)
            if stage == 0 and b'buildroot login:' in log:
                proc.stdin.write(b'root\n'); proc.stdin.flush(); stage = 1
            if stage == 1 and b'# ' in log:
                proc.stdin.write(b'echo A64BOOT_SHELL_VERIFIED\n'); proc.stdin.flush(); stage = 2
            if stage == 2 and b'\nA64BOOT_SHELL_VERIFIED\r\n' in log:
                for expected in (b'boot: CurrentEL   = 0x0000000000000001', b'boot: data relocation ok', b'boot: EL1 physical counter ok', b'boot: bundle CRCs ok', b'boot: fdt runtime fixup OK',
                                 b'boot: jump kernel', b'Run /sbin/init as init process'):
                    if expected not in log:
                        raise RuntimeError(f'missing boot marker: {expected!r}')
                if os.environ.get('A64_TEST_MMU') == '1':
                    for marker in (b'boot: MMU attributes and access verified',
                                   b'boot: handoff MMU/cache disabled verified'):
                        if marker not in log:
                            raise RuntimeError(f'missing MMU test marker: {marker!r}')
                expected_entry = os.environ.get('A64_EXPECT_KERNEL_ENTRY')
                if expected_entry and ('boot: kernel entry = 0x' + expected_entry).encode() not in log:
                    raise RuntimeError('unexpected kernel entry address')
                initial_el = b'2' if os.environ.get('A64_VIRTUALIZATION', 'off') == 'on' else b'1'
                if b'boot: entry EL    = 0x000000000000000' + initial_el not in log:
                    raise RuntimeError('unexpected entry exception level')
                print('Bootloader -> Linux -> initramfs -> BusyBox shell: PASS')
                sys.exit(0)
    raise RuntimeError('boot timed out')
except Exception as exc:
    print(f'FAIL: {exc}', file=sys.stderr)
    print(log[-12000:].decode(errors='replace'), file=sys.stderr)
    sys.exit(1)
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait()
    log_path = os.environ.get('A64_BOOT_LOG')
    if log_path:
        Path(log_path).write_bytes(log)
