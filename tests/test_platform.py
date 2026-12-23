import json
import os
import tempfile
import time
import zipfile
import io
import shutil
import sqlite3

import pytest

os.environ["DFIR_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DFIR_KEY_FILE"] = os.path.join(tempfile.mkdtemp(), "master.key")
from streamlit.testing.v1 import AppTest  # noqa: E402

from dfir import assessment as A, checks, content, crypto, db, drills, package, policy, reports, security as S  # noqa: E402

PW = "Str0ng!Passw0rd"


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DFIR_DB", str(tmp_path / "t.db"))
    db.init()


def user(name, role="student", status="active"):
    return S.register(name, name.title() + " Person", f"{name}@example.org", PW, role, status)


def right(q):
    a = q["answer"]
    return a[0] if isinstance(a, list) else str(a)


def fill(uid, aid):
    for q in json.loads(A.get(aid, uid)["payload"]):
        A.save(uid, aid, q["no"], right(q))


def test_registration_approval_and_lockout():
    admin = user("boss", "admin")
    uid = user("ada", status="pending")
    with pytest.raises(S.AuthError, match="awaiting"):
        S.login("ada", PW)
    S.set_account(admin, uid, status="active")
    assert S.login("ADA", PW)[0] == uid
    for _ in range(S.MAX_FAILED):
        with pytest.raises(S.AuthError):
            S.login("ada", "wrong")
    with pytest.raises(S.AuthError, match="locked"):
        S.login("ada", PW)
    assert PW not in db.row("SELECT password_hash h FROM users WHERE id=?", (uid,))["h"]


@pytest.mark.parametrize("bad", ["short1!A", "alllowercase1!", "NoDigitsHere!!", "Ada!Ada!Ada1x"])
def test_weak_passwords_rejected(bad):
    with pytest.raises(S.AuthError):
        S.register("ada", "Ada L", "ada@example.org", bad)


def test_roles_and_revocation():
    admin, ada, bob = user("boss", "admin"), user("ada"), user("bob")
    with pytest.raises(PermissionError):
        S.set_account(ada, bob, role="admin")
    _, ver = S.login("ada", PW)
    S.set_account(admin, ada, status="disabled")
    assert S.current_user(ada, ver) is None


def test_every_quiz_check_and_drill_can_score_full_marks():
    uid = user("ada")
    items = ([("quiz", q["id"]) for q in content.load()["quizzes"]] + [("check", c) for c in checks.CHECKS]
             + [("drill", t) for t in [*drills.DRILLS, "Mixed"]])
    with pytest.raises(A.AssessmentError, match="written"):
        A.start(uid, "check", "1.3")
    for c in checks.CHECKS:
        A.submit(uid, A.start(uid, "exercise", c))
    for kind, item in items:
        aid = A.start(uid, kind, item)
        fill(uid, aid)
        a = A.submit(uid, aid)
        assert a["score"] == a["max_score"], (kind, item)


def test_attempt_limit_timeout_and_ownership():
    ada, bob = user("ada"), user("bob")
    aid = A.start(ada, "quiz", "CH01")
    assert A.start(ada, "quiz", "CH01") == aid
    with pytest.raises(A.AssessmentError):
        A.save(bob, aid, "1", "A")
    fill(ada, aid)
    db.run("UPDATE attempts SET deadline=? WHERE id=?", (time.time() - 60, aid))
    with pytest.raises(A.AssessmentError, match="Time"):
        A.save(ada, aid, "1", "B")
    A.expire(ada)
    assert A.get(aid, ada)["score"] == 10
    A.submit(ada, A.start(ada, "quiz", "CH01"))
    with pytest.raises(A.AssessmentError, match="No attempts"):
        A.start(ada, "quiz", "CH01")


