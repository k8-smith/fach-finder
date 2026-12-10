"""Fach Finder: a repertoire finder whose every suggestion comes with the graph path that explains it."""
import os

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from fachfinder import nl, theme
from fachfinder.engine import (
    GRAPH_QUERIES, RECOMMEND_CYPHER, TASTE_CYPHER, Engine, breadcrumb,
)
from fachfinder.reasons import build_reason, fun_note

st.set_page_config(page_title="Fach Finder", page_icon="🎼", layout="wide")
theme.apply()

COLORS = {   # opera-house palette: burgundy, gold, midnight, brass-green
    "Aria": "#9b1d30", "Role": "#c9a227", "Opera": "#2c2a4a", "Composer": "#2f6f68",
    "Language": "#7d5a7a", "Style": "#7a8f5a", "Period": "#8a7f72",
    "Fach": "#c0587e", "VoiceType": "#5b3a6b", "Mood": "#d9822b", "MoodCategory": "#7a4a1d",
}
EXAMPLE_QUESTIONS = [
    "Which Puccini arias suit a spinto soprano?",
    "Upbeat bravura arias for a lyric coloratura",
    "French Romantic-era arias for baritones",
    "Which composers wrote for countertenors?",
    "How many arias does each fach have?",
]
BIG = 60          # above this many arias, hide most labels so the graph stays readable


@st.cache_data(show_spinner=False, max_entries=64)
def cached_graph(_eng, ids, fachs):
    return _eng.graph_for(ids, fachs)


def draw(nodes, edges, picked_keys=(), height=640):
    n_arias = sum(1 for n in nodes if n["group"] == "Aria")
    big = n_arias > BIG
    net = Network(height=f"{height}px", width="100%", directed=True, cdn_resources="in_line",
                  bgcolor="#fffaf0", font_color="#2b1d1d")
    size = {"Aria": 9 if big else 22, "Role": 7 if big else 16, "Opera": 15, "Composer": 17, "Language": 15,
            "Style": 12, "Period": 15, "Fach": 16, "VoiceType": 18, "Mood": 13, "MoodCategory": 19}
    for n in nodes:
        g = n["group"]
        picked = g == "Aria" and n["key"] in picked_keys
        hide_label = big and not picked and (g in ("Aria", "Role") or (g == "Opera" and n_arias > 150))
        # pyvis shows the node id when label is empty, so use a blank-but-truthy label instead
        kw = dict(label=" " if hide_label else n["label"], title=n["title"], shape="dot",
                  size=30 if picked else size.get(g, 14))
        if picked:
            kw.update(color={"background": COLORS["Aria"], "border": "#e6c65a"}, borderWidth=5,
                      font={"size": 18, "color": "#7a1020", "strokeWidth": 4, "strokeColor": "#fffaf0"})
        else:
            kw.update(color=COLORS.get(g, "#888"))
        net.add_node(n["id"], **kw)
    for e in edges:
        net.add_edge(e["from"], e["to"], label=" " if big else e["label"], color="#e2d9c3" if big else "#999999", width=0.6 if big else 1,
                     font={"size": 9, "align": "middle"}, arrows={"to": {"scaleFactor": 0.4}})
    net.set_options('{"physics":{"solver":"barnesHut","barnesHut":{"gravitationalConstant":-9000,'
                    '"springLength":120,"springConstant":0.03,"damping":0.4,"avoidOverlap":0.15},'
                    '"stabilization":{"iterations":250,"updateInterval":50}},'
                    '"interaction":{"hover":true,"tooltipDelay":80,"hideEdgesOnDrag":true},'
                    '"edges":{"smooth":false}}')
    html = net.generate_html(notebook=False)
    if hasattr(st, "iframe"):          # newer Streamlit
        st.iframe(html, height=height + 20)
    else:
        components.html(html, height=height + 20)


