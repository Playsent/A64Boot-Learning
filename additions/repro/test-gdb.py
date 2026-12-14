#!/usr/bin/env python3
"""Use GDB remote stub to stop at the EL1 handler and inspect the saved BRK frame."""
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time

repo = Path(__file__).resolve().parent.parent
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
gdb = os.environ.get('GDB_MULTIARCH', 'gdb-multiarch')
with tempfile.TemporaryDirectory(prefix='a64-gdb-') as temp:
    env = os.environ.copy(); env['A64_LOADER_OUT'] = temp
    env['EXTRA_CFLAGS'] = '-DBOOT_TEST_EXCEPTION -g'
    subprocess.run(['bash', str(repo / 'repro/build-loader.sh')], env=env, check=True, stdout=subprocess.DEVNULL)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53', '-m', '1G',
           '-display', 'none', '-monitor', 'none', '-serial', 'null', '-S',
           '-gdb', f'tcp:127.0.0.1:{port}', '-device',
           f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        # GDB retries connection while QEMU starts; timeout prevents a hung test.
        script = Path(temp) / 'test.gdb'
        script.write_text(f'''set pagination off
set confirm off
set architecture aarch64
file {temp}/obj/bootloader.elf
target remote 127.0.0.1:{port}
break exception_handle
continue
printf "FRAME vector=%#lx esr=%#lx elr=%#lx far=%#lx spsr=%#lx currentel=%#lx\\n", *(unsigned long*)$x0, *(unsigned long*)($x0+112), *(unsigned long*)($x0+96), *(unsigned long*)($x0+120), *(unsigned long*)($x0+104), *(unsigned long*)($x0+128)
x/wx *(unsigned long*)($x0+96)
detach
quit
''')
        result = None
        for attempt in range(30):
            result = subprocess.run([gdb, '-q', '-nx', '-batch', '-x', str(script)],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20, text=True)
            if 'Connection refused' not in result.stdout: break
            time.sleep(0.1)
        out = result.stdout
        frame = re.search(r'FRAME vector=(0x[0-9a-f]+) esr=(0x[0-9a-f]+) elr=(0x[0-9a-f]+) far=(0x[0-9a-f]+|0) spsr=(0x[0-9a-f]+) currentel=(0x[0-9a-f]+)', out)
        if result.returncode or not frame:
            raise RuntimeError('GDB failed:\n' + out)
        vector, esr, elr, far, spsr, currentel = [int(v, 0) for v in frame.groups()]
        if vector != 4 or esr != 0xf2000000 or currentel != 4 or (spsr & 0xf) != 5 or not 0x40100000 <= elr < 0x40380000:
            raise RuntimeError('Unexpected exception frame:\n' + out)
        if not re.search(r'0x[0-9a-f]+(?:\s+<[^>]*>)?:\s+0xd4200000', out):
            raise RuntimeError('ELR does not point to BRK #0:\n' + out)
        print('QEMU GDB stub: BRK exception frame and faulting instruction verified')
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
