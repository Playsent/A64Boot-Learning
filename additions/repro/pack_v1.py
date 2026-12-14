#!/usr/bin/env python3
"""Pack a versioned kernel/initramfs bundle for the fixed QEMU RAM backend."""
import argparse
import pathlib
import struct
import zlib
from pack_legacy import ARM64_MAGIC, KERNEL_ENTRY, INITRD_BASE

MAGIC = b'A64PKG1\0'
HEADER = struct.Struct('<8sIIQQQQII')
MAX_BUNDLE = 0x08000000
MAX_INITRD = 0x02000000


def package(kernel: bytes, initrd: bytes) -> bytes:
    if len(kernel) < 64:
        raise ValueError('ARM64 Image header is truncated')
    text_offset, runtime, flags = struct.unpack_from('<QQQ', kernel, 8)
    magic, = struct.unpack_from('<I', kernel, 56)
    if magic != ARM64_MAGIC or flags & 1 or not runtime:
        raise ValueError('unsupported ARM64 Image header')
    if text_offset >= INITRD_BASE - KERNEL_ENTRY or max(len(kernel), runtime) > INITRD_BASE - KERNEL_ENTRY - text_offset:
        raise ValueError('kernel load window overflow')
    if not initrd or len(initrd) > MAX_INITRD:
        raise ValueError('initramfs length outside destination window')
    koff = HEADER.size
    ioff = koff + len(kernel)
    total = ioff + len(initrd)
    if total > MAX_BUNDLE:
        raise ValueError('bundle exceeds preload window')
    header = HEADER.pack(MAGIC, 1, HEADER.size, total, koff, len(kernel), len(initrd),
                         zlib.crc32(kernel), zlib.crc32(initrd))
    return header + kernel + initrd


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kernel', type=pathlib.Path)
    p.add_argument('initrd', type=pathlib.Path)
    p.add_argument('output', type=pathlib.Path)
    a = p.parse_args()
    try:
        a.output.write_bytes(package(a.kernel.read_bytes(), a.initrd.read_bytes()))
    except (OSError, ValueError) as exc:
        p.error(str(exc))

if __name__ == '__main__':
    main()
