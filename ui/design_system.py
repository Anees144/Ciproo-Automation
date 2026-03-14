from __future__ import annotations

import streamlit as st


def apply_global_theme() -> None:
    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #060b16;
  --panel: #0e1629;
  --panel-soft: #111d34;
  --line: #223556;
  --text: #ecf3ff;
  --text-soft: #aab9d6;
  --accent: #2f7df7;
  --accent-2: #13b0b8;
  --accent-3: #f59e0b;
  --accent-4: #22c55e;
  --danger: #ef4b63;
  --ok: #10b981;
  --warn: #f59e0b;
}

html, body, [class*="css"] {
  font-family: 'Manrope', sans-serif;
}

.stApp {
  background:
    radial-gradient(1100px 420px at -8% -12%, rgba(47,125,247,.22), transparent 60%),
    radial-gradient(900px 300px at 114% -8%, rgba(19,176,184,.18), transparent 58%),
    linear-gradient(180deg, #060b16 0%, #090f1c 100%);
  color: var(--text);
}

.block-container {
  padding-top: 1.1rem;
  padding-bottom: 1rem;
}

.ciproo-shell {
  background: linear-gradient(180deg, rgba(15, 24, 44, .85) 0%, rgba(10, 16, 30, .9) 100%);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 1rem 1.1rem;
  margin-bottom: 1rem;
  box-shadow: 0 14px 32px rgba(0, 0, 0, .33);
}

.ciproo-hero {
  background: linear-gradient(130deg, rgba(47,125,247,.95) 0%, rgba(19,176,184,.92) 100%);
  border: 1px solid rgba(180, 219, 255, .35);
  border-radius: 16px;
  padding: 1rem 1.2rem;
  margin-bottom: 1rem;
  box-shadow: 0 16px 32px rgba(6, 11, 22, .36);
}

.ciproo-hero h2 {
  margin: 0;
  color: #ffffff;
  font-weight: 800;
  letter-spacing: .2px;
}

.ciproo-hero p {
  margin: .3rem 0 0 0;
  color: #e9f4ff;
  font-weight: 600;
}

.ciproo-label {
  color: var(--text-soft);
  font-size: .92rem;
}

.stButton > button,
.stDownloadButton > button {
  border-radius: 12px !important;
  border: 1px solid #2d4f77 !important;
  background: linear-gradient(165deg, #1b3154 0%, #13233f 100%) !important;
  color: #f4f8ff !important;
  font-weight: 700 !important;
  min-height: 2.8rem !important;
  letter-spacing: .15px;
  box-shadow: 0 8px 18px rgba(7, 17, 33, .36);
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
  transform: translateY(-1px);
  border-color: #66a7ff !important;
  box-shadow: 0 12px 22px rgba(7, 17, 33, .45);
}

.stButton > button[kind="primary"],
button[data-testid="baseButton-primary"] {
  border: 1px solid #62b6ff !important;
  background: linear-gradient(165deg, #2a85ff 0%, #1f69d7 100%) !important;
}

div[data-testid="stTabs"] > div[role="tablist"],
.stTabs [data-baseweb="tab-list"] {
  display: flex !important;
  gap: .7rem !important;
  border: 1px solid #274671;
  border-radius: 14px;
  padding: .52rem !important;
  background: linear-gradient(180deg, rgba(11, 22, 42, .92) 0%, rgba(9, 17, 33, .9) 100%);
  box-shadow: inset 0 0 0 1px rgba(43, 76, 124, .4);
  flex-wrap: wrap !important;
}

div[data-testid="stTabs"] button[role="tab"],
.stTabs [data-baseweb="tab"] {
  flex: 0 0 auto !important;
  min-height: 2.55rem !important;
  border-radius: 12px !important;
  color: #d8e7ff !important;
  font-weight: 800 !important;
  letter-spacing: .22px !important;
  border: 1px solid rgba(67, 103, 151, .78) !important;
  background: linear-gradient(180deg, #112547 0%, #0d1d38 100%) !important;
  padding: .38rem 1rem !important;
  margin: 0 !important;
  text-transform: none !important;
  white-space: nowrap !important;
  opacity: 1 !important;
  transition: transform .16s ease, box-shadow .16s ease, border-color .16s ease, background .16s ease;
}

div[data-testid="stTabs"] button[role="tab"] p,
.stTabs [data-baseweb="tab"] [data-testid="stMarkdownContainer"] p {
  margin: 0 !important;
  white-space: nowrap !important;
  font-weight: 800 !important;
  color: inherit !important;
}

div[data-testid="stTabs"] button[role="tab"]:hover,
.stTabs [data-baseweb="tab"]:hover {
  transform: translateY(-1px);
  border-color: #67a6f2 !important;
  box-shadow: 0 8px 16px rgba(8, 18, 35, .4);
}

div[data-testid="stTabs"] button[role="tab"]:nth-child(1),
.stTabs [data-baseweb="tab"]:nth-child(1)  { --tab-accent: #3b82f6; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(2),
.stTabs [data-baseweb="tab"]:nth-child(2)  { --tab-accent: #06b6d4; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(3),
.stTabs [data-baseweb="tab"]:nth-child(3)  { --tab-accent: #10b981; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(4),
.stTabs [data-baseweb="tab"]:nth-child(4)  { --tab-accent: #f59e0b; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(5),
.stTabs [data-baseweb="tab"]:nth-child(5)  { --tab-accent: #ef4444; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(6),
.stTabs [data-baseweb="tab"]:nth-child(6)  { --tab-accent: #a78bfa; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(7),
.stTabs [data-baseweb="tab"]:nth-child(7)  { --tab-accent: #22c55e; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(8),
.stTabs [data-baseweb="tab"]:nth-child(8)  { --tab-accent: #f97316; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(9),
.stTabs [data-baseweb="tab"]:nth-child(9)  { --tab-accent: #38bdf8; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(10),
.stTabs [data-baseweb="tab"]:nth-child(10) { --tab-accent: #14b8a6; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(11),
.stTabs [data-baseweb="tab"]:nth-child(11) { --tab-accent: #84cc16; }
div[data-testid="stTabs"] button[role="tab"]:nth-child(12),
.stTabs [data-baseweb="tab"]:nth-child(12) { --tab-accent: #fb7185; }

div[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
.stTabs [aria-selected="true"] {
  color: #f8fcff !important;
  border-color: var(--tab-accent, var(--accent)) !important;
  background: linear-gradient(180deg, rgba(29, 52, 85, .98) 0%, rgba(20, 37, 65, .96) 100%) !important;
  box-shadow:
    0 10px 20px rgba(7, 16, 30, .44),
    inset 0 -3px 0 var(--tab-accent, var(--accent));
}

@media (max-width: 900px) {
  div[data-testid="stTabs"] > div[role="tablist"],
  .stTabs [data-baseweb="tab-list"] {
    flex-wrap: nowrap !important;
    overflow-x: auto !important;
    overflow-y: hidden !important;
    scrollbar-width: thin;
  }
  div[data-testid="stTabs"] button[role="tab"],
  .stTabs [data-baseweb="tab"] {
    min-width: max-content !important;
  }
}

[data-testid="stMetricValue"] {
  color: #f2f7ff !important;
}

[data-testid="stMetricLabel"] {
  color: #c2d2ec !important;
}

div[data-testid="stDataFrame"], .stAlert {
  border-radius: 12px;
}

footer, #MainMenu {
  visibility: hidden;
}

</style>
        """,
        unsafe_allow_html=True,
    )


def hero(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
<div class="ciproo-hero">
  <h2>{title}</h2>
  <p>{subtitle}</p>
</div>
        """,
        unsafe_allow_html=True,
    )


def shell_open() -> None:
    st.markdown('<div class="ciproo-shell">', unsafe_allow_html=True)


def shell_close() -> None:
    st.markdown("</div>", unsafe_allow_html=True)
