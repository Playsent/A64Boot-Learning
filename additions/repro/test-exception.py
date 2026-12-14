#!/usr/bin/env python3
"""Build a deliberately faulting loader and check its EL1 diagnostics under QEMU."""
import os
from pathlib import Path
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
with tempfile.TemporaryDirectory(prefix='a64-exception-') as temp:
    env = os.environ.copy()
    env['A64_LOADER_OUT'] = temp
    env['EXTRA_CFLAGS'] = '-DBOOT_TEST_EXCEPTION'
    subprocess.run(['bash', str(repo / 'repro/build-loader.sh')], env=env, check=True)
    cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53',
           '-m', '1G', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
           '-device', f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b''
        for expected in (b'boot: exception occurred', b'current EL with SPx sync',
                         b'ESR_EL1     = 0x00000000F2000000', b'ELR_EL1',
                         b'FAR_EL1', b'SPSR_EL1', b'CurrentEL   = 0x0000000000000004',
                         b'system halted in exception handler'):
            if expected not in output:
                raise SystemExit(f'Missing {expected!r}; output: {output!r}')
        print('QEMU EL1 BRK exception diagnostics: PASS')
    else:
        raise SystemExit(f'QEMU exited unexpectedly ({result.returncode}): {result.stderr!r}')
