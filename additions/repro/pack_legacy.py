#!/usr/bin/env python3
"""Create the reference bootloader's legacy BIMG package, not the future v1 format."""
import argparse
import pathlib
import struct
import zlib

HEADER_SIZE = 0x80000
IMAGE_BASE = 0x40380000
KERNEL_ENTRY = IMAGE_BASE + HEADER_SIZE
INITRD_BASE = 0x48000000
MAGIC = 0x42494D47
ARM64_MAGIC = 0x644D5241


def package(kernel: bytes) -> bytes:
    if len(kernel) < 64:
        raise ValueError("ARM64 Image header is truncated")
    text_offset, image_size, flags = struct.unpack_from("<QQQ", kernel, 8)
    magic, = struct.unpack_from("<I", kernel, 56)
    if magic != ARM64_MAGIC:
        raise ValueError("ARM64 Image magic missing")
    if flags & 1:
        raise ValueError("big-endian kernel is unsupported")
    if not image_size:
        raise ValueError("legacy Image with zero image_size is unsupported")
    if text_offset > KERNEL_ENTRY or (KERNEL_ENTRY - text_offset) % 0x200000:
        raise ValueError("Image text_offset conflicts with fixed load address")
    if max(len(kernel), image_size) > INITRD_BASE - KERNEL_ENTRY:
        raise ValueError("kernel overlaps fixed initramfs address")
    crc = zlib.crc32(kernel)
    header = struct.pack("<IIQQII", MAGIC, HEADER_SIZE, KERNEL_ENTRY, len(kernel), crc, 0)
    return header + bytes(HEADER_SIZE - len(header)) + kernel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()
    try:
        result = package(args.image.read_bytes())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    args.output.write_bytes(result)


if __name__ == "__main__":
    main()
