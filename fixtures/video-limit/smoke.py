import base64
import hashlib
import unittest

from omlx.exceptions import InvalidRequestError
from omlx.utils.video import write_video_data_uri


class UploadSmokeTest(unittest.TestCase):
    def test_small_upload(self):
        payload = b"example video bytes"
        uri = "data:video/mp4;base64," + base64.b64encode(payload).decode()
        path, digest = write_video_data_uri(uri)
        try:
            self.assertEqual(path.read_bytes(), payload)
            self.assertEqual(path.suffix, ".mp4")
            self.assertEqual(digest, hashlib.sha256(payload).hexdigest())
        finally:
            path.unlink()

    def test_invalid_base64(self):
        with self.assertRaises(InvalidRequestError):
            write_video_data_uri("data:video/mp4;base64,%%%%")
