import base64
import binascii
import hashlib
from datetime import datetime, timedelta, timezone

import streamlit as st

from dfir import content, ui

SIGNATURES = {"FFD8FF": "JPEG image", "89504E470D0A1A0A": "PNG image", "25504446": "PDF document",
              "504B0304": "ZIP container (also DOCX, XLSX, APK)", "4D5A": "Windows executable (PE)",
              "7F454C46": "Linux executable (ELF)", "47494638": "GIF image", "52617221": "RAR archive",
              "377ABCAF271C": "7-Zip archive", "53514C69746520666F726D6174203300": "SQLite database",
              "D0CF11E0A1B11AE1": "OLE2 (legacy Office)", "1F8B08": "gzip"}


def notes(user):
    chapters = {c["id"]: c for c in content.load()["chapters"]}
    cid = st.selectbox("Chapter", list(chapters), format_func=lambda i: f"{i}. {chapters[i]['title']}", help="Type to search")
    sections = chapters[cid]["sections"]
    i = st.selectbox("Section", range(len(sections)), format_func=lambda i: sections[i]["title"])
    ui.markdown(sections[i]["body"])


def _epoch(value, kind):
    base1601, base1970 = datetime(1601, 1, 1, tzinfo=timezone.utc), datetime(1970, 1, 1, tzinfo=timezone.utc)
    return {"Unix seconds": lambda v: base1970 + timedelta(seconds=v),
            "Unix milliseconds": lambda v: base1970 + timedelta(milliseconds=v),
            "Windows FILETIME": lambda v: base1601 + timedelta(microseconds=v // 10),
            "WebKit/Chrome": lambda v: base1601 + timedelta(microseconds=v),
            "Cocoa/Apple": lambda v: datetime(2001, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=v)}[kind](value)


def toolbox(user):
    h, t, e, s = st.tabs(["Hash and verify", "Timestamps", "Encode / decode", "File signature"])
    with h:
        up = st.file_uploader("File (5 MB max)", key="hashfile")
        text = st.text_area("or text", key="hashtext")
        data = up.getvalue() if up else text.encode()
        if data:
            digests = {n: hashlib.new(n, data).hexdigest() for n in ("md5", "sha1", "sha256")}
            for n, d in digests.items():
                st.caption(n.upper())
                st.code(d, language=None)
            expected = st.text_input("Expected hash", help="Paste the hash recorded at acquisition").strip().lower()
            if expected:
                (st.success if expected in digests.values() else st.error)(
                    "Match" if expected in digests.values() else "No match")
    with t:
        kind = st.selectbox("Format", ["Unix seconds", "Unix milliseconds", "Windows FILETIME", "WebKit/Chrome", "Cocoa/Apple"],
                            help="FILETIME and WebKit count from 1601, Unix from 1970, Cocoa from 2001")
        raw = st.text_input("Value").strip()
        if raw:
            try:
                when = _epoch(int(raw), kind)
                st.success(f"UTC  {when:%Y-%m-%d %H:%M:%S}")
                st.info(f"WAT (UTC+1)  {when.astimezone(timezone(timedelta(hours=1))):%Y-%m-%d %H:%M:%S}")
            except (ValueError, OverflowError):
                st.error("Not a valid value for this format.")
    with e:
        mode = st.radio("Operation", ["Text → Base64", "Base64 → text", "Text → hex", "Hex → text"], horizontal=True)
        raw = st.text_area("Input", key="enc")
        if raw:
            try:
                out = {"Text → Base64": lambda: base64.b64encode(raw.encode()).decode(),
                       "Base64 → text": lambda: base64.b64decode(raw.strip(), validate=True).decode(errors="replace"),
                       "Text → hex": lambda: raw.encode().hex(" "),
                       "Hex → text": lambda: bytes.fromhex(raw).decode(errors="replace")}[mode]()
                st.code(out, language=None)
            except (ValueError, binascii.Error):
                st.error("Input is not valid for this operation.")
    with s:
        up = st.file_uploader("File", key="sigfile")
        if up:
            head = up.getvalue()[:32]
            found = [v for k, v in SIGNATURES.items() if head.hex().upper().startswith(k)]
            st.code(head.hex(" ").upper(), language=None)
            st.success(found[0]) if found else st.warning("Signature not in the reference table.")
