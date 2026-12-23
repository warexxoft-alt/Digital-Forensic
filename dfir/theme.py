import html

import streamlit as st

CSS = """<style>
:root{--line:#22314f;--card:#111a30;--muted:#9fb0d0;--a:#22d3ee;--b:#8b5cf6}
.stApp{background:radial-gradient(1100px 560px at 88% -12%,#11405a 0%,transparent 62%),
 radial-gradient(900px 520px at -12% 112%,#2b1b5c 0%,transparent 62%),#0a0f1f}
.block-container{max-width:1180px;padding-top:3.2rem}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0e1630,#0a1022);border-right:1px solid var(--line)}
h1,h2,h3{letter-spacing:-.015em}
.hero{position:relative;overflow:hidden;padding:1.35rem 1.6rem 1.35rem 5.4rem;border:1px solid #27466f;
 border-radius:18px;margin-bottom:.6rem;background:linear-gradient(115deg,rgba(34,211,238,.16),rgba(139,92,246,.16))}
.hero:after{content:"";position:absolute;left:0;right:0;bottom:0;height:3px;background:linear-gradient(90deg,var(--a),var(--b))}
.hero .ico{position:absolute;left:1.2rem;top:50%;transform:translateY(-50%);font-size:2.3rem}
.hero h1{margin:0;font-size:1.65rem;padding:0}.hero p{margin:.3rem 0 0;color:var(--muted)}
[data-testid="stMetric"]{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:.85rem 1rem;
 transition:border-color .2s,transform .2s}
[data-testid="stMetric"]:hover{border-color:var(--a);transform:translateY(-2px)}
[data-testid="stForm"]{background:rgba(17,26,48,.7);border:1px solid var(--line);border-radius:16px}
[data-testid="stExpander"] details{border-radius:14px;border-color:var(--line);background:rgba(17,26,48,.55)}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{border-radius:11px;font-weight:600;
 transition:transform .15s,box-shadow .15s}
.stButton>button:hover:enabled{transform:translateY(-1px);box-shadow:0 6px 18px rgba(34,211,238,.18)}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primaryFormSubmit"]{
 background:linear-gradient(90deg,#22d3ee,#60a5fa);border:0;color:#06121f}
.pill{display:inline-block;padding:.16rem .65rem;border-radius:99px;border:1px solid #2b4a75;
 font-size:.78rem;color:#7dd3fc;margin:0 .35rem .35rem 0}
.usercard{display:flex;gap:.7rem;align-items:center;border:1px solid var(--line);border-radius:14px;padding:.65rem .75rem;
 background:var(--card);margin-bottom:.5rem}
.usercard b{display:block}.usercard small{color:var(--muted)}
.avatar{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:800;color:#06121f;
 background:linear-gradient(135deg,var(--a),var(--b))}
.feature{border:1px solid var(--line);border-radius:14px;padding:.8rem 1rem;background:var(--card);margin-bottom:.6rem}
.feature b{display:block}.feature span{color:var(--muted);font-size:.9rem}
.msg{border:1px solid var(--line);border-radius:12px;padding:.55rem .8rem;margin:.4rem 2.5rem .4rem 0;background:var(--card)}
.msg.reply{margin:.4rem 0 .4rem 2.5rem;border-color:#1f6f7d;background:rgba(34,211,238,.09)}
.msg small{color:var(--muted)}.msg div{white-space:pre-wrap;overflow-wrap:anywhere}
.timer{font:700 1.6rem ui-monospace,monospace;text-align:center;border-radius:12px;padding:.45rem;
 border:1px solid #27466f;background:#0f172c}
.timer.warn{color:#fbbf24;border-color:#fbbf24}.timer.over{color:#f87171;border-color:#f87171}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>"""


def apply():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title, subtitle="", icon="🔎"):
    st.markdown(f'<div class="hero"><div class="ico">{html.escape(icon)}</div><h1>{html.escape(title)}</h1>'
                f'<p>{html.escape(subtitle)}</p></div>', unsafe_allow_html=True)


def header(spec):
    hero(spec.title, spec.summary, spec.icon)
    with st.popover("❓ How this page works", help="Short instructions for this page"):
        for n, step in enumerate(spec.steps, 1):
            st.markdown(f"{n}. {step}")


def user_card(user):
    initials = "".join(w[0] for w in user["full_name"].split()[:2]).upper()
    st.markdown(f'<div class="usercard" title="Your user ID appears on reports and screens">'
                f'<div class="avatar">{html.escape(initials)}</div><div><b>{html.escape(user["full_name"])}</b>'
                f'<small>{html.escape(user["user_code"])} · {html.escape(user["role"].title())}</small></div></div>',
                unsafe_allow_html=True)


def feature(icon, title, text):
    st.markdown(f'<div class="feature"><b>{icon} {html.escape(title)}</b><span>{html.escape(text)}</span></div>',
                unsafe_allow_html=True)


def pills(*items):
    st.markdown("".join(f'<span class="pill">{html.escape(str(i))}</span>' for i in items), unsafe_allow_html=True)


def table(user, data):
    """Interactive grid (with its download button) for administrators only; plain table for everyone else."""
    if user["role"] == "admin":
        st.dataframe(data, hide_index=True, width="stretch")
    else:
        shown = data.astype(object)
        for c in data.select_dtypes("number").columns:
            shown[c] = data[c].map(lambda v: "" if v != v else f"{v:g}")
        st.table(shown.fillna(""), hide_index=True)
