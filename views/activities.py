import streamlit as st

from dfir import assessment, checks, content, db, drills, theme, ui


def _history(uid, item_type, item_id):
    return db.rows("SELECT * FROM attempts WHERE user_id=? AND item_type=? AND item_id=? AND status<>'open' "
                   "ORDER BY started_at DESC", (uid, item_type, item_id))


def activity(uid, item_type, item_id, minutes, brief=None):
    """Start, run and review one timed activity."""
    k = f"{item_type}_{item_id}"
    a = assessment.open_attempt(uid, item_type, item_id)
    if a:
        head, clock = st.columns([3, 1])
        head.subheader(a["title"])
        with clock:
            ui.timer(uid, a["id"])
        if brief:
            with st.expander("Scenario, exhibits and tasks", expanded=item_type != "check"):
                ui.markdown(brief)
        ui.answer_form(uid, a)
        if item_type in ("exercise", "lab"):
            up = st.file_uploader("Optional supporting file (PDF, DOCX, PNG, TXT; 5 MB)",
                                  type=["pdf", "docx", "png", "txt"], key=f"up{a['id']}")
            if up:
                try:
                    st.caption(f"Attached. SHA-256: {assessment.attach(uid, a['id'], up.name, up.getvalue())}")
                except assessment.AssessmentError as e:
                    st.error(str(e))
        sure = st.checkbox("I have finished and want to submit", key=f"sure{a['id']}",
                           help="A safety catch against accidental submission")
        if st.button("Submit for marking", type="primary", disabled=not sure, key=f"sub{a['id']}",
                     help="Final: answers cannot be changed afterwards"):
            assessment.submit(uid, a["id"])
            st.rerun()
        return

    limit = assessment.LIMITS[item_type]
    n = assessment.used(uid, item_type, item_id)
    left = None if limit is None else max(limit - n, 0)
    theme.pills(f"⏱ {minutes} min", "Unlimited attempts" if limit is None else f"{left} of {limit} attempts left")
    if left != 0:
        note = ("Answers lock and are submitted automatically when time runs out." if item_type in assessment.AUTO
                else "Late submissions are accepted and flagged.")
        st.caption(f"The clock starts when you press Start and cannot be paused. {note}")
        if st.button("Start", type="primary", key=f"start_{k}", help=f"Starts a {minutes}-minute timer"):
            assessment.start(uid, item_type, item_id)
            st.rerun()
    history = _history(uid, item_type, item_id)
    if history:
        st.divider()
        st.subheader("Latest result")
        ui.result(history[0], reveal=limit is None or left == 0)
        if left:
            st.caption("Correct answers are shown after your final attempt.")


def quizzes(user):
    bank = {q["id"]: q for q in content.load()["quizzes"]}
    qid = st.selectbox("Quiz", list(bank), format_func=lambda i: bank[i]["title"], help="One quiz per lecture chapter")
    activity(user["id"], "quiz", qid, round(1.5 * len(bank[qid]["questions"])))


def exercises(user):
    items = content.load()["exercises"]
    group = st.selectbox("Chapter", list(dict.fromkeys(e["chapter"] for e in items)), help="Workbook chapter")
    pool = {e["id"]: e for e in items if e["chapter"] == group}
    eid = st.selectbox("Exercise", list(pool), format_func=lambda i: f"{i}  {pool[i]['title']}"
                       + ("  ⚡" if i in checks.CHECKS else ""), help="⚡ has an extra auto-marked check")
    e = pool[eid]
    theme.pills(f"{e['points']} points", e["chapter"])
    if eid in checks.CHECKS:
        written, quick = st.tabs(["Written answer (instructor-marked)", "⚡ Quick check (auto-marked)"])
    else:
        written, quick = st.container(), None
    checking = assessment.open_attempt(user["id"], "check", eid)
    with written:
        activity(user["id"], "exercise", eid, e["minutes"], brief=e["body"])
    if quick:
        with quick:
            if not checking and not assessment.written_done(user["id"], eid):
                st.info("Unlocks after you submit the written answer for this exercise.")
            else:
                activity(user["id"], "check", eid, e["minutes"], brief=e["body"])


def labs(user):
    pool = {x["id"]: x for x in content.load()["labs"]}
    lid = st.selectbox("Lab", list(pool), format_func=lambda i: f"{i}  {pool[i]['title']}", help="Type to search")
    x = pool[lid]
    theme.pills(x["difficulty"], f"{x['points']} points")
    activity(user["id"], "lab", lid, x["minutes"], brief=x["body"])


def skill_drills(user):
    topic = st.selectbox("Topic", ["Mixed", *drills.DRILLS], help="Mixed draws from all topics")
    activity(user["id"], "drill", topic, 10)
