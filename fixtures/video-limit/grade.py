"""Run from outside the tested checkout. The verdict is also the exit code."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


def grade(checkout):
    sys.path.insert(0, str(checkout.resolve()))
    from omlx.exceptions import InvalidRequestError
    from omlx.utils import video

    class SizeLimitTests(unittest.TestCase):
        def test_decoded_boundary(self):
            for limit in (3, 4, 5, 15, 16, 17):
                for length in (limit - 1, limit, limit + 1):
                    payload = bytes(range(length))
                    uri = "data:video/mp4;base64," + base64.b64encode(payload).decode()
                    with self.subTest(limit=limit, length=length), patch.object(
                        video, "DEFAULT_MAX_VIDEO_BYTES", limit
                    ):
                        if length > limit:
                            with self.assertRaisesRegex(InvalidRequestError, "exceeds"):
                                video.write_video_data_uri(uri)
                        else:
                            try:
                                path, digest = video.write_video_data_uri(uri)
                            except InvalidRequestError as exc:
                                self.fail(f"rejected valid {length}-byte upload: {exc}")
                            try:
                                self.assertEqual(payload, path.read_bytes())
                                self.assertEqual(path.suffix, ".mp4")
                                self.assertEqual(digest, hashlib.sha256(payload).hexdigest())
                            finally:
                                path.unlink()

        def test_invalid_inputs(self):
            for uri in ("data:video/mp4;base64,", "data:video/mp4;base64,X?==",
                        "data:text/plain;base64,YQ=="):
                with self.subTest(uri=uri), self.assertRaises(InvalidRequestError):
                    video.write_video_data_uri(uri)

        def test_oversized_before_decode(self):
            with patch.object(video, "DEFAULT_MAX_VIDEO_BYTES", 4), patch.object(
                video.base64, "b64decode", side_effect=AssertionError("decoded oversized input")
            ), self.assertRaisesRegex(InvalidRequestError, "exceeds"):
                video.write_video_data_uri("data:video/mp4;base64," + "QUJD" * 64)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SizeLimitTests)
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
    print(json.dumps({"tests": result.testsRun, "failures": [str(t) for t, _ in result.failures],
                      "errors": [str(t) for t, _ in result.errors], "passed": result.wasSuccessful()}))
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    sys.exit(grade(parser.parse_args().checkout))
