"""Build data/content.json from the three course .docx files (needs pandoc).

    python ingest.py MANUAL.docx NOTES.docx WORKBOOK.docx

content.json holds the quiz answer key: keep it on the server, never publish it.
"""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"


def to_md(docx, tag):
    out = subprocess.run(
        ["pandoc", str(Path(docx).resolve()), "-t", "gfm", "--wrap=none", f"--extract-media=media/{tag}"],
        cwd=DATA, check=True, capture_output=True, text=True).stdout
    return out


def blocks(md, pattern):
    """(match, body) for each heading matching pattern; body stops at the next heading of same/higher level."""
    lines, out, cur, fenced = md.split("\n"), [], None, False
    level = None
    for ln in lines:
        if ln.startswith("```"):
            fenced = not fenced
        h = None if fenced else re.match(r"^(#{1,6}) ", ln)
        if h and cur and len(h[1]) <= level:
            out.append((cur[0], "\n".join(cur[1]).strip())); cur = None
        m = None if fenced else re.match(pattern, ln)
        if m:
            cur, level = (m, []), len(h[1])
        elif cur:
            cur[1].append(ln)
    if cur:
        out.append((cur[0], "\n".join(cur[1]).strip()))
    return out


def minutes(text):
    h = re.search(r"(\d+)\s*h", text)
    m = re.search(r"(\d+)\s*min", text)
    total = (int(h[1]) * 60 if h else 0) + (int(m[1]) if m else 0)
    return total or 30


def numbered(text):
    items = []
    for ln in text.split("\n"):
        m = re.match(r"^(\d+)\.\s+(.*)", ln)
        if m:
            items.append(m[2].strip())
        elif items and ln.startswith("   ") and ln.strip():
            items[-1] += " " + ln.strip()
    return items


def exercises(md):
    out = []
    for m, body in blocks(md, r"^## (?:Exercise (\d+)\.(\d+)|Case (IC\.\d+)): (.*)$"):
        ident = m[3] or f"{m[1]}.{m[2]}"
        head = body.split("\n\n")[0]
        pts = re.search(r"Points:\*\*\s*(\d+)", head)
        tasks = re.search(r"\*\*Tasks\.\*\*(.*?)(?:\*\*Deliverable\.|\Z)", body, re.S)
        qs = numbered(tasks[1]) if tasks else []
        out.append({"id": ident, "title": m[4].strip(), "chapter": "Integrated cases" if m[3] else f"Chapter {m[1]}",
                    "points": int(pts[1]) if pts else 10,
                    "minutes": minutes(re.search(r"Time:\*\*\s*([^|\\\n]+)", head)[1]),
                    "body": body,
                    "tasks": [{"no": str(i + 1), "text": t} for i, t in enumerate(qs)] or [{"no": "1", "text": "Your answer"}]})
    return out


def labs(md):
    out = []
    for m, body in blocks(md, r"^## Lab (S\d+): (.*)$"):
        t = re.search(r"\|\s*Estimated time\s*\|\s*([^|]+)\|", body)
        diff = re.search(r"\|\s*Difficulty\s*\|\s*([^|]+)\|", body)
        total = re.search(r"\|\s*\*\*Total\*\*\s*\|\s*\*\*(\d+)\*\*", body)
        tasks = [{"no": x[1], "text": x[2].strip()} for x in
                 re.finditer(r"^\*\*Task ([AB]\d+) [—-] (.*?)\*\*", body, re.M)]
        aq = re.search(r"### Analysis Questions(.*?)(?:\n### |\Z)", body, re.S)
        if aq:
            tasks += [{"no": f"Q{i + 1}", "text": q} for i, q in enumerate(numbered(aq[1]))]
        out.append({"id": m[1], "title": m[2].strip(), "difficulty": diff[1].strip() if diff else "",
                    "minutes": minutes(t[1]) if t else 120, "points": int(total[1]) if total else 100,
                    "body": body, "tasks": tasks or [{"no": "1", "text": "Lab report"}]})
    return out


def quizzes(md):
    bank = []
    for m, body in blocks(md, r"^## A\.(\d+) Chapter \d+: (.*)$"):
        qpart, _, rest = body.partition("**Answer key**")
        key, expl_part = {}, rest.partition("**Explanations**")[2]
        rows = [[c.strip().strip("*") for c in r.strip().strip("|").split("|")]
                for r in rest.partition("**Explanations**")[0].split("\n") if r.strip().startswith("|") and set(r.strip()) - set("|-: ")]
        for a, b in zip(rows, rows[1:]):
            for n, v in zip(a, b):
                if n.isdigit() and v in "ABCD" and v:
                    key[int(n)] = v
        expl = numbered(expl_part)
        qs = []
        for q in re.split(r"^\*\*Q(?=\d+\.\*\*)", qpart, flags=re.M)[1:]:
            qm = re.match(r"(\d+)\.\*\*\s*(.*?)\n\s*\n(.*)", q, re.S)
            n = int(qm[1])
            opts = {o[1]: " ".join(o[2].split()) for o in
                    re.finditer(r"^- \*\*([A-D])\.\*\*\s*(.*?)(?=^- \*\*|\Z)", qm[3], re.M | re.S)}
            if len(opts) != 4 or n not in key:
                raise SystemExit(f"Question bank parse error: chapter {m[1]} Q{n}")
            qs.append({"no": str(n), "text": " ".join(qm[2].split()), "options": opts, "answer": key[n],
                       "explain": expl[n - 1] if n <= len(expl) else ""})
        bank.append({"id": f"CH{int(m[1]):02d}", "title": f"Chapter {m[1]}: {m[2].strip()}", "questions": qs})
    return bank


def chapters(md):
    out = []
    for m, body in blocks(md, r"^# Chapter (\d+): (.*)$"):
        parts = re.split(r"^## (.*)$", body, flags=re.M)
        secs = [{"title": t.strip(), "body": b.strip()} for t, b in zip(parts[1::2], parts[2::2])]
        out.append({"id": int(m[1]), "title": m[2].strip(), "sections": secs})
    return out


def main(manual, notes, workbook):
    DATA.mkdir(exist_ok=True)
    man, nts, wb = to_md(manual, "manual"), to_md(notes, "notes"), to_md(workbook, "workbook")
    content = {"chapters": chapters(nts), "quizzes": quizzes(nts), "exercises": exercises(wb), "labs": labs(man)}
    (DATA / "content.json").write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    (DATA / "content.vault").unlink(missing_ok=True)
    print("Now run: python manage.py protect")
    print({k: len(v) for k, v in content.items()},
          "questions:", sum(len(q["questions"]) for q in content["quizzes"]))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
