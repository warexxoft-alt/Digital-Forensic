"""Timed attempts and marking. Time and marks are decided on the server from stored drafts."""
import hashlib
import json
import random
import re
import sqlite3
import time
from pathlib import Path

from . import checks, content, crypto, db, drills, security

GRACE = 5
LIMITS = {"quiz": 2, "check": 2, "exercise": 1, "lab": 1, "drill": None}
AUTO = ("quiz", "check", "drill")
UPLOAD_TYPES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04", ".png": b"\x89PNG", ".txt": b""}


class AssessmentError(Exception):
    pass


def _build(item_type, item_id):
    """-> (title, seconds, max_score, questions)"""
    if item_type == "quiz":
        q = content.find("quizzes", item_id)
        qs = [dict(x, kind="quiz") for x in q["questions"]]
        random.SystemRandom().shuffle(qs)
        return q["title"], 90 * len(qs), len(qs), qs
    if item_type == "check":
        e = content.find("exercises", item_id)
        qs = checks.build(item_id)
        return f"Check {item_id}: {e['title']}", e["minutes"] * 60, len(qs), qs
    if item_type == "drill":
        qs = drills.build(item_id)
        return f"Drill: {item_id}", 120 * len(qs), len(qs), qs
    kind = {"exercise": "exercises", "lab": "labs"}[item_type]
    x = content.find(kind, item_id)
    return f"{item_id}: {x['title']}", x["minutes"] * 60, x["points"], x["tasks"]


def used(user_id, item_type, item_id):
    return db.row("SELECT COUNT(*) n FROM attempts WHERE user_id=? AND item_type=? AND item_id=?",
                  (user_id, item_type, item_id))["n"]


def open_attempt(user_id, item_type, item_id):
    a = db.row("SELECT * FROM attempts WHERE user_id=? AND item_type=? AND item_id=? AND status='open'",
               (user_id, item_type, item_id))
    return a


def written_done(user_id, exercise_id):
    """A check shares its exercise's exhibits and reveals answers, so the written work comes first."""
    return bool(db.row("SELECT 1 x FROM attempts WHERE user_id=? AND item_type='exercise' AND item_id=? AND status<>'open'",
                       (user_id, exercise_id)))


def get(attempt_id, user_id):
    a = db.row("SELECT * FROM attempts WHERE id=? AND user_id=?", (attempt_id, user_id))
    if not a:
        raise AssessmentError("Attempt not found.")
    return a


def start(user_id, item_type, item_id):
    if item_type not in LIMITS:
        raise AssessmentError("Unknown activity.")
    a = open_attempt(user_id, item_type, item_id)
    if a:
        return a["id"]
    limit = LIMITS[item_type]
    if limit and used(user_id, item_type, item_id) >= limit:
        raise AssessmentError("No attempts left.")
    if item_type == "check" and not written_done(user_id, item_id):
        raise AssessmentError("Submit the written answer for this exercise first.")
    title, seconds, max_score, qs = _build(item_type, item_id)
    now = time.time()
    try:
        aid = db.run("INSERT INTO attempts(user_id,item_type,item_id,title,payload,started_at,deadline,max_score)"
                     " VALUES(?,?,?,?,?,?,?,?)",
                     (user_id, item_type, item_id, title, crypto.enc(json.dumps(qs)), now, now + seconds, max_score))
    except sqlite3.IntegrityError:
        return open_attempt(user_id, item_type, item_id)["id"]
    security.audit(user_id, "attempt_start", f"{item_type}:{item_id}")
    return aid


def answers(attempt_id):
    return {r["question_no"]: r["answer"] for r in
            db.rows("SELECT question_no,answer FROM responses WHERE attempt_id=?", (attempt_id,))}


def save(user_id, attempt_id, question_no, answer):
    a = get(attempt_id, user_id)
    if a["status"] != "open":
        raise AssessmentError("Already submitted.")
    if a["item_type"] in AUTO and time.time() > a["deadline"] + GRACE:
        raise AssessmentError("Time is up.")
    if question_no not in {q["no"] for q in json.loads(a["payload"])}:
        raise AssessmentError("Unknown question.")
    db.run("INSERT INTO responses(attempt_id,question_no,answer) VALUES(?,?,?) "
           "ON CONFLICT(attempt_id,question_no) DO UPDATE SET answer=excluded.answer",
           (attempt_id, question_no, crypto.enc(str(answer or "")[:8000])))


def _norm(s):
    return re.sub(r"\s+", " ", str(s).strip().lower()).rstrip(".")