def nl_has_env():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def ask_tab(eng, api_key):
    st.subheader("Ask the graph in plain English")
    st.caption("Claude writes read-only Cypher from your question, it runs on the Relate file, and the "
               "query is shown so you can check it.")
    cols = st.columns(len(EXAMPLE_QUESTIONS))
    for c, q in zip(cols, EXAMPLE_QUESTIONS):
        if c.button(q, width="stretch"):
            st.session_state["ask_q"] = q
    question = st.text_input("Your question", key="ask_q",
                             placeholder="e.g. Which French arias would suit a lyric mezzo?")
    if not question:
        return
    if not (api_key or nl_has_env()):
        st.info("Add an Anthropic API key in the sidebar (or set ANTHROPIC_API_KEY) to use this tab.")
        return
    with st.spinner("Writing Cypher and querying Relate..."):
        result = nl.ask(question, eng, api_key=api_key)
    if result["error"]:
        st.error("Couldn't answer that: " + result["error"])
    if result["answer"]:
        st.markdown(result["answer"])
    if result["rows"]:
        st.dataframe(pd.DataFrame(result["rows"]), hide_index=True, width="stretch")
    if result["cypher"]:
        with st.expander("Generated Cypher", expanded=True):
            if result["note"]:
                st.caption(result["note"])
            st.code(result["cypher"], language="cypher")


def finder_tab(eng, tree, f):
    rows, params = eng.recommend(
        voice=f["voice"], fach=f["fach"], stretch=f["stretch"], languages=f["languages"],
        periods=f["periods"], moods=f["moods"], categories=f["categories"], known_ids=f["known_ids"],
        liked_composers=f["liked_composers"], liked_styles=f["liked_styles"])
    total = eng.stats()["Aria"]

    if not rows:
        st.warning("No arias match these filters. Try removing one.")
        return

    # --- graph of everything that currently matches --------------------------
    if f["fach"]:
        graph_fachs = tuple([f["fach"]] + params["adjacent"])
    elif f["voice"]:
        graph_fachs = tuple(n for n, _ in tree[f["voice"]])
    else:
        graph_fachs = ()
    ids = tuple(r["id"] for r in rows)

    st.subheader("The repertoire graph" if len(rows) == total else "Your repertoire graph")
    st.caption(f"{len(rows)} of {total} arias match" + (" (nothing filtered yet)." if len(rows) == total else ".")
               + " Everything in the table below is drawn here. Hover a dot for its name; scroll to zoom; "
               "drag to move. Tick rows in the table to light them up.")

    table_df = pd.DataFrame(rows).rename(columns={
        "aria": "Aria", "role": "Role", "opera": "Opera", "composer": "Composer", "language": "Language",
        "period": "Period", "year": "Year", "mood": "Mood", "score": "Score"})
    table = table_df[["Aria", "Role", "Opera", "Composer", "Language", "Period", "Year", "Mood", "Score"]]
    table = table.assign(Period=table["Period"].str.replace(" Era", "", regex=False))

    graph_slot = st.container()          # drawn after the table so ticked rows can be highlighted

    st.subheader(f"{len(rows)} arias")
    if params["composers"] or params["styles"]:
        st.caption("Ranked with your taste: composers " + (", ".join(params["composers"]) or "none")
                   + "; styles " + (", ".join(params["styles"]) or "none"))
    else:
        st.caption("Ranked by fach fit, then by year. Add arias you sing or composers you like to personalise it. "
                   "Tick one or more rows for details.")
    cols = {
        "Aria": st.column_config.TextColumn("Aria", width=190),
        "Role": st.column_config.TextColumn("Role", width=100),
        "Opera": st.column_config.TextColumn("Opera", width=165),
        "Composer": st.column_config.TextColumn("Composer", width=155),
        "Language": st.column_config.TextColumn("Language", width=78),
        "Period": st.column_config.TextColumn("Period", width=140),
        "Year": st.column_config.NumberColumn("Year", format="%d", width=58),
        "Mood": st.column_config.TextColumn("Mood", width=150),
        "Score": st.column_config.NumberColumn(
            "Score", width=58, help="Fach fit + taste matches. See the ranking Cypher below."),
    }
    event = st.dataframe(table, hide_index=True, width="stretch", column_config=cols,
                         on_select="rerun", selection_mode="multi-row",
                         height=int(min(400, 42 + 35 * len(table))))
    picked = [rows[i] for i in event.selection.rows] or [rows[0]]

    with graph_slot:
        nodes, edges = cached_graph(eng, ids, graph_fachs)
        draw(nodes, edges, picked_keys={p["id"] for p in picked})
        legend = " ".join(f'<span style="color:{c}">●</span> {k}' for k, c in COLORS.items())
        st.markdown(f"<small>{legend}</small>", unsafe_allow_html=True)

    # --- Check out: ------------------------------------------------------------
    ctx = {"voice": f["voice"], "fach": f["fach"], "languages": f["languages"], "periods": f["periods"],
           "moods": f["moods"], "categories": f["categories"], "liked_composers": f["liked_composers"],
           "liked_styles": f["liked_styles"]}
    for c in picked:
        st.markdown("---")
        st.subheader(f"Check out: {c['aria']}")
        st.markdown(f"**{c['role']}** · *{c['opera']}* ({c['year']}) · {c['composer']}")
        facts = eng.facts(c["id"], c["composer"], f["known_ids"], f["liked_styles"])
        reason = build_reason(c, facts, ctx)
        st.text_area("Why we suggested it", value=reason, height=100, disabled=True,
                     key=f"why_{c['id']}_{abs(hash(reason))}")
        note = fun_note(c)
        if note:
            st.markdown(f"🎭 **Backstage:** *{note}*")
        with st.expander("How the graph connects it"):
            for label, cypher, paths in eng.explain(c["id"], f["fach"] or "", f["known_ids"]):
                if not paths:
                    continue
                st.markdown(f"**{label}**")
                for p in paths:
                    st.markdown(f"- `{breadcrumb(p)}`")

    with st.expander("The Cypher behind this page"):
        st.caption("Ranking and filtering")
        st.code(RECOMMEND_CYPHER, language="cypher")
        if f["known_ids"]:
            st.caption("Your taste profile")
            st.code(TASTE_CYPHER, language="cypher")
        st.caption("The graph above is built from these queries")
        for name, q in GRAPH_QUERIES.items():
            st.markdown(f"*{name}*")
            st.code(q, language="cypher")
        st.json({k: v for k, v in params.items() if k != "known"})


