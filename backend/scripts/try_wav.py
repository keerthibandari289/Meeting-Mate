"""Send a WAV file to the local Meeting backend. Run with --help for usage."""

import argparse
import http.client
import os
from pathlib import Path


def main():
    sample = Path(__file__).resolve().parents[1] / "samples" / "meeting-90s.wav"
    parser = argparse.ArgumentParser(description="Upload a WAV to the local meeting duration API.")
    parser.add_argument("recording", nargs="?", type=Path, default=sample,
                        help="Path to a PCM WAV file. The default is the included 90-second recording.")
    options = parser.parse_args()

    connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=120)
    try:
        with options.recording.open("rb") as recording:
            size = os.fstat(recording.fileno()).st_size
            connection.request(
                "POST", "/audio/duration", body=recording,
                headers={"Content-Type": "audio/wav", "Content-Length": str(size)},
            )
            response = connection.getresponse()
            print(f"HTTP {response.status} {response.reason}")
            print(response.read().decode("utf-8", errors="replace"))
            return 0 if response.status == 200 else 1
    except FileNotFoundError:
        print(f"File not found: {options.recording}")
    except ConnectionRefusedError:
        print("Start run_local.py in another terminal, then run this command again.")
    except (OSError, http.client.HTTPException) as error:
        print(f"Upload failed: {error}")
    finally:
        connection.close()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