def is_correct(q, given):
    given = str(given or "").strip()
    if not given:
        return False
    if q["kind"] in ("quiz", "choice"):
        return given == q["answer"]
    if q["kind"] == "number":
        try:
            return abs(float(given.replace(",", "").replace(" ", "")) - q["answer"]) <= q["tol"] + 1e-9
        except ValueError:
            return False
    return _norm(given) in {_norm(x) for x in q["answer"]}


def submit(user_id, attempt_id):
    a = get(attempt_id, user_id)
    if a["status"] != "open":
        return a
    now, qs, given = time.time(), json.loads(a["payload"]), answers(attempt_id)
    late = int(now > a["deadline"] + GRACE)
    with db.connect() as con:
        if a["item_type"] in AUTO:
            total = 0
            for q in qs:
                ok = is_correct(q, given.get(q["no"]))
                total += ok
                con.execute("INSERT INTO responses(attempt_id,question_no,answer,correct,marks,max_marks)"
                            " VALUES(?,?,?,?,?,1) ON CONFLICT(attempt_id,question_no) DO UPDATE SET"
                            " correct=excluded.correct, marks=excluded.marks, max_marks=1",
                            (attempt_id, q["no"], crypto.enc(given.get(q["no"], "")), int(ok), int(ok)))
            # Answers cannot be saved after the deadline, so an auto-marked attempt is never penalised twice.
            con.execute("UPDATE attempts SET status='marked', score=?, submitted_at=? WHERE id=? AND status='open'",
                        (total, min(now, a["deadline"]), attempt_id))
        else:
            for q in qs:
                con.execute("INSERT OR IGNORE INTO responses(attempt_id,question_no) VALUES(?,?)", (attempt_id, q["no"]))
            con.execute("UPDATE attempts SET status='awaiting', late=?, submitted_at=? WHERE id=? AND status='open'",
                        (late, now, attempt_id))
    security.audit(user_id, "attempt_submit", f"attempt={attempt_id}")
    return get(attempt_id, user_id)


def expire(user_id):
    """Auto-submit any auto-marked attempt whose time has run out."""
    for a in db.rows("SELECT id FROM attempts WHERE user_id=? AND status='open' AND deadline<? AND item_type IN (?,?,?)",
                     (user_id, time.time() - GRACE, *AUTO)):
        submit(user_id, a["id"])


def attach(user_id, attempt_id, filename, data):
    a = get(attempt_id, user_id)
    if a["status"] != "open" or a["item_type"] in AUTO:
        raise AssessmentError("Uploads are closed.")
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(filename).name)[-80:]
    ext = Path(name).suffix.lower()
    if ext not in UPLOAD_TYPES or not data.startswith(UPLOAD_TYPES[ext]):
        raise AssessmentError("Only genuine PDF, DOCX, PNG or TXT files are accepted.")
    if len(data) > 5 * 1024 * 1024:
        raise AssessmentError("File is larger than 5 MB.")
    digest = hashlib.sha256(data).hexdigest()
    db.run("INSERT INTO uploads(attempt_id,filename,data,sha256) VALUES(?,?,?,?) ON CONFLICT(attempt_id) DO UPDATE SET"
           " filename=excluded.filename, data=excluded.data, sha256=excluded.sha256", (attempt_id, crypto.enc(name), crypto.seal_bytes(data), digest))
    return digest


def mark(actor_id, attempt_id, score, feedback):
    security.require(actor_id, "instructor", "admin")
    a = db.row("SELECT * FROM attempts WHERE id=?", (attempt_id,))
    if not a or a["status"] == "open" or a["item_type"] in AUTO:
        raise AssessmentError("This attempt cannot be marked.")
    if a["user_id"] == actor_id:
        raise AssessmentError("You cannot mark your own work.")
    if not 0 <= score <= a["max_score"]:
        raise AssessmentError(f"Score must be between 0 and {a['max_score']:g}.")
    db.run("UPDATE attempts SET status='marked', score=?, feedback=?, marked_by=?, marked_at=? WHERE id=?",
           (score, crypto.enc(feedback[:4000]), actor_id, time.time(), attempt_id))
    security.audit(actor_id, "marked", f"attempt={attempt_id} score={score}")


def reopen(actor_id, attempt_id):
    """Void an attempt so the student can retake it."""
    security.require(actor_id, "instructor", "admin")
    a = db.row("SELECT * FROM attempts WHERE id=?", (attempt_id,))
    if not a or a["user_id"] == actor_id:
        raise AssessmentError("Attempt cannot be voided.")
    db.run("DELETE FROM attempts WHERE id=?", (attempt_id,))
    security.audit(actor_id, "attempt_voided",
                   f"attempt={attempt_id} user={a['user_id']} {a['item_type']}:{a['item_id']} score={a['score']}")
