import streamlit as st

from dfir import db

GLOSSARY = {
    "Acquisition": "Collecting a forensically sound copy of evidence.",
    "Chain of custody": "The unbroken record of who held evidence, when and why.",
    "EDR / XDR": "Endpoint or extended detection and response tooling.",
    "Hash": "A fixed-length fingerprint (for example SHA-256) used to show data is unchanged.",
    "IOC": "Indicator of compromise: a hash, address, domain or file name that points to an intrusion.",
    "Order of volatility": "Collect the most short-lived evidence, such as memory, first.",
    "Slack space": "Unused bytes between the end of a file and the end of its last cluster.",
    "SIEM": "A system that collects and correlates security logs.",
    "Triage": "A quick first assessment to decide what matters most.",
    "Write blocker": "A device or tool that prevents any change to the source media.",
}


def _steps(role):
    from views import registry
    first = [("Welcome", "👋", "This tour shows where everything is. Hover over a ? icon or any button for a tooltip, and "
              "open **How this page works** at the top of each page.", ())]
    pages = [(p.title, p.icon, p.summary, p.steps) for p in registry.for_role(role) if p.key not in ("tutorial", "account")]
    rules = [("Fair assessment", "⏱️", "Timers and marking run on the server. Screens carry your user ID. Do your own "
              "work: copying and printing are blocked for non-administrators.", ())]
    return first + pages + rules


def _move(key, delta):
    st.session_state[key] = st.session_state.get(key, 0) + delta


def tour(role, key):
    steps = _steps(role)
    i = min(max(st.session_state.get(key, 0), 0), len(steps) - 1)
    title, icon, text, points = steps[i]
    st.progress((i + 1) / len(steps), text=f"Step {i + 1} of {len(steps)}")
    st.subheader(f"{icon} {title}")
    st.markdown(text)
    for p in points:
        st.markdown(f"- {p}")
    back, _, forward = st.columns([1, 2, 1])
    back.button("◀ Back", key=f"{key}_back", on_click=_move, args=(key, -1), disabled=i == 0, width="stretch")
    forward.button("Next ▶", key=f"{key}_next", on_click=_move, args=(key, 1), disabled=i == len(steps) - 1,
                   width="stretch", type="primary")


@st.dialog("Welcome to DFIR Academy", width="large")
def welcome(role):
    tour(role, "welcome_step")


def first_visit(user):
    """Open the tour once, on a person's first sign-in."""
    name = f"tour:{user['id']}"
    if not db.row("SELECT 1 x FROM settings WHERE name=?", (name,)):
        db.run("INSERT OR IGNORE INTO settings(name,value) VALUES(?, '1')", (name,))
        welcome(user["role"])


def show(user):
    guided, words = st.tabs(["Guided tour", "Glossary"])
    with guided:
        with st.container(border=True):
            tour(user["role"], "tour_step")
    with words:
        q = st.text_input("Find a term", help="Type part of a term or definition").lower()
        for term, meaning in GLOSSARY.items():
            if q in term.lower() or q in meaning.lower():
                st.markdown(f"**{term}**: {meaning}")
