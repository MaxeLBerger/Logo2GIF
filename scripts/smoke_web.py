from __future__ import annotations

import argparse
import uuid
import urllib.error
import urllib.request
from pathlib import Path


def _multipart_body(*, fields: dict[str, str], file_field: str, filename: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----logo2gif" + uuid.uuid4().hex

    def part(name: str, value: str) -> bytes:
        return (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{name}\"\r\n\r\n"
            f"{value}\r\n"
        ).encode("utf-8")

    def filepart(name: str) -> bytes:
        head = (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        return head + data + b"\r\n"

    body = b""
    for k, v in fields.items():
        body += part(k, v)
    body += filepart(file_field)
    body += f"--{boundary}--\r\n".encode("utf-8")
    return body, boundary


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8001")
    ap.add_argument("--file", default="input/spritecleaner.png")
    ap.add_argument("--fps", default="8")
    ap.add_argument("--frames", default="60")
    ap.add_argument("--loop", default="0")
    args = ap.parse_args()

    base = args.base.rstrip("/")
    file_path = Path(args.file)
    if not file_path.exists():
        raise SystemExit(f"Missing input file: {file_path}")

    body, boundary = _multipart_body(
        fields={"fps": str(args.fps), "frames": str(args.frames), "loop": str(args.loop)},
        file_field="file",
        filename=file_path.name,
        content_type="image/png",
        data=file_path.read_bytes(),
    )

    req = urllib.request.Request(base + "/run", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    req.add_header("Content-Length", str(len(body)))

    opener = urllib.request.build_opener(_NoRedirect())
    try:
        opener.open(req, timeout=300)
        raise SystemExit("Expected redirect")
    except urllib.error.HTTPError as e:
        if e.code != 303:
            raise SystemExit(f"Expected 303 redirect, got {e.code}")
        loc = e.headers.get("Location")
        if not loc or not loc.startswith("/job/"):
            raise SystemExit(f"Unexpected Location header: {loc}")
        job_id = loc.split("/job/")[1].strip()
        print("job", job_id)

    history_html = urllib.request.urlopen(base + "/history", timeout=60).read().decode("utf-8", "ignore")
    if job_id not in history_html:
        raise SystemExit("Job not found in /history")

    gif_resp = urllib.request.urlopen(base + f"/download/{job_id}/gif", timeout=300)
    ct = gif_resp.headers.get("Content-Type", "")
    data = gif_resp.read()
    if "image/gif" not in ct:
        raise SystemExit(f"Unexpected content type for gif: {ct}")
    if len(data) < 1000:
        raise SystemExit("Downloaded gif is unexpectedly small")
    print("gif_bytes", len(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
