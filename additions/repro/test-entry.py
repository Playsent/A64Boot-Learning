#!/usr/bin/env python3
"""Verify both QEMU EL1 entry and EL2-to-EL1 transition with a rebuilt loader."""
import os
from pathlib import Path
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
with tempfile.TemporaryDirectory(prefix='a64-entry-') as temp:
    env = os.environ.copy()
    env['A64_LOADER_OUT'] = temp
    env.pop('EXTRA_CFLAGS', None)
    subprocess.run(['bash', str(repo / 'repro/build-loader.sh')], env=env, check=True)
    for virtual in ('off', 'on'):
        subprocess.run([qemu, '-machine', f'virt,virtualization={virtual},dumpdtb={temp}/virt.dtb', '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none'], check=True)
        cmd = [qemu, '-machine', f'virt,virtualization={virtual}', '-cpu', 'cortex-a53',
               '-m', '1G', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
               '-device', f'loader,file={temp}/virt.dtb,addr=0x4a000000,force-raw=on',
               '-device', f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
        try:
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
        except subprocess.TimeoutExpired as exc:
            output = exc.stdout or b''
            initial_el = b'2' if virtual == 'on' else b'1'
            for expected in (b'entry EL    = 0x000000000000000' + initial_el, b'EL1 physical counter ok', b'CurrentEL   = 0x0000000000000001', b'boot: mmu enabled',
                             b'bundle validate failed'):
                if expected not in output:
                    raise SystemExit(f'virtualization={virtual}: missing {expected!r}; {output!r}')
            print(f'QEMU virtualization={virtual} EL1 entry: PASS')
        else:
            raise SystemExit(f'QEMU exited unexpectedly ({result.returncode}): {result.stderr!r}')
    # The physical machine has 1G, but the injected DTB declares only 64M;
    # the fixed image/FDT working window must be rejected before validation.
    subprocess.run([qemu, '-machine', f'virt,virtualization=off,dumpdtb={temp}/small.dtb',
                    '-cpu', 'cortex-a53', '-m', '64M', '-display', 'none'], check=True)
    cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53', '-m', '1G',
           '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
           '-device', f'loader,file={temp}/small.dtb,addr=0x4a000000,force-raw=on',
           '-device', f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b''
        if b'FDT memory layout invalid' not in output or b'bundle validate' in output:
            raise SystemExit(f'Invalid RAM layout was not rejected: {output!r}')
        print('QEMU undersized DT memory: PASS')
    else:
        raise SystemExit(f'QEMU exited unexpectedly ({result.returncode}): {result.stderr!r}')
    # A forged total size must not let libfdt read into the runtime DTB window.
    import struct
    original = bytearray((Path(temp) / 'virt.dtb').read_bytes())
    for name, mutate in [('oversized', lambda b: struct.pack_into('>I', b, 4, 0x100001)),
                         ('struct-overflow', lambda b: struct.pack_into('>I', b, 8, 0xfffffff0)),
                         ('bad-magic', lambda b: struct.pack_into('>I', b, 0, 0))]:
        data = bytearray(original); mutate(data); path = Path(temp) / (name + '.dtb'); path.write_bytes(data)
        cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53', '-m', '1G',
               '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
               '-device', f'loader,file={path},addr=0x4a000000,force-raw=on',
               '-device', f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
        try: subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
        except subprocess.TimeoutExpired as exc:
            log = exc.stdout or b''
            if b'FDT memory layout invalid' not in log or b'bundle validate' in log:
                raise SystemExit(f'{name}: malformed FDT not rejected: {log!r}')
            print(f'QEMU malformed FDT {name}: rejected')
        else: raise SystemExit(f'{name}: QEMU unexpectedly exited')