def test_written_work_marking_upload_and_reports():
    ada, tutor = user("ada"), user("tutor", "instructor")
    aid = A.start(ada, "exercise", "1.1")
    A.save(ada, aid, "1", "=HYPERLINK(1)")
    with pytest.raises(A.AssessmentError):
        A.attach(ada, aid, "x.pdf", b"MZ not a pdf")
    A.attach(ada, aid, "../../x.pdf", b"%PDF-1.4")
    assert "/" not in db.row("SELECT filename f FROM uploads")["f"]
    A.submit(ada, aid)
    with pytest.raises(PermissionError):
        A.mark(ada, aid, 10, "")
    with pytest.raises(A.AssessmentError):
        A.mark(tutor, aid, 11, "")
    A.mark(tutor, aid, 8, "=cmd <b>good</b> & clear")
    df = reports.results(ada)
    assert df.iloc[0]["Percent"] == 80
    assert b"'=cmd" in reports.to_csv(df)
    assert reports.to_pdf(df, "R <x>").startswith(b"%PDF")
    assert reports.to_xlsx(df)[:2] == b"PK"


def app(uid):
    at = AppTest.from_file("../app.py", default_timeout=60)
    at.session_state["uid"], at.session_state["ver"] = uid, 0
    return at


@pytest.mark.parametrize("role", ["student", "instructor", "admin"])
def test_app_boots_for_each_role(role):
    at = app(user("zed", role)).run()
    assert not at.exception


def test_login_screen():
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    assert not at.exception and at.text_input


def _page(module, name, uid):
    def script(module, name, uid):
        import importlib

        from dfir import db
        fn = getattr(importlib.import_module(f"views.{module}"), name)
        fn(db.row("SELECT * FROM users WHERE id=?", (uid,)))
    return AppTest.from_function(script, args=(module, name, uid), default_timeout=90).run()


@pytest.mark.parametrize("module,name", [
    ("activities", "quizzes"), ("activities", "exercises"), ("activities", "labs"), ("activities", "skill_drills"),
    ("learn", "notes"), ("learn", "toolbox"), ("progress", "dashboard"), ("progress", "my_progress"),
    ("staff", "marking"), ("staff", "gradebook"), ("staff", "admin"), ("deck", "show"), ("tutorial", "show"), ("support", "show")])
def test_every_page_renders_with_data(module, name):
    admin, ada = user("boss", "admin"), user("ada")
    for uid in (admin, ada):
        A.submit(uid, A.start(uid, "quiz", "CH02"))
        A.submit(uid, A.start(uid, "exercise", "1.1"))
    at = _page(module, name, admin)
    assert not at.exception, at.exception


def test_start_answer_submit_through_the_ui():
    uid = user("ada")
    at = _page("activities", "quizzes", uid)
    at.button[0].click().run()
    assert len(at.radio) == 10
    at.radio[0].set_value("A").run()
    assert list(A.answers(1).values()) == ["A"]
    at.checkbox[0].check().run()
    next(b for b in at.button if b.label == "Submit for marking").click().run()
    assert not at.exception and A.get(1, uid)["status"] == "marked"


def test_personal_data_is_encrypted_at_rest_and_erasable():
    admin, ada = user("boss", "admin"), user("ada")
    aid = A.start(ada, "exercise", "1.1")
    A.save(ada, aid, "1", "SECRET-ANSWER")
    A.attach(ada, aid, "n.txt", b"SECRET-FILE")
    A.submit(ada, aid)
    raw = "\n".join(sqlite3.connect(db.path()).iterdump())
    for secret in ("SECRET-ANSWER", "ada@example.org", "Ada Person", "SECRET-FILE"):
        assert secret not in raw
    assert A.answers(aid)["1"] == "SECRET-ANSWER"
    with pytest.raises(S.AuthError):
        user("ADA")  # duplicate username/e-mail still refused
    with pytest.raises(PermissionError):
        S.erase(ada, admin)
    S.erase(admin, ada)
    assert A.answers(aid)["1"] == "" and db.row("SELECT full_name n FROM users WHERE id=?", (ada,))["n"] == "Erased user"