def main(eng):
    tree = eng.fach_tree()
    aria_options = eng.arias_for_picker()
    mood_tree = eng.moods_by_category()

    theme.header()

    with st.sidebar:
        st.header("Your voice")
        voice = st.selectbox("Voice type", ["Any"] + list(tree))
        fach_pool = [n for v, items in tree.items() if voice in ("Any", v) for n, _ in items]
        fach = st.selectbox("Fach", ["Any"] + fach_pool)
        if fach != "Any":
            st.caption(next(d for v, items in tree.items() for n, d in items if n == fach))
        stretch = st.checkbox("Include adjacent fachs (stretch repertoire)", value=False, disabled=(fach == "Any"),
                              help="Adds neighbouring fachs within your voice type, e.g. a Soubrette reaching "
                                   "for some Lyric Soprano roles. Countertenors can also borrow lighter "
                                   "soprano repertoire. Pick a fach first.")

        st.header("Narrow it down")
        languages = st.multiselect("Language", eng.names("Language"))
        periods = st.multiselect("Opera period", eng.periods())
        categories = st.multiselect("Mood type", list(mood_tree), help="Upbeat & Fast, or Slow & Dramatic.")
        moods = st.multiselect(
            "Dramatic mood", [m for items in mood_tree.values() for m, _ in items],
            help=" | ".join(f"{m}: {d}" for items in mood_tree.values() for m, d in items))

        st.header("Your taste (optional)")
        known_ids = st.multiselect("Arias I already sing", list(aria_options),
                                   format_func=lambda i: aria_options[i])
        liked_composers = st.multiselect("Composers I like", eng.names("Composer"))
        liked_styles = st.multiselect("Styles I like", eng.names("Style"))

        st.header("Plain-English tab")
        api_key = st.text_input("Anthropic API key", type="password",
                                help="Used only for the Ask tab; kept in this session, never stored.")

    filters = {
        "voice": "" if voice == "Any" else voice, "fach": "" if fach == "Any" else fach,
        "stretch": stretch and fach != "Any", "languages": languages, "periods": periods,
        "moods": moods, "categories": categories, "known_ids": known_ids,
        "liked_composers": liked_composers, "liked_styles": liked_styles,
    }

    tab_find, tab_ask = st.tabs(["Find repertoire", "Ask in plain English"])
    with tab_find:
        finder_tab(eng, tree, filters)
    with tab_ask:
        ask_tab(eng, api_key or None)

    theme.footer()
    stats = eng.stats()
    st.caption("Relate file: `" + eng.db_path.name + "` · " +
               " · ".join(f"{v} {k.lower()}" for k, v in stats.items()))


eng = Engine()
try:
    main(eng)
finally:
    eng.close()
