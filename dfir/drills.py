"""Randomised, auto-marked skill drills. Correct by construction."""
import base64
import hashlib
import math
import random
from datetime import datetime, timedelta, timezone

from .checks import num, txt

UTC = timezone.utc
_rng = random.SystemRandom()
_F = "%Y-%m-%d %H:%M:%S"


def _when():
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=_rng.randrange(360 * 86400))


def timestamps(no):
    t, kind = _when(), _rng.choice(["Unix seconds", "Windows FILETIME", "WebKit microseconds"])
    unix = int(t.timestamp())
    value = {"Unix seconds": unix, "Windows FILETIME": (unix + 11644473600) * 10**7,
             "WebKit microseconds": (unix + 11644473600) * 10**6}[kind]
    return txt(no, f"Decode {kind} value {value} to UTC (YYYY-MM-DD HH:MM:SS).", t.strftime(_F))


def encoding(no):
    word = _rng.choice(["evidence", "exfiltrate", "payload", "custody", "keylogger"]) + str(_rng.randrange(10, 99))
    if _rng.random() < 0.5:
        return txt(no, f"Decode this Base64 string: {base64.b64encode(word.encode()).decode()}", word)
    return txt(no, f"Decode these hex bytes to ASCII: {word.encode().hex(' ')}", word)


def endian(no):
    v = _rng.randrange(10_000, 4_000_000_000)
    return num(no, f"Read the 32-bit little-endian value {v.to_bytes(4, 'little').hex(' ')} as decimal.", v)


def slack(no):
    size, cluster = _rng.randrange(600, 3_000_000), _rng.choice([4096, 8192, 32768])
    return num(no, f"A {size:,}-byte file is stored in {cluster:,}-byte clusters. Total slack in bytes?", -size % cluster)


def imaging(no):
    tb, rate = _rng.choice([0.5, 1, 2, 4]), _rng.choice([90, 120, 150, 250, 400])
    return num(no, f"Minutes to image a {tb} TB drive at {rate} MB/s (decimal units, whole minutes)?",
               math.floor(tb * 1e12 / (rate * 1e6) / 60 + 0.5), 1)


def signature(no):
    sigs = {"FF D8 FF E0": ["jpg", "jpeg"], "89 50 4E 47": ["png"], "25 50 44 46": ["pdf"],
            "50 4B 03 04": ["zip", "docx", "xlsx", "pptx"], "4D 5A 90 00": ["exe", "dll", "pe"],
            "47 49 46 38": ["gif"], "52 61 72 21": ["rar"]}
    head = _rng.choice(list(sigs))
    return txt(no, f"Which file type begins with the bytes {head}? (extension)", *sigs[head])


def hashing(no):
    s = f"case-{_rng.randrange(1000, 9999)}"
    return txt(no, f"First 12 hex characters of SHA-256 of the text '{s}' (no newline).",
               hashlib.sha256(s.encode()).hexdigest()[:12])


DRILLS = {"Timestamp decoding": timestamps, "Encodings": encoding, "Byte order": endian, "File slack": slack,
          "Imaging time": imaging, "File signatures": signature, "Hashing": hashing}


def build(topic, n=5):
    fns = list(DRILLS.values()) if topic == "Mixed" else [DRILLS[topic]]
    return [_rng.choice(fns)(str(i + 1)) for i in range(n)]
