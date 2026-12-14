#!/usr/bin/env python3
"""Exercise QEMU's fixed-address loader and PL011 without a Linux image."""
import os
import pathlib
import subprocess
import tempfile

cc = os.environ.get('CROSS_COMPILE', 'aarch64-linux-gnu-')
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'test.S').write_text('''.global _start
_start:
    ldr x0, =0x09000000
    mov w1, #65
    str w1, [x0]
1:  wfe
    b 1b
''')
    subprocess.run([cc + 'gcc', '-nostdlib', '-static', '-no-pie',
                    '-Wl,-Ttext=0x40100000', '-Wl,--build-id=none',
                    str(path / 'test.S'), '-o', str(path / 'test.elf')], check=True)
    subprocess.run([cc + 'objcopy', '-O', 'binary', str(path / 'test.elf'),
                    str(path / 'test.bin')], check=True)
    cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53',
           '-m', '1G', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
           '-device', f'loader,file={path / "test.bin"},addr=0x40100000,cpu-num=0,force-raw=on']
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
    except subprocess.TimeoutExpired as exc:
        if exc.stdout != b'A':
            raise SystemExit(f'Unexpected UART output: {exc.stdout!r}; stderr: {exc.stderr!r}')
        print('QEMU fixed-address loader and PL011: PASS')
    else:
        raise SystemExit(f'QEMU exited unexpectedly ({result.returncode}): {result.stderr.decode(errors="replace")}')
