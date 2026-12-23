"""Import a PowerPoint deck into the administrator-only library.
Needs python-pptx, LibreOffice and poppler (pdftoppm). Afterwards run: python manage.py protect

    python ingest_deck.py DECK.pptx
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pptx import Presentation

from dfir.content import DATA

# Points an instructor should check before presenting (slide number -> note).
REVIEW = {
    27: "AD1 is a logical image container. It does not by itself capture deleted or unallocated disk space. "
        "Running an imager on a suspect machine also changes it: prefer a portable copy on external media.",
    46: "VirtualBox NAT is not isolation from the local network: guests can normally reach the internet and "
        "devices on the host's LAN. Use Internal or Host-only networking before handling malware or evidence.",
}


def main(source):
    out = DATA / "deck"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "deck.pptx"
        shutil.copyfile(source, work)
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(work)], check=True,
                       capture_output=True)
        subprocess.run(["pdftoppm", "-r", "120", "-png", str(Path(tmp) / "deck.pdf"), str(Path(tmp) / "s")], check=True)
        images = sorted(Path(tmp).glob("s-*.png"), key=lambda p: int(p.stem.split("-")[1]))
        slides = []
        for n, slide in enumerate(Presentation(str(work)).slides, 1):
            texts = [s.text_frame.text.strip() for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()]
            footer = ("DFIR Training", "DFIR Lab Setup", "THE SILENT DEFENDER")
            body = [t for t in texts if not t.startswith(footer) and not t.replace(" ", "").replace("/", "").isdigit()]
            title = next((t for t in body if len(t) > 5 and not t.isupper()), body[0] if body else f"Slide {n}")
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.has_notes_slide else ""
            slides.append({"no": n, "title": " ".join(title.split())[:90], "text": body, "notes": notes,
                           "review": REVIEW.get(n, ""), "raw": " ".join(" ".join(texts).split())})
            shutil.copyfile(images[n - 1], out / f"{n:03d}.png")
    shutil.copyfile(source, out / "original.pptx")
    start = next((s["no"] for s in slides if "DFIR Lab Setup" in s["raw"]), None)
    for s in slides:
        del s["raw"]
    modules = [{"name": "DFIR fundamentals", "first": 1, "last": (start or len(slides) + 1) - 1}]
    if start:
        modules.append({"name": "Lab setup: VirtualBox and FTK Imager", "first": start, "last": len(slides)})
    name = Path(source).stem.replace("_", " ")
    (out / "index.json").write_text(json.dumps({"name": name, "modules": modules, "slides": slides},
                                               ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(DATA / "vault_deck", ignore_errors=True)
    print(f"{len(slides)} slides imported. Now run: python manage.py protect")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
