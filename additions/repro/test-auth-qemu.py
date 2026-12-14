#!/usr/bin/env python3
"""Test fail-closed signed bundle validation on the real QEMU loader."""
import os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_v1 import package
from sign_bundle import sign
work = Path(os.environ['A64_WORK'])
out = Path(os.environ['A64_LOADER_OUT'])
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
kernel = (work / 'output/images/Image').read_bytes()
initrd = (work / 'output/images/rootfs.cpio').read_bytes()
key = serialization.load_pem_private_key(Path(os.environ['A64_SIGNING_KEY']).read_bytes(), None)
raw = package(kernel, initrd)
signed = sign(raw, key)
cases = {}
cases['unsigned downgrade'] = raw
cases['wrong key'] = sign(raw, Ed25519PrivateKey.generate())
for name, offset in [('signature', 56), ('length', 16), ('digest', 24)]:
    data = bytearray(signed); data[offset] ^= 1; cases[name] = data
# Modify payload and repair its CRC, demonstrating that CRC is not authentication.
data = bytearray(signed); data[120 + 56 + 64] ^= 1
struct.pack_into('<I', data, 120 + 48, zlib.crc32(data[120 + 56:120 + 56 + len(kernel)]))
cases['payload with repaired CRC'] = data
with tempfile.TemporaryDirectory(prefix='a64-auth-') as temp:
    temp = Path(temp); dtb = temp / 'virt.dtb'; bundle = temp / 'bundle'
    subprocess.run([qemu, '-machine', f'virt,virtualization=off,dumpdtb={dtb}', '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none'], check=True, stdout=subprocess.DEVNULL)
    for name, data in cases.items():
        bundle.write_bytes(data)
        cmd = [qemu, '-machine', 'virt,virtualization=off', '-cpu', 'cortex-a53', '-m', '1G', '-display', 'none', '-monitor', 'none', '-serial', 'stdio',
               '-device', f'loader,file={dtb},addr=0x4a000000,force-raw=on',
               '-device', f'loader,file={bundle},addr=0x50000000,force-raw=on',
               '-device', f'loader,file={out}/obj/bootloader.bin,addr=0x40100000,cpu-num=0,force-raw=on']
        try: subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
        except subprocess.TimeoutExpired as exc:
            log = exc.stdout or b''
            if b'bundle validate failed' not in log or b'jump kernel' in log:
                raise SystemExit(f'{name}: not rejected: {log!r}')
            print(f'QEMU authentication {name}: rejected')
        else: raise SystemExit(f'{name}: QEMU unexpectedly exited')
