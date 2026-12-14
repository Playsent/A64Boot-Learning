#!/usr/bin/env python3
"""Exercise flash A/B selection with real kernel and initramfs under QEMU."""
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_v1 import package
work = Path(os.environ.get('A64_WORK', str(Path.home() / 'a64boot-repro')))
out = Path(os.environ.get('A64_LOADER_OUT', str(work / 'loader-ab')))
qemu = os.environ.get('QEMU_SYSTEM_AARCH64', 'qemu-system-aarch64')
kernel = (work / 'output/images/Image').read_bytes()
initrd = Path(os.environ.get('A64_INITRAMFS', str(work / 'output/images/rootfs.cpio'))).read_bytes()
good = package(kernel, initrd)
signed = os.environ.get('A64_TEST_SIGNED_AB') == '1'
if signed:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from sign_bundle import sign
    key = serialization.load_pem_private_key(Path(os.environ['A64_SIGNING_KEY']).read_bytes(), None)
    unsigned = good
    good = sign(good, key)
    wrong_key = sign(unsigned, Ed25519PrivateKey.generate())
assert len(good) <= 0x2000000
bad = bytearray(good)
bad[(120 if signed else 0) + 56 + 64] ^= 1
cases = [('valid-A', good, good, b'slot A selected'),
         ('fallback-B', bad, good, b'slot B selected'),
         ('both-bad', bad, bad, None)]
if signed:
    cases += [('wrong-key-fallback', wrong_key, good, b'slot B selected'),
              ('unsigned-fallback', unsigned, good, b'slot B selected'),
              ('no-downgrade', unsigned, wrong_key, None)]

with tempfile.TemporaryDirectory(prefix='a64-ab-') as t:
    t = Path(t)
    flash0, flash1, dtb = t / 'boot.flash', t / 'slots.flash', t / 'virt.dtb'
    loader = (out / 'obj/bootloader.bin').read_bytes()
    with flash0.open('wb') as f:
        f.write(loader); f.truncate(0x4000000)
    for name, a, b, selected in cases:
        with flash1.open('wb') as f:
            f.write(a); f.seek(0x2000000); f.write(b); f.truncate(0x4000000)
        drives = ['-drive', f'if=pflash,format=raw,readonly=on,file={flash0}',
                  '-drive', f'if=pflash,format=raw,readonly=on,file={flash1}']
        common = ['-cpu', 'cortex-a53', '-m', '1G', '-display', 'none'] + drives
        subprocess.run([qemu, '-machine', f'virt,virtualization=off,dumpdtb={dtb}'] + common,
                       check=True, stdout=subprocess.DEVNULL)
        proc = subprocess.Popen([qemu, '-machine', 'virt,virtualization=off'] + common +
            ['-monitor', 'none', '-serial', 'stdio', '-no-reboot',
             '-device', f'loader,file={dtb},addr=0x4a000000,force-raw=on'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        log = bytearray(); stage = 0; success = False
        sel = selectors.DefaultSelector(); sel.register(proc.stdout, selectors.EVENT_READ)
        try:
            deadline = time.monotonic() + int(os.environ.get('A64_BOOT_TIMEOUT', '120'))
            while time.monotonic() < deadline:
                if proc.poll() is not None: break
                for key, _ in sel.select(0.5):
                    chunk = os.read(key.fd, 65536)
                    if not chunk: break
                    log.extend(chunk)
                    if selected is None and b'bundle validate failed' in log:
                        success = b'slot A invalid; try slot B' in log and b'jump kernel' not in log
                        break
                    if selected is not None and stage == 0 and b'buildroot login:' in log:
                        proc.stdin.write(b'root\n'); proc.stdin.flush(); stage = 1
                    if stage == 1 and b'# ' in log:
                        proc.stdin.write(b'echo AB_SHELL_VERIFIED\n'); proc.stdin.flush(); stage = 2
                    if stage == 2 and b'\nAB_SHELL_VERIFIED\r\n' in log:
                        success = selected in log and b'boot: jump kernel' in log
                        if selected == b'slot B selected': success &= b'slot A invalid; try slot B' in log
                        break
                if success: break
            if not success: raise RuntimeError(f'{name} failed:\n{log[-12000:].decode(errors="replace")}')
            print(f'QEMU A/B {name}: PASS', flush=True)
        finally:
            sel.close(); proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
