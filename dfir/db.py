"""SQLite storage. Every query is parameterised."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import crypto

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, user_code TEXT UNIQUE, username TEXT UNIQUE NOT NULL COLLATE NOCASE,
  full_name TEXT NOT NULL, email TEXT UNIQUE NOT NULL COLLATE NOCASE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'student' CHECK(role IN ('student','instructor','admin')),
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','active','disabled')),
  failed INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
  must_change INTEGER NOT NULL DEFAULT 0, session_ver INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  item_type TEXT NOT NULL, item_id TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL,
  started_at REAL NOT NULL, deadline REAL NOT NULL, submitted_at REAL,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','awaiting','marked')),
  score REAL, max_score REAL NOT NULL, late INTEGER NOT NULL DEFAULT 0,
  feedback TEXT, marked_by INTEGER, marked_at REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON attempts(user_id,item_type,item_id) WHERE status='open';
CREATE TABLE IF NOT EXISTS responses(
  attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
  question_no TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', correct INTEGER, marks REAL, max_marks REAL,
  PRIMARY KEY(attempt_id, question_no));
CREATE TABLE IF NOT EXISTS uploads(
  attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
  filename TEXT NOT NULL, data BLOB NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), category TEXT NOT NULL,
  subject TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','answered','closed')),
  unread INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS request_messages(
  id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id),
  author_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at REAL NOT NULL, user_id INTEGER, action TEXT NOT NULL, detail TEXT);
"""


def path():
    return Path(os.environ.get("DFIR_DB", Path(__file__).resolve().parent.parent / "data" / "dfir.db"))


@contextmanager
def connect():
    con = sqlite3.connect(path(), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        check = con.execute("SELECT value FROM settings WHERE name='key_check'").fetchone()
        if check is None:
            con.execute("INSERT INTO settings(name,value) VALUES('key_check',?)", (crypto.enc("ok"),))
        elif crypto.dec(check[0]) != "ok":
            raise crypto.KeyProblem("The master key does not match this database. Restore the original key.")
    try:
        os.chmod(path(), 0o600)
    except OSError:
        pass


def rows(sql, args=()):
    with connect() as con:
        return [{k: crypto.dec(r[k]) for k in r.keys()} for r in con.execute(sql, args)]


def row(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


def run(sql, args=()):
    with connect() as con:
        return con.execute(sql, args).lastrowid
