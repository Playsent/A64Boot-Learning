#!/usr/bin/env python3
"""Check the real Linux entry register state using QEMU's GDB stub."""
import os, re, socket, subprocess, tempfile, time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_v1 import package
repo = Path(__file__).resolve().parent.parent
work = Path(os.environ['A64_WORK'])
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
gdb = os.environ.get('GDB_MULTIARCH', 'gdb-multiarch')
with tempfile.TemporaryDirectory(prefix='a64-handoff-') as temp:
    temp = Path(temp)
    env = os.environ.copy(); env['A64_LOADER_OUT'] = str(temp); env['EXTRA_CFLAGS'] = '-g'
    subprocess.run(['bash', str(repo / 'repro/build-loader.sh')], env=env, check=True, stdout=subprocess.DEVNULL)
    (temp / 'bundle').write_bytes(package((work / 'output/images/Image').read_bytes(), (work / 'output/images/rootfs.cpio').read_bytes()))
    for virt in ('off', 'on'):
        subprocess.run([qemu, '-machine', f'virt,virtualization={virt},dumpdtb={temp}/virt.dtb', '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none'], check=True, stdout=subprocess.DEVNULL)
        with socket.socket() as sock: sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        cmd = [qemu, '-machine', f'virt,virtualization={virt}', '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none', '-monitor', 'none', '-serial', 'null', '-S', '-gdb', f'tcp:127.0.0.1:{port}',
               '-device', f'loader,file={temp}/virt.dtb,addr=0x4a000000,force-raw=on', '-device', f'loader,file={temp}/bundle,addr=0x50000000,force-raw=on', '-device', f'loader,file={temp}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            script = temp / 'handoff.gdb'
            script.write_text(f'''set pagination off
set confirm off
set architecture aarch64
file {temp}/obj/bootloader.elf
target remote 127.0.0.1:{port}
hbreak *0x40400000
continue
printf "HANDOFF x0=%#lx x1=%#lx x2=%#lx x3=%#lx cpsr=%#lx\\n", $x0, $x1, $x2, $x3, $cpsr
detach
quit
''')
            for attempt in range(30):
                result = subprocess.run([gdb, '-q', '-nx', '-batch', '-x', str(script)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45, text=True)
                if 'Connection refused' not in result.stdout: break
                time.sleep(.1)
            m = re.search(r'HANDOFF x0=(0x[0-9a-f]+|0) x1=(0x[0-9a-f]+|0) x2=(0x[0-9a-f]+|0) x3=(0x[0-9a-f]+|0) cpsr=(0x[0-9a-f]+|0)', result.stdout)
            if result.returncode or not m: raise RuntimeError('GDB handoff failed:\n' + result.stdout)
            x0,x1,x2,x3,cpsr = (int(x,0) for x in m.groups())
            if (x0,x1,x2,x3) != (0x4a100000,0,0,0) or cpsr & 0x3cf != 0x3c5:
                raise RuntimeError('Bad Linux handoff:\n' + result.stdout)
            print(f'QEMU GDB Linux handoff virtualization={virt}: x0-x3, EL1h, DAIF verified')
        finally:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
