import json
import re
import time

import streamlit as st

from . import assessment
from .content import figure


def markdown(body):
    """Render course markdown (raw HTML stays disabled); figures are loaded from data/media."""
    for i, part in enumerate(re.split(r"(<img[^>]*>)", body)):
        if i % 2:
            src = re.search(r'src="([^"]+)"', part)
            image = figure(src[1]) if src else None
            if image:
                st.image(image, width="stretch")
        elif part.strip():
            st.markdown(part)


@st.fragment(run_every=1)
def timer(user_id, attempt_id):
    try:
        a = assessment.get(attempt_id, user_id)
    except assessment.AssessmentError:  # voided by an instructor
        st.rerun(scope="app")
    if a["status"] != "open":
        st.rerun(scope="app")
    left = a["deadline"] - time.time()
    if left <= 0 and a["item_type"] in assessment.AUTO:
        assessment.submit(user_id, attempt_id)
        st.rerun(scope="app")
    h, rem = divmod(int(abs(left)), 3600)
    m, s = divmod(rem, 60)
    cls = "over" if left <= 0 else "warn" if left < 120 else ""
    label = "OVERTIME " if left <= 0 else ""
    st.markdown(f'<div class="timer {cls}">{label}{h:02d}:{m:02d}:{s:02d}</div>', unsafe_allow_html=True)


def _save(user_id, attempt_id, no, key):
    value = st.session_state.get(key)
    try:
        assessment.save(user_id, attempt_id, no, "" if value is None else value)
    except assessment.AssessmentError as e:
        st.session_state["flash"] = str(e)


def answer_form(user_id, a):
    """Every change is saved at once, so a dropped connection loses nothing."""
    saved = assessment.answers(a["id"])
    for n, q in enumerate(json.loads(a["payload"]), 1):
        key = f"a{a['id']}_{q['no']}"
        args = (user_id, a["id"], q["no"], key)
        old = saved.get(q["no"], "")
        with st.container(border=True):
            label = q.get("text", "")
            kind = q.get("kind")
            if kind == "quiz":
                st.markdown(f"**{n}. {label}**")
                opts = list(q["options"])
                st.radio("Answer", opts, index=opts.index(old) if old in opts else None, key=key, on_change=_save,
                         args=args, format_func=lambda o, q=q: f"{o}. {q['options'][o]}", label_visibility="collapsed")
            elif kind == "choice":
                st.markdown(f"**{n}. {label}**")
                st.radio("Answer", q["options"], index=q["options"].index(old) if old in q["options"] else None,
                         key=key, on_change=_save, args=args, label_visibility="collapsed")
            elif kind:
                st.markdown(f"**{n}. {label}**")
                st.text_input("Answer", old, key=key, on_change=_save, args=args, label_visibility="collapsed")
            else:
                st.markdown(f"**Task {q['no']}.** {label}")
                st.text_area("Your answer", old, key=key, on_change=_save, args=args, height=140, max_chars=8000)


def result(a, reveal):
    """Review of a submitted attempt. `reveal` shows correct answers and explanations."""
    given = {r["question_no"]: r for r in assessment.db.rows("SELECT * FROM responses WHERE attempt_id=?", (a["id"],))}
    if a["status"] == "awaiting":
        st.info("Submitted. Waiting for an instructor to mark it." + (" It was submitted late." if a["late"] else ""))
    else:
        pct = 100 * a["score"] / a["max_score"]
        st.metric("Score", f"{a['score']:g} / {a['max_score']:g}", f"{pct:.0f}%", delta_color="off")
    if a["feedback"]:
        st.success("Instructor feedback")
        st.text(a["feedback"])
    for n, q in enumerate(json.loads(a["payload"]), 1):
        r = given.get(q["no"], {})
        kind = q.get("kind")
        icon = "" if not kind else ("✅ " if r.get("correct") else "❌ ")
        with st.expander(f"{icon}Question {n if kind else q['no']}"):
            st.markdown(q.get("text", ""))
            ans = r.get("answer") or "(no answer)"
            if kind == "quiz" and ans in q["options"]:
                ans = f"{ans}. {q['options'][ans]}"
            st.caption("Your answer")
            st.text(ans)
            if kind and reveal:
                correct = q["answer"]
                if kind == "quiz":
                    correct = f"{correct}. {q['options'][correct]}"
                elif isinstance(correct, list):
                    correct = " or ".join(correct)
                st.caption("Correct answer")
                st.text(str(correct))
                if q.get("explain"):
                    st.info(q["explain"])
