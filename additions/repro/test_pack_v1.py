import struct
import unittest
import zlib
from pack_v1 import HEADER, MAGIC, package
from test_pack_legacy import image

class BundleTest(unittest.TestCase):
    def test_round_trip_layout_and_crcs(self):
        kernel, initrd = image(), b'initrd-data'
        result = package(kernel, initrd)
        magic, version, header, total, off, ks, rs, kc, rc = HEADER.unpack_from(result)
        self.assertEqual((magic, version, header, total, off, ks, rs),
                         (MAGIC, 1, HEADER.size, len(result), HEADER.size, len(kernel), len(initrd)))
        self.assertEqual((kc, rc), (zlib.crc32(kernel), zlib.crc32(initrd)))
        self.assertEqual(result[off:], kernel + initrd)

    def test_nonzero_text_offset_and_boundary(self):
        self.assertEqual(package(image(text_offset=0x80000), b'x')[HEADER.size:HEADER.size+8], image()[:8])
        for offset in (0x07c00000, 0xffffffffffffffff):
            with self.assertRaises(ValueError): package(image(text_offset=offset), b'x')
        with self.assertRaises(ValueError):
            package(image(text_offset=0x80000, image_size=0x07b80001), b'x')

    def test_rejects_invalid_input(self):
        for kernel, initrd in ((b'bad', b'x'), (image(), b''), (image(), bytes(0x02000001))):
            with self.assertRaises(ValueError):
                package(kernel, initrd)

if __name__ == '__main__':
    unittest.main()
