import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from app.main import app


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "meeting-90s.wav"


def call_api(body=b"", *, path="/audio/duration", method="POST", media_type="audio/wav", length=None):
    environ = {
        "PATH_INFO": path,
        "REQUEST_METHOD": method,
        "CONTENT_TYPE": media_type,
        "CONTENT_LENGTH": str(len(body)) if length is None else length,
        "wsgi.input": io.BytesIO(body),
    }
    start_response = Mock()
    response = b"".join(app(environ, start_response))
    status, headers = start_response.call_args.args
    return int(status.split()[0]), dict(headers), json.loads(response)


class WavApiTests(unittest.TestCase):
    def test_90_second_recording(self):
        recording = SAMPLE.read_bytes()
        status, headers, result = call_api(recording)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(result, {"duration_minutes": 1.5, "size_bytes": len(recording)})

    def test_existing_read_endpoints(self):
        self.assertEqual(call_api(path="/health", method="GET")[2], {"status": "ok"})
        status, _, result = call_api(path="/languages", method="GET")
        self.assertEqual(status, 200)
        self.assertTrue({"en", "te", "ta"}.issubset(item["code"] for item in result["languages"]))

    def test_method_and_media_type(self):
        status, headers, _ = call_api(method="GET")
        self.assertEqual(status, 405)
        self.assertEqual(headers["Allow"], "POST")
        self.assertEqual(call_api(b"sample", media_type="audio/mpeg")[0], 415)

    def test_size_rules(self):
        for header, expected in [("", 411), ("no", 400), ("0", 400), ("1000000001", 413)]:
            with self.subTest(header=header):
                self.assertEqual(call_api(length=header)[0], expected)

    def test_interrupted_transfer(self):
        self.assertEqual(call_api(b"RIFF", length="100")[0], 400)

    def test_invalid_or_truncated_wav(self):
        data = SAMPLE.read_bytes()
        truncated = bytearray(data[:-100])
        truncated[4:8] = (len(truncated) - 8).to_bytes(4, "little")
        for recording in (b"plain text", data[:44], truncated):
            with self.subTest(length=len(recording)):
                self.assertEqual(call_api(recording)[0], 422)
