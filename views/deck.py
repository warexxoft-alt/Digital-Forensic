import streamlit as st

from dfir import deck, security, theme


def _go(number):
    st.session_state["slide"] = number


def show(user):
    data = deck.index(user["id"])
    if not data:
        st.info("No deck imported. Run: python ingest_deck.py YOUR_DECK.pptx")
        return
    total = len(data["slides"])
    st.session_state.setdefault("slide", 1)
    st.session_state["slide"] = min(max(st.session_state["slide"], 1), total)

    top, find = st.columns([2, 1])
    module = top.segmented_control("Module", [m["name"] for m in data["modules"]],
                                   help="Jump to the first slide of a module")
    if module and module != st.session_state.get("module_seen"):
        _go(next(m["first"] for m in data["modules"] if m["name"] == module))
    st.session_state["module_seen"] = module
    query = find.text_input("Search slides", placeholder="e.g. volatility", help="Searches titles, text and notes")
    if query:
        hits = deck.search(data, query)
        st.caption(f"{len(hits)} matching slide(s)")
        for col, n in zip(st.columns(6) * 9, hits):
            col.button(f"Slide {n}", key=f"hit{n}", on_click=_go, args=(n,), help=data["slides"][n - 1]["title"])

    viewer, grid = st.tabs(["Presenter", "All slides"])
    with viewer:
        now = st.session_state["slide"]
        slide = data["slides"][now - 1]
        prev, bar, nxt = st.columns([1, 6, 1])
        prev.button("◀ Previous", on_click=_go, args=(now - 1,), disabled=now == 1, width="stretch",
                    help="Previous slide")
        nxt.button("Next ▶", on_click=_go, args=(now + 1,), disabled=now == total, width="stretch", help="Next slide")
        bar.progress(now / total, text=f"Slide {now} of {total}: {slide['title']}")
        st.image(deck.slide_image(user["id"], now), width="stretch")
        st.slider("Go to slide", 1, total, key="slide", help="Drag to move quickly through the deck")
        if slide["review"]:
            st.warning(f"**Check before teaching.** {slide['review']}")
        with st.expander("Slide text and speaker notes"):
            st.text("\n\n".join(slide["text"]))
            if slide["notes"]:
                st.info(slide["notes"])
    with grid:
        if st.toggle("Show thumbnails", help="Loads all slide images"):
            cols = st.columns(4)
            for s in data["slides"]:
                with cols[(s["no"] - 1) % 4]:
                    st.image(deck.slide_image(user["id"], s["no"]), width="stretch")
                    st.button(f"Open {s['no']}", key=f"open{s['no']}", on_click=_go, args=(s["no"],),
                              width="stretch", help=s["title"])
    st.divider()
    st.download_button("⬇ Download original PowerPoint", lambda: deck.original(user["id"]), f"{data['name']}.pptx",
                       on_click=security.audit, args=(user["id"], "deck_download"),
                       help="Administrators only. The download is recorded in the audit log.")
    theme.pills("Administrator only", f"{total} slides")
