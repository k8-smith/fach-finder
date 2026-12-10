"""Opera-house look: velvet curtain header, gold trim, serif display type."""
import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,600;0,800;1,500&family=Cormorant+Garamond:ital,wght@0,500;0,700;1,500&display=swap');

:root { --velvet:#7a1020; --velvet-lt:#9b1d30; --gold:#c9a227; --gold-lt:#e6c65a; --cream:#fbf6ec; --ink:#2b1d1d; }

.block-container { padding-top: 1.6rem; max-width: 1400px; }
header[data-testid="stHeader"] { background: transparent; }

/* ---- curtain header ---- */
.curtain {
  position: relative; text-align: center; color: var(--cream);
  padding: 34px 20px 40px; margin: 0 0 40px; border-radius: 6px 6px 0 0;
  background:
    repeating-linear-gradient(90deg, rgba(0,0,0,.22) 0 3px, rgba(0,0,0,0) 3px 46px,
                                       rgba(255,255,255,.07) 46px 50px, rgba(0,0,0,0) 50px 96px),
    linear-gradient(180deg, #4d0913 0%, var(--velvet) 38%, var(--velvet-lt) 100%);
  box-shadow: inset 0 -10px 24px rgba(0,0,0,.25), 0 6px 18px rgba(60,10,20,.25);
  border-bottom: 4px solid var(--gold);
}
.curtain::after {            /* scalloped gold-trimmed valance */
  content: ""; position: absolute; left: 0; right: 0; bottom: -26px; height: 24px;
  background: radial-gradient(circle at 24px 0, var(--velvet-lt) 21px, var(--gold) 21px, var(--gold) 24px, transparent 24px) repeat-x;
  background-size: 48px 24px;
}
.curtain .marquee { letter-spacing: .6em; color: var(--gold-lt); font-size: .8rem; margin-bottom: 6px; }
.curtain h1.brand {
  font-family: 'Playfair Display', Georgia, serif; font-weight: 800; font-size: 3.6rem; line-height: 1.05;
  margin: 0; padding: 0; letter-spacing: .04em; color: var(--gold-lt);
  text-shadow: 0 2px 0 rgba(0,0,0,.35), 0 0 22px rgba(230,198,90,.25);
}
.curtain h1.brand em { font-style: italic; font-weight: 600; color: var(--cream); letter-spacing: 0; }
.curtain p.tag {
  font-family: 'Cormorant Garamond', Georgia, serif; font-style: italic; font-weight: 500;
  font-size: 1.35rem; margin: 8px 0 0; color: #f3dfc0;
}
.curtain .rule { width: 160px; height: 2px; margin: 12px auto 0;
  background: linear-gradient(90deg, transparent, var(--gold), transparent); }

/* ---- headings ---- */
h2, h3, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3 {
  font-family: 'Playfair Display', Georgia, serif !important; color: var(--velvet) !important; letter-spacing: .01em;
}
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
  font-size: 1.25rem !important; border-bottom: 1px solid var(--gold); padding-bottom: 4px;
}
[data-testid="stSidebar"] { border-right: 3px double var(--gold); }

/* ---- tabs ---- */
[role="tab"], [role="tab"] * {
  font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 1.4rem !important; font-weight: 700 !important; }
[role="tab"][aria-selected="true"], [role="tab"][aria-selected="true"] * { color: var(--velvet) !important; }
[role="tablist"] [aria-hidden="true"], [data-baseweb="tab-highlight"] { background-color: var(--gold) !important; }
.stAppDeployButton, [data-testid="stAppDeployButton"] { display: none !important; }
[data-baseweb="tab-highlight"] { background-color: var(--gold) !important; height: 3px !important; }

/* ---- buttons, expanders, tables ---- */
.stButton > button {
  border: 1px solid var(--gold); background: #fffaf0; color: var(--velvet);
  font-family: 'Cormorant Garamond', Georgia, serif; font-size: 1.05rem; font-weight: 700;
}
.stButton > button { height: auto; min-height: 3.1rem; }
.stButton > button p { white-space: normal !important; line-height: 1.2; }
[data-testid="stAlert"], [data-testid="stAlert"] > div, [data-testid="stAlertContainer"] { background: #f6ecd2 !important; background-color: #f6ecd2 !important; border: 1px solid var(--gold); color: var(--ink) !important; }
[data-testid="stAlert"] * { color: var(--ink) !important; }
.stButton > button:hover { background: var(--velvet); color: var(--gold-lt); border-color: var(--velvet); }
[data-testid="stExpander"] { border: 1px solid rgba(201,162,39,.55); border-radius: 6px; background: #fffaf0; }
[data-testid="stDataFrame"] { border: 1px solid rgba(201,162,39,.6); border-radius: 6px; }
code { color: var(--velvet); }
.caption-serif, [data-testid="stCaptionContainer"] { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 1.05rem !important; }

textarea:disabled { -webkit-text-fill-color: #2b1d1d !important; color: #2b1d1d !important; opacity: 1 !important;
  font-family: 'Cormorant Garamond', Georgia, serif !important; font-size: 1.2rem !important; line-height: 1.35 !important; }

/* ---- footer ---- */
.curtain-foot { margin-top: 36px; height: 14px;
  background: repeating-linear-gradient(90deg, var(--velvet) 0 18px, var(--gold) 18px 22px);
  border-radius: 2px; opacity: .85; }
</style>
"""

HEADER = """
<div class="curtain">
  <div class="marquee">&#10022; &nbsp;&#10022; &nbsp;&#10022;</div>
  <h1 class="brand">Fach <em>Finder</em></h1>
  <p class="tag">Find your next aria &mdash; and see exactly why it suits your voice.</p>
  <div class="rule"></div>
</div>
"""

FOOTER = '<div class="curtain-foot"></div>'


def apply():
    st.markdown(CSS, unsafe_allow_html=True)


def header():
    st.markdown(HEADER, unsafe_allow_html=True)


def footer():
    st.markdown(FOOTER, unsafe_allow_html=True)
