"""Lightweight static + range-streaming & prayer-time proxy server for BPMA Digital Signage."""

from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import re
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8001"))

_PRAYER_CACHE = {"date_key": "", "timestamp": 0.0, "payload": None}
_PRAYER_CACHE_TTL_SEC = 1800.0
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

_HIJRI_MONTHS_ID = [
    "Muharram", "Safar", "Rabiul Awal", "Rabiul Akhir",
    "Jumadil Awal", "Jumadil Akhir", "Rajab", "Syaban",
    "Ramadhan", "Syawal", "Zulqaidah", "Zulhijjah",
]


def _wib_now():
    """Return current datetime in Asia/Jakarta (UTC+7)."""
    return datetime.now(timezone(timedelta(hours=7)))


def _fetch_json(url, timeout=6):
    """Fetch and decode JSON from an external HTTP endpoint."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_prayer_payload():
    """Return cached or freshly fetched Banda Aceh prayer timings from Aladhan API."""
    now_dt = _wib_now()
    date_key = now_dt.strftime("%Y-%m-%d")
    now_ts = time.time()

    if (
        _PRAYER_CACHE["payload"]
        and _PRAYER_CACHE["date_key"] == date_key
        and (now_ts - _PRAYER_CACHE["timestamp"] < _PRAYER_CACHE_TTL_SEC)
    ):
        return _PRAYER_CACHE["payload"]

    date_param = now_dt.strftime("%d-%m-%Y")
    url = (
        f"https://api.aladhan.com/v1/timingsByCity/{date_param}"
        "?city=Banda%20Aceh&country=Indonesia&method=20"
    )
    try:
        data = _fetch_json(url, timeout=6)
        root = data.get("data") or {}
        timings = root.get("timings") or {}
        required = ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")
        if not all(k in timings for k in required):
            raise ValueError("Missing prayer timing fields")

        clean = lambda val: str(val).strip()[:5]
        hijri_obj = (root.get("date") or {}).get("hijri") or {}
        h_day = hijri_obj.get("day")
        h_month_num = (hijri_obj.get("month") or {}).get("number")
        h_year = hijri_obj.get("year")
        hijri_text = ""
        if h_day and h_year:
            idx = (int(h_month_num) - 1) if h_month_num else 0
            month_name = (
                _HIJRI_MONTHS_ID[idx]
                if 0 <= idx < len(_HIJRI_MONTHS_ID)
                else (hijri_obj.get("month") or {}).get("en", "")
            )
            hijri_text = f"{int(h_day)} {month_name} {h_year} H"

        payload = {
            "live": True,
            "city": "Banda Aceh",
            "dateKey": date_key,
            "hijri": hijri_text,
            "timings": {
                "SUBUH": clean(timings["Fajr"]),
                "SYURUK": clean(timings["Sunrise"]),
                "DZUHUR": clean(timings["Dhuhr"]),
                "ASHAR": clean(timings["Asr"]),
                "MAGHRIB": clean(timings["Maghrib"]),
                "ISYA": clean(timings["Isha"]),
            },
            "source": "Aladhan (Kemenag)",
            "updatedAt": now_dt.strftime("%H:%M:%S WIB"),
        }
        _PRAYER_CACHE["date_key"] = date_key
        _PRAYER_CACHE["timestamp"] = now_ts
        _PRAYER_CACHE["payload"] = payload
        return payload
    except Exception:
        if _PRAYER_CACHE["payload"] and _PRAYER_CACHE["date_key"] == date_key:
            return _PRAYER_CACHE["payload"]
        return {"live": False, "dateKey": date_key}


class SignageHandler(SimpleHTTPRequestHandler):
    """HTTP handler supporting CORS, no-store API JSON, and HTTP byte-range video streaming."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_range_file(self, path, send_body=True):
        """Serve a static file with HTTP 206 Partial Content support for smooth MP4 playback."""
        try:
            file_size = os.path.getsize(path)
        except OSError:
            self.send_error(404, "File not found")
            return True

        ctype, _ = mimetypes.guess_type(path)
        if not ctype:
            ctype = "application/octet-stream"

        range_header = self.headers.get("Range")
        if not range_header:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(file_size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            if send_body:
                self._stream_slice(path, 0, file_size)
            return True

        match = _RANGE_RE.match(range_header.strip())
        if not match or file_size == 0:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.end_headers()
            return True

        start_str, end_str = match.groups()
        if start_str == "" and end_str == "":
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.end_headers()
            return True

        if start_str == "":
            suffix_len = int(end_str)
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        else:
            start = int(start_str)
            end = int(end_str) if end_str != "" else file_size - 1

        if start >= file_size or end < start:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.end_headers()
            return True

        end = min(end, file_size - 1)
        length = end - start + 1

        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if send_body:
            self._stream_slice(path, start, length)
        return True

    def _stream_slice(self, path, offset, remaining):
        """Stream a byte slice from disk in chunks while ignoring client-aborted range seeks."""
        chunk_size = 262144
        try:
            with open(path, "rb") as fp:
                fp.seek(offset)
                while remaining > 0:
                    data = fp.read(min(chunk_size, remaining))
                    if not data:
                        break
                    self.wfile.write(data)
                    remaining -= len(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_HEAD(self):
        parsed = urllib.parse.urlparse(self.path)
        fs_path = self.translate_path(parsed.path)
        if os.path.isfile(fs_path):
            self._serve_range_file(fs_path, send_body=False)
            return
        super().do_HEAD()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/prayer":
            self._send_json(get_prayer_payload())
            return
        fs_path = self.translate_path(parsed.path)
        if os.path.isfile(fs_path):
            self._serve_range_file(fs_path, send_body=True)
            return
        super().do_GET()


if __name__ == "__main__":
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), SignageHandler)
    print(f"BPMA Digital Signage v2 server running at http://localhost:{PORT}")
    httpd.serve_forever()