def test_wrong_key_is_refused(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("DFIR_MASTER_KEY", Fernet.generate_key().decode())
    with pytest.raises(crypto.KeyProblem):
        db.init()


def test_downloads_are_admin_only_by_default():
    admin, ada, bob, tutor = user("boss", "admin"), user("ada"), user("bob"), user("tutor", "instructor")
    for u in (ada, bob):
        A.submit(u, A.start(u, "quiz", "CH01"))
    mine, everyone = reports.results(ada), reports.results()
    for who in (ada, tutor):
        with pytest.raises(PermissionError):
            reports.export(who, mine, "csv")
    assert reports.export(admin, everyone, "csv")
    with pytest.raises(PermissionError):
        policy.set_enabled(tutor, "instructor_downloads", True)
    policy.set_enabled(admin, "student_downloads", True)
    assert reports.export(ada, mine, "pdf")
    with pytest.raises(PermissionError, match="own"):
        reports.export(ada, everyone, "csv")


def test_sealed_package_hides_content_and_needs_the_key(tmp_path, monkeypatch):
    root = tmp_path / "app"
    shutil.copytree(content.DATA, root / "data", ignore=shutil.ignore_patterns("*.db*"))
    (root / "app.py").write_text("x")
    monkeypatch.setattr(content, "DATA", root / "data")
    monkeypatch.setattr(package, "ROOT", root)
    content.load.cache_clear()
    before = content.load()
    figure = next((root / "data" / "media").rglob("*.png")).relative_to(root / "data").as_posix()
    original = content.figure(figure)
    from dfir import deck
    boss = user("boss", "admin")
    slide = deck.slide_image(boss, 2)
    package.seal()
    assert not (root / "data" / "deck").exists() and deck.slide_image(boss, 2) == slide
    assert not (root / "data" / "content.json").exists() and not (root / "data" / "media").exists()
    assert content.load() == before and content.figure(figure) == original
    assert content.figure("media/../../app.py") is None
    names = zipfile.ZipFile(io.BytesIO(package.application_zip())).namelist()
    assert not [n for n in names if n.endswith(("content.json", "index.json", ".key", ".db", ".png", ".pptx"))]
    content.load.cache_clear()


def test_machine_bound_key(monkeypatch, tmp_path):
    monkeypatch.setenv("DFIR_KEY_FILE", str(tmp_path / "k"))
    first = crypto.master_key_text()
    crypto.bind_to_machine()
    assert crypto.master_key_text() == first
    monkeypatch.setattr(crypto, "machine_id", lambda: "another-computer")
    with pytest.raises(crypto.KeyProblem):
        crypto.master_key_text()


def test_guard_applies_to_everyone_but_admins():
    for name, role, guarded in (("ada", "student", True), ("tut", "instructor", True), ("boss", "admin", False)):
        at = app(user(name, role)).run()
        styles = " ".join(m.value for m in at.markdown)
        assert ("user-select:none" in styles) is guarded and ("data:image/svg" in styles) is guarded


def test_deck_is_for_administrators_only():
    from dfir import deck
    admin, ada, tutor = user("boss", "admin"), user("ada"), user("tutor", "instructor")
    data = deck.index(admin)
    assert len(data["slides"]) == 52 and [m["first"] for m in data["modules"]] == [1, 35]
    assert deck.slide_image(admin, 1).startswith(b"\x89PNG") and deck.original(admin)[:2] == b"PK"
    assert deck.search(data, "volatility")
    for who in (ada, tutor):
        for call in (lambda: deck.index(who), lambda: deck.slide_image(who, 1), lambda: deck.original(who)):
            with pytest.raises(PermissionError):
                call()


def test_navigation_matches_roles():
    from views import registry
    for role in S.ROLES:
        keys = {p.key for p in registry.for_role(role)}
        assert ("deck" in keys) is (role == "admin") and ("admin" in keys) is (role == "admin")
        assert ("marking" in keys) is (role != "student")


def test_tutorial_opens_once_and_steps_forward():
    uid = user("ada")
    at = app(uid).run()
    assert not at.exception and db.row("SELECT 1 x FROM settings WHERE name=?", (f"tour:{uid}",))
    at = _page("tutorial", "show", uid)
    next(b for b in at.button if b.label == "Next ▶").click().run()
    assert at.session_state["tour_step"] == 1


def test_request_lifecycle_history_and_privacy():
    from dfir import support as R
    admin, ada, bob = user("boss", "admin"), user("ada"), user("bob")
    rid = R.create(ada, R.CATEGORIES[0], "Hashing", "Why SHA-256? <b>SECRET-Q</b>")
    assert R.counts(ada)["pending"] == 1 and R.badge({"id": admin, "role": "admin"}) == 1
    for call in (lambda: R.get(bob, rid), lambda: R.messages(bob, rid), lambda: R.reply(bob, rid, "x"),
                 lambda: R.close(bob, rid)):
        with pytest.raises(PermissionError):
            call()
    R.reply(admin, rid, "Collision resistance.")
    assert R.get(ada, rid)["status"] == "answered" and R.badge({"id": ada, "role": "student"}) == 1
    R.mark_read(ada, rid)
    assert R.badge({"id": ada, "role": "student"}) == 0
    R.reply(ada, rid, "And MD5?")
    assert R.get(admin, rid)["status"] == "pending"
    R.reply(admin, rid, "Broken for collisions.", close=True)
    assert R.get(ada, rid)["status"] == "closed" and len(R.messages(ada, rid)) == 4
    assert "SECRET-Q" not in "\n".join(sqlite3.connect(db.path()).iterdump())
    S.erase(admin, ada)
    assert R.get(admin, rid)["subject"] == "" and all(m["body"] == "" for m in R.messages(admin, rid))


def test_request_search_and_limits():
    import datetime as dt

    from dfir import support as R
    admin, ada, bob = user("boss", "admin"), user("ada"), user("bob")
    a = R.create(ada, R.CATEGORIES[0], "Volatility", "netscan question")
    b = R.create(bob, R.CATEGORIES[1], "Marking", "please re-check")
    ids = lambda **kw: {r["id"] for r in R.search(admin, **kw)}
    today = dt.datetime.now(R.zone()).date()
    assert ids() == {a, b}
    assert ids(username="AD") == {a} and ids(user_code=f"DF-{bob:05d}") == {b}
    assert ids(request_no=R.number(b)) == ids(request_no=str(b)) == {b}
    assert ids(request_no="abc") == set() and ids(username="%") == set()
    assert ids(date_from=today, date_to=today) == {a, b} and ids(date_to=today - dt.timedelta(days=1)) == set()
    assert ids(text="NETSCAN") == {a}
    assert {r["id"] for r in R.search(ada, username="bob")} == set()
    with pytest.raises(R.RequestError):
        R.create(ada, R.CATEGORIES[0], " ", "x")
    with pytest.raises(R.RequestError):
        R.create(admin, R.CATEGORIES[0], "s", "b")
    for _ in range(R.MAX_PENDING - 1):
        R.create(ada, R.CATEGORIES[0], "s", "b")
    with pytest.raises(R.RequestError, match="pending"):
        R.create(ada, R.CATEGORIES[0], "s", "b")


def test_user_submits_and_admin_answers_through_the_ui():
    from dfir import support as R
    admin, ada = user("boss", "admin"), user("ada")
    at = _page("support", "show", ada)
    at.text_input[0].set_value("Lab access")
    at.text_area[0].set_value("How do I open lab S01?")
    next(x for x in at.button if x.label == "Submit request").click().run()
    assert not at.exception and R.counts(ada)["pending"] == 1
    at = _page("support", "show", admin)
    at.text_area[0].set_value("Open Labs, choose S01, press Start.")
    next(x for x in at.button if x.label == "Send").click().run()
    assert not at.exception, at.exception
    assert R.counts(ada)["answered"] == 1
    for uid in (ada, admin):
        assert not _page("progress", "dashboard", uid).exception
