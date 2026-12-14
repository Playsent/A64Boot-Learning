#!/usr/bin/env python3
"""Inject malformed bundle metadata and payloads into the QEMU boot path."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_v1 import HEADER, package

work = Path(os.environ.get('A64_WORK', str(Path.home() / 'a64boot-repro')))
out = Path(os.environ.get('A64_LOADER_OUT', str(work / 'loader')))
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
kernel = (work / 'output/images/Image').read_bytes()
initrd = Path(os.environ.get('A64_INITRAMFS', str(work / 'output/images/rootfs.cpio'))).read_bytes()
original = package(kernel, initrd)
with tempfile.TemporaryDirectory(prefix='a64-bundle-') as temp:
    dtb = Path(temp) / 'virt.dtb'
    subprocess.run([qemu, '-machine', f'virt,virtualization=off,dumpdtb={dtb}',
                    '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none'], check=True)
    for name in ('version', 'length', 'kernel_crc', 'initrd_crc', 'image_magic', 'offset_overflow', 'runtime_overlap'):
        data = bytearray(original)
        if name == 'version': struct.pack_into('<I', data, 8, 2)
        if name == 'length': struct.pack_into('<Q', data, 32, 0xffffffffffffffff)
        if name == 'kernel_crc': data[HEADER.size + 64] ^= 1
        if name == 'initrd_crc': data[HEADER.size + len(kernel)] ^= 1
        if name == 'image_magic':
            import zlib
            data[HEADER.size + 56] ^= 1
            struct.pack_into('<I', data, 48, zlib.crc32(data[HEADER.size:HEADER.size + len(kernel)]))
        if name in ('offset_overflow', 'runtime_overlap'):
            import zlib
            if name == 'offset_overflow': struct.pack_into('<Q', data, HEADER.size + 8, 0xffffffffffffffff)
            else: struct.pack_into('<Q', data, HEADER.size + 16, 0xffffffffffffffff)
            struct.pack_into('<I', data, 48, zlib.crc32(data[HEADER.size:HEADER.size + len(kernel)]))
        bundle = Path(temp) / 'bundle'
        bundle.write_bytes(data)
        cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53', '-m', '1G',
               '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
               '-device', f'loader,file={dtb},addr=0x4a000000,force-raw=on',
               '-device', f'loader,file={bundle},addr=0x50000000,force-raw=on',
               '-device', f'loader,file={out}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
        try:
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
        except subprocess.TimeoutExpired as exc:
            log = exc.stdout or b''
            if b'bundle validate failed' not in log or b'jump kernel' in log:
                raise SystemExit(f'{name}: not rejected: {log!r}')
            print(f'QEMU bundle {name}: rejected')
        else:
            raise SystemExit(f'{name}: QEMU exited {result.returncode}: {result.stderr!r}')
