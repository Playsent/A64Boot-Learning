import struct
import unittest
import zlib
from pack_legacy import HEADER_SIZE, KERNEL_ENTRY, INITRD_BASE, MAGIC, package


def image(size=1024, image_size=None, text_offset=0):
    data = bytearray(size)
    struct.pack_into("<QQQ", data, 8, text_offset, size if image_size is None else image_size, 0)
    struct.pack_into("<I", data, 56, 0x644D5241)
    return bytes(data)


class PackageTest(unittest.TestCase):
    def test_layout_crc_and_padding(self):
        data = image()
        result = package(data)
        self.assertEqual(struct.unpack_from("<IIQQII", result),
                         (MAGIC, HEADER_SIZE, KERNEL_ENTRY, len(data), zlib.crc32(data), 0))
        self.assertEqual(result[32:HEADER_SIZE], bytes(HEADER_SIZE - 32))
        self.assertEqual(result[HEADER_SIZE:], data)

    def test_rejects_truncated_and_bad_magic(self):
        for data in (bytes(63), bytes(64)):
            with self.assertRaises(ValueError):
                package(data)

    def test_rejects_bad_load_address_and_overlapping_runtime(self):
        for data in (image(text_offset=0x80000), image(image_size=INITRD_BASE - KERNEL_ENTRY + 1),
                     image(image_size=0)):
            with self.assertRaises(ValueError):
                package(data)

    def test_rejects_big_endian(self):
        data = bytearray(image())
        struct.pack_into("<Q", data, 24, 1)
        with self.assertRaises(ValueError):
            package(data)


if __name__ == "__main__":
    unittest.main()
