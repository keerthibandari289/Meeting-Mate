import unittest

from app.uploads import UploadTooLarge, receive_upload, validate_upload_size


class UploadTests(unittest.TestCase):
    def test_size_limits(self):
        validate_upload_size(1_000_000_000)
        with self.assertRaises(UploadTooLarge):
            validate_upload_size(1_000_000_001)
        with self.assertRaises(ValueError):
            validate_upload_size(0)

    def test_complete_upload(self):
        with receive_upload([b"ab", b"cd"], 4) as path:
            self.assertEqual(path.read_bytes(), b"abcd")
        self.assertFalse(path.exists())

    def test_incomplete_upload(self):
        with self.assertRaisesRegex(ValueError, "ended early"):
            with receive_upload([b"abc"], 4):
                pass

    def test_extra_bytes(self):
        with self.assertRaisesRegex(ValueError, "more bytes"):
            with receive_upload([b"abcde"], 4):
                pass