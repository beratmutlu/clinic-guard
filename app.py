"""Streamlit web UI. Run: .venv\\Scripts\\streamlit run app.py"""
import html
import inspect
import os
import threading
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from clinicguard import advisor, agent, config, runlog, surgeons
from clinicguard.report_i18n import translate_report
from clinicguard.auth import required_password, signed_in, try_sign_in
from clinicguard.places import country_for
from clinicguard.advisor import CHECK_LABELS, answer, compare, explain_score, report_markdown
from clinicguard import samples as samples_mod
from clinicguard.samples import as_result, load_samples
from clinicguard.i18n import LANGS, translate
from clinicguard.scoring import MIN_REVIEWS
from clinicguard.store import REQUIRED_CHECKS, Store

try:  # Efe's HTML export (E2); the UI works without it
    from clinicguard import export
except ImportError:
    export = None

LIGHTS = {"green": ("Low risk", "Low risk on the checks we could run.", "#1a7f4b"),
          "yellow": ("Ask before booking", "Some key evidence is missing; ask the clinic before booking.", "#8a5a00"),
          "red": ("Serious concerns", "Serious concerns found; review the sources carefully.", "#b42318")}
STATUS = {"verified": ("✓", "Verified", "ok"), "not_found": ("?", "No evidence found", "na"),
          "concern": ("!", "Concern", "bad")}
FLAGS = {"Turkey": "🇹🇷", "Hungary": "🇭🇺", "Poland": "🇵🇱", "Czechia": "🇨🇿", "Croatia": "🇭🇷", "Lithuania": "🇱🇹",
         "Latvia": "🇱🇻", "Albania": "🇦🇱", "Serbia": "🇷🇸", "Georgia": "🇬🇪", "Greece": "🇬🇷", "Spain": "🇪🇸",
         "Portugal": "🇵🇹", "Germany": "🇩🇪", "United Kingdom": "🇬🇧", "Mexico": "🇲🇽", "Colombia": "🇨🇴",
         "Costa Rica": "🇨🇷", "Dominican Republic": "🇩🇴", "Brazil": "🇧🇷", "Argentina": "🇦🇷", "Thailand": "🇹🇭",
         "South Korea": "🇰🇷", "Malaysia": "🇲🇾", "Singapore": "🇸🇬", "India": "🇮🇳", "Iran": "🇮🇷",
         "United Arab Emirates": "🇦🇪", "Jordan": "🇯🇴", "Egypt": "🇪🇬", "Tunisia": "🇹🇳", "Morocco": "🇲🇦",
         "Other": "🌍"}
COUNTRIES = list(FLAGS)
REGISTRY_NOTES = {  # countries with a government registry connected (clinicguard/registries.py)
    "Turkey": "Government registry connected: the Ministry of Health health-tourism licence is checked first.",
    "Poland": "Government registry connected: Poland's Ministry of Health register of healthcare providers "
              "(RPWDL) is checked first.",
}
REGISTRY_COUNTRIES = set(REGISTRY_NOTES)
PROCEDURES = ["Hair transplant", "Rhinoplasty", "Breast augmentation", "Breast lift", "Breast reduction",
              "Liposuction", "Tummy tuck", "BBL", "Mommy makeover", "Facelift", "Eyelid surgery",
              "Dental veneers", "Dental implants", "Gastric sleeve", "Other"]
CHECKLIST = ["Get the operating surgeon's full name in writing and check it here, not only the clinic.",
             "Ask for a written, itemised quote: surgery, anaesthesia, stay, aftercare and revisions.",
             "Ask who handles complications after you fly home, and what it costs.",
             "Plan enough recovery days before flying; ask the clinic for their minimum.",
             "Check that your travel or medical insurance covers complications abroad.",
             "Keep copies of every message, consent form and invoice."]
EXAMPLES = [("Acibadem Maslak Hospital", "Istanbul", "Turkey", "Rhinoplasty"),
            ("Memorial Şişli Hospital", "Istanbul", "Turkey", "Hair transplant"),
            ("Medipol Mega Hospital", "Istanbul", "Turkey", "Breast augmentation")]
# Surgeon titles: the value the agent receives -> the English label (translated per UI language, so a Turkish
# user sees "Doç. Dr." and a Chinese user "副教授" for the same title). Op./Uzm. Dr. are Turkish specialist
# titles; UK and Irish consultant surgeons use Mr./Ms. instead of Dr.
TITLES = {"Dr.": "Dr.", "Prof. Dr.": "Prof. Dr.", "Assoc. Prof. Dr.": "Assoc. Prof. Dr.",
          "Asst. Prof. Dr.": "Asst. Prof. Dr.", "Op. Dr.": "Op. Dr. (surgeon, Turkey)",
          "Uzm. Dr.": "Uzm. Dr. (specialist, Turkey)", "Dr. med.": "Dr. med. (Germany, Switzerland)",
          "Mr.": "Mr. (surgeon, UK and Ireland)", "Ms.": "Ms. (surgeon, UK and Ireland)"}
# Local spellings people type or paste in links, mapped to the value above
TITLE_ALIASES = {**{v: v for v in TITLES}, "Doç. Dr.": "Assoc. Prof. Dr.", "Doc. Dr.": "Assoc. Prof. Dr.",
                 "Dr. Öğr. Üyesi": "Asst. Prof. Dr.", "Yrd. Doç. Dr.": "Asst. Prof. Dr.",
                 "Assoc. Prof.": "Assoc. Prof. Dr.", "Asst. Prof.": "Asst. Prof. Dr.", "Prof.": "Prof. Dr."}
STEPS = [("cache", "Saved evidence"), ("registry", "Government registry"), ("search", "Searching sources"),
         ("read", "Reading primary sources"), ("verify", "Checking every citation"), ("score", "Scoring")]
GOV_HINTS = (".gov.", "saglik.gov.tr", ".gov")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root { --navy: #0b2540; --blue: #1d5a87; --ink: #1c2733; --muted: #52606f; --line: #e3e8ee;
  --soft: #f5f7fa; --green: #1a7f4b; --amber: #8a5a00; --red: #b42318; }
html, body, [class*="css"], .stMarkdown, .stTextInput, .stSelectbox, button { font-family: 'Inter', sans-serif; }
.stApp { background: #fbfcfd; }
.block-container { max-width: 1080px; padding-top: 0 !important; padding-bottom: 3rem; }
#MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
section[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"] {
  display: none !important; }
.cg-nav { display: flex; align-items: center; justify-content: space-between; padding: 1rem 0 .8rem 0; }
.cg-logo { font-weight: 800; font-size: 1.15rem; color: var(--navy); letter-spacing: -.01em; }
.cg-logo span { color: var(--blue); }
.cg-nav nav a { color: var(--muted); text-decoration: none; font-size: .9rem; margin-left: 1.4rem; }
.cg-nav nav a:hover { color: var(--navy); }
.cg-hero { padding: 2.6rem 2.4rem 4.6rem 2.4rem; border-radius: 22px; color: #fff;
  background: radial-gradient(1200px 400px at 85% -10%, rgba(255,255,255,.14), transparent 60%),
              linear-gradient(135deg, #0b2540 0%, #164b74 60%, #1d5a87 100%); }
.cg-hero .eyebrow { font-size: .78rem; letter-spacing: .12em; text-transform: uppercase; opacity: .8; }
.cg-hero h1 { font-size: 2.6rem; line-height: 1.1; margin: .5rem 0 .8rem 0; color: #fff; padding: 0;
  font-weight: 800; letter-spacing: -.02em; max-width: 720px; }
.cg-hero p { margin: 0; opacity: .9; font-size: 1.08rem; max-width: 640px; line-height: 1.55; }
.cg-hero.compact { padding: 1.2rem 1.6rem 3.4rem 1.6rem; }
.cg-hero.compact h1 { font-size: 1.5rem; margin: .2rem 0; }
div[data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-f_name),
div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlock"]:has(.st-key-f_name) {
  background: #fff; border-radius: 18px !important; border: 1px solid var(--line) !important;
  box-shadow: 0 18px 40px rgba(11,37,64,.14); margin-top: -3.2rem; padding: .4rem .6rem; position: relative; z-index: 2; }
.stButton button[kind="primary"] { background: var(--navy); border: 0; border-radius: 12px; font-weight: 600;
  padding: .7rem 1rem; font-size: 1rem; }
.stButton button[kind="primary"]:hover { background: var(--blue); }
.stButton button[kind="secondary"] { border-radius: 999px; border: 1px solid var(--line); color: var(--ink);
  background: #fff; font-size: .85rem; }
.stButton button[kind="secondary"]:hover { border-color: var(--blue); color: var(--blue); }
.cg-note { font-size: .84rem; color: var(--muted); margin: .1rem 0 .2rem .2rem; }
.cg-section { margin: 2.4rem 0 .8rem 0; }
.cg-section h3 { font-size: 1.35rem; color: var(--navy); margin: 0 0 .3rem 0; padding: 0; font-weight: 700; }
.cg-section p { color: var(--muted); margin: 0; font-size: .95rem; }
.cg-trust { display: grid; grid-template-columns: repeat(4, 1fr); gap: .8rem; margin-top: 1.6rem; }
.cg-trust div { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 1rem; }
.cg-trust b { display: block; font-size: 1.35rem; color: var(--navy); font-weight: 800; }
.cg-trust span { font-size: .84rem; color: var(--muted); }
.cg-how { display: grid; grid-template-columns: repeat(4, 1fr); gap: .8rem; margin-top: .8rem; }
.cg-how div { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 1rem 1.05rem; }
.cg-how i { font-style: normal; font-size: 1.4rem; display: block; margin-bottom: .4rem; }
.cg-how b { display: block; font-size: .98rem; margin-bottom: .25rem; color: var(--navy); }
.cg-how span { font-size: .85rem; color: var(--muted); line-height: 1.45; }
.cg-legend { display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin-top: .8rem; }
.cg-legend div { border-radius: 14px; padding: 1rem 1.1rem; color: #fff; }
.cg-legend b { display: block; font-size: 1rem; margin-bottom: .2rem; }
.cg-legend span { font-size: .86rem; opacity: .95; }
.cg-label { font-size: .76rem; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin: .9rem 0 .3rem .2rem; }
.cg-progress { background: #fff; border: 1px solid var(--line); border-radius: 18px; padding: 1.2rem 1.4rem;
  margin: 1rem 0; box-shadow: 0 12px 30px rgba(11,37,64,.08); max-width: 560px; }
ul.cg-steps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: .15rem; }
ul.cg-steps li { display: flex; align-items: center; gap: .85rem; font-size: 1.08rem; padding: .55rem .2rem;
  color: #9aa5b1; transition: color .3s ease; margin: 0; }
ul.cg-steps li.active { color: #0f1720; font-weight: 700; }
ul.cg-steps li.done { color: var(--green); font-weight: 600; }
.cg-dot { width: 1.7rem; height: 1.7rem; border-radius: 50%; flex: none; display: inline-flex; align-items: center;
  justify-content: center; font-size: .95rem; font-weight: 800; border: 2px solid #d0d7df; color: #fff; }
ul.cg-steps li.done .cg-dot { background: var(--green); border-color: var(--green); }
ul.cg-steps li.active .cg-dot { border-color: transparent; }
.cg-spin { width: 1.45rem; height: 1.45rem; border-radius: 50%; border: 3px solid #d9dee4; border-top-color: #0f1720;
  display: inline-block; animation: cg-spin .8s linear infinite; }
@keyframes cg-spin { to { transform: rotate(360deg); } }
.cg-progress .cg-count { margin-top: .6rem; padding-top: .6rem; border-top: 1px solid var(--line); }
.cg-step { padding: .36rem .75rem; border-radius: 999px; font-size: .82rem; border: 1px solid #d5dde6;
  color: var(--muted); background: var(--soft); }
.cg-step.done { background: #e6f4ec; border-color: #9fd3b4; color: var(--green); }
.cg-step.active { background: #e8f1fb; border-color: #8fb8e6; color: var(--blue); font-weight: 600; }
.cg-count { font-size: .8rem; color: var(--muted); margin-top: .3rem; }
.cg-verdict { border-radius: 20px; padding: 1.4rem 1.6rem; color: #fff; display: flex; align-items: center;
  gap: 1.5rem; margin: 1.2rem 0 1rem 0; box-shadow: 0 12px 30px rgba(11,37,64,.12); }
.cg-ring { width: 98px; height: 98px; border-radius: 50%; flex: none; display: flex; align-items: center;
  justify-content: center; }
.cg-ring div { width: 78px; height: 78px; border-radius: 50%; display: flex; flex-direction: column;
  align-items: center; justify-content: center; font-weight: 800; font-size: 1.7rem; line-height: 1; }
.cg-ring small { font-size: .7rem; opacity: .9; font-weight: 500; }
.cg-verdict h2 { margin: 0; font-size: 1.45rem; color: #fff; padding: 0; font-weight: 700; }
.cg-verdict p { margin: .25rem 0 0 0; opacity: .95; font-size: .95rem; }
.cg-tags { margin-top: .6rem; display: flex; gap: .4rem; flex-wrap: wrap; }
.cg-tag { background: rgba(255,255,255,.2); border-radius: 999px; padding: .2rem .65rem; font-size: .78rem; }
.cg-card { border: 1px solid var(--line); border-radius: 14px; padding: 1rem 1.05rem; margin-bottom: .75rem; background: #fff; }
.cg-card h4 { margin: 0 0 .3rem 0; padding: 0; font-size: .98rem; display: flex; align-items: center; gap: .5rem; color: var(--ink); }
.cg-card p { margin: 0; font-size: .88rem; color: #3d4a58; line-height: 1.5; }
.cg-badge { width: 1.5rem; height: 1.5rem; border-radius: 50%; display: inline-flex; align-items: center;
  justify-content: center; font-size: .8rem; font-weight: 700; color: #fff; flex: none; }
.cg-badge.ok { background: var(--green); } .cg-badge.na { background: #5f6b7a; } .cg-badge.bad { background: var(--red); }
.cg-src { font-size: .78rem; margin-top: .5rem; display: flex; gap: .35rem; flex-wrap: wrap; }
.cg-src a { color: var(--blue); background: #eef4fa; border-radius: 6px; padding: .12rem .5rem; text-decoration: none; }
.cg-src a.gov { background: #e6f4ec; color: var(--green); font-weight: 600; }
.cg-sum { background: #fff; border: 1px solid var(--line); border-left: 4px solid var(--blue); padding: .9rem 1.1rem;
  border-radius: 12px; font-size: .96rem; margin-bottom: 1rem; color: var(--ink); line-height: 1.55; }
.cg-sample { background: #fff8e6; border: 1px solid #f0d28a; border-radius: 12px; padding: .6rem .9rem;
  font-size: .86rem; color: #5c4100; margin: 1rem 0 0 0; }
.cg-footer { margin-top: 3rem; padding: 1.4rem 0 0 0; border-top: 1px solid var(--line); color: var(--muted);
  font-size: .82rem; display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
/* ---- visual polish ---- */
.stApp, .stApp p, .stApp span, .stApp div, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif; }
.stApp [data-testid="stIconMaterial"], .stApp .material-symbols-rounded, .stApp [class*="material-icons"] {
  font-family: 'Material Symbols Rounded' !important; }
.stApp { background: linear-gradient(180deg, #eef3f8 0px, #f7f9fc 520px, #fbfcfd 100%); }
.stApp p, .stApp li { line-height: 1.6; }
.cg-logo { font-size: 1.25rem; }
.cg-card .cg-badge { margin-right: .15rem; }
.cg-card h4 em { margin-left: .35rem; }
.cg-hero { position: relative; overflow: hidden; box-shadow: 0 24px 60px rgba(11,37,64,.22); }
.cg-hero::after { content: ""; position: absolute; width: 420px; height: 420px; right: -120px; bottom: -220px;
  border-radius: 50%; background: radial-gradient(circle, rgba(120,190,255,.28), transparent 65%); }
.cg-hero .eyebrow { display: inline-block; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.2);
  padding: .3rem .75rem; border-radius: 999px; opacity: 1; font-weight: 600; }
.cg-hero h1, .cg-hero p { position: relative; z-index: 1; }
.stTextInput input, .stSelectbox div[data-baseweb="select"] > div { border-radius: 12px !important; }
/* open select menus: at least 320px wide so long titles ("Mr. (surgeon, UK and Ireland)") are not cut */
div[data-testid="stSelectboxVirtualDropdown"] { min-width: min(320px, 92vw); }
div[data-testid="stSelectboxVirtualDropdown"] [role="option"] { white-space: normal; }
.stTextInput input:focus { box-shadow: 0 0 0 3px rgba(29,90,135,.18) !important; }
.stButton button[kind="primary"] { box-shadow: 0 8px 20px rgba(11,37,64,.25); transition: all .15s ease; }
.stButton button[kind="primary"]:hover { transform: translateY(-1px); box-shadow: 0 12px 26px rgba(11,37,64,.3); }
.stButton button[kind="secondary"], .stDownloadButton button { transition: all .15s ease; }
.stDownloadButton button { border-radius: 12px; border: 1px solid var(--line); background: #fff; font-weight: 500; }
.stDownloadButton button:hover { border-color: var(--blue); color: var(--blue); }
.cg-trust div, .cg-how div, .cg-card { transition: transform .15s ease, box-shadow .15s ease; }
.cg-trust div:hover, .cg-how div:hover { transform: translateY(-2px); box-shadow: 0 10px 24px rgba(11,37,64,.08); }
.cg-trust div { border-top: 3px solid var(--blue); padding: 1.1rem 1.1rem 1rem; }
.cg-trust b { letter-spacing: -.02em; margin-bottom: .2rem; }
.cg-trust span { line-height: 1.5; display: block; }
.cg-how div { padding: 1.15rem; }
.cg-how i { width: 2.6rem; height: 2.6rem; border-radius: 12px; background: #eef4fa; display: flex;
  align-items: center; justify-content: center; font-size: 1.25rem; margin-bottom: .7rem; }
.cg-legend div { color: var(--ink); background: #fff; border: 1px solid var(--line); border-left-width: 5px; }
.cg-legend .green { background: #eef8f2; border-color: #cfe9da; border-left-color: var(--green); }
.cg-legend .yellow { background: #fdf6e7; border-color: #f1dfb8; border-left-color: var(--amber); }
.cg-legend .red { background: #fdefed; border-color: #f4cdc8; border-left-color: var(--red); }
.cg-legend .green b { color: #14532d; } .cg-legend .yellow b { color: #5c3d00; } .cg-legend .red b { color: #7a1a12; }
.cg-legend span { color: #3d4a58; opacity: 1; line-height: 1.5; }
.cg-verdict { background-image: radial-gradient(700px 220px at 95% -30%, rgba(255,255,255,.22), transparent 60%),
  linear-gradient(135deg, rgba(255,255,255,0) 40%, rgba(0,0,0,.16) 100%); }
.cg-card { border-left: 4px solid var(--line); }
.cg-card.ok { border-left-color: var(--green); } .cg-card.na { border-left-color: #9aa5b1; }
.cg-card.bad { border-left-color: var(--red); background: linear-gradient(90deg, #fff6f5 0%, #fff 40%); }
.cg-card:hover { box-shadow: 0 8px 22px rgba(11,37,64,.07); }
.cg-card h4 { font-size: 1rem; font-weight: 700; margin-bottom: .45rem; }
.cg-card h4 em { font-style: normal; font-weight: 500; font-size: .78rem; padding: .12rem .55rem; border-radius: 999px;
  margin-left: auto; white-space: nowrap; }
.cg-card.ok h4 em { background: #e6f4ec; color: var(--green); } .cg-card.na h4 em { background: #eef1f4; color: #4a5562; }
.cg-card.bad h4 em { background: #fde8e6; color: var(--red); }
.cg-sum { background: linear-gradient(90deg, #f3f8fd 0%, #fff 60%); border-left-color: var(--navy); }
div[data-testid="stMetric"] { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: .8rem 1rem; }
div[data-testid="stMetric"] label p { font-size: .78rem !important; color: var(--muted); text-transform: uppercase;
  letter-spacing: .06em; }
div[data-testid="stMetricValue"] { font-size: 1.6rem !important; font-weight: 700; color: var(--navy); }
.stTabs [data-baseweb="tab-list"] { gap: .4rem; border-bottom: 1px solid var(--line); }
.stTabs [data-baseweb="tab"] { font-weight: 600; color: var(--muted); padding: .6rem .2rem; }
.stTabs [aria-selected="true"] { color: var(--navy) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: var(--navy) !important; height: 3px; border-radius: 3px; }
div[data-testid="stExpander"] details { border-radius: 14px; border: 1px solid var(--line); background: #fff; }
.cg-sample { border-radius: 12px; }
.cg-notfound { background: #fff; border: 1px solid var(--line); border-left: 5px solid #5f6b7a; border-radius: 18px;
  padding: 1.3rem 1.5rem; margin: 1.2rem 0 1rem 0; box-shadow: 0 12px 30px rgba(11,37,64,.08); }
.cg-pick h2 { font-size: 1.3rem; color: var(--navy); margin: 1.2rem 0 .6rem 0; padding: 0; }
.cg-cand { display: flex; flex-direction: column; gap: .2rem; margin-bottom: .5rem; }
.cg-cand b { font-size: 1.05rem; color: var(--navy); }
.cg-cand span { color: var(--muted); font-size: .92rem; }
.cg-cand a { font-size: .85rem; text-decoration: none; }
.cg-notfound h2 { margin: 0 0 .4rem 0; padding: 0; font-size: 1.35rem; color: var(--navy); }
.cg-notfound p { margin: 0; color: #3d4a58; }
/* ---- motion: load-in, scroll reveal, hover (all off for prefers-reduced-motion) ---- */
@keyframes cg-rise { from { opacity: 0; transform: translateY(28px); } to { opacity: 1; transform: none; } }
@keyframes cg-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes cg-pop { from { opacity: 0; transform: translateY(16px) scale(.97); } to { opacity: 1; transform: none; } }
@keyframes cg-flow { 0% { background-position: 0% 50%; } 50% { background-position: 100% 50%; }
  100% { background-position: 0% 50%; } }
@keyframes cg-float { 0%, 100% { transform: translate(0, 0); } 50% { transform: translate(-30px, -24px); } }
@keyframes cg-float2 { 0%, 100% { transform: translate(0, 0); } 50% { transform: translate(26px, 18px); } }
@keyframes cg-shine { from { transform: translateX(-120%) skewX(-18deg); opacity: 1; }
  90% { opacity: 1; } to { transform: translateX(420%) skewX(-18deg); opacity: 0; } }
@property --deg { syntax: '<angle>'; inherits: false; initial-value: 0deg; }
@keyframes cg-fill { from { --deg: 0deg; } }

@media (prefers-reduced-motion: no-preference) {
  .cg-hero { background-size: 180% 180%; animation: cg-flow 18s ease-in-out infinite; }
  .cg-hero::after { animation: cg-float 11s ease-in-out infinite; }
  .cg-hero::before { content: ""; position: absolute; width: 260px; height: 260px; left: 55%; top: -120px;
    border-radius: 50%; background: radial-gradient(circle, rgba(255,255,255,.16), transparent 65%);
    animation: cg-float2 13s ease-in-out infinite; pointer-events: none; }
  .cg-hero .eyebrow { animation: cg-rise .7s ease-out both; }
  .cg-hero h1 { animation: cg-rise .8s .1s ease-out both; }
  .cg-hero p { animation: cg-rise .8s .22s ease-out both; }
  div[data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-f_name),
  div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlock"]:has(.st-key-f_name) {
    animation: cg-pop .8s .3s ease-out both; }
  .cg-nav { animation: cg-fade .6s ease-out both; }

  /* report: verdict pops in, ring fills, a light sweeps across, cards follow one by one */
  .cg-verdict { position: relative; overflow: hidden; animation: cg-pop .6s ease-out both; }
  .cg-verdict::after { content: ""; position: absolute; top: 0; bottom: 0; width: 30%; left: 0;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,.28), transparent);
    animation: cg-shine 1.6s .5s ease-in-out both; pointer-events: none; }
  .cg-ring { background: conic-gradient(#fff var(--deg), rgba(255,255,255,.25) 0) !important;
    animation: cg-fill 1.4s .25s cubic-bezier(.2,.8,.2,1) both; }
  .cg-sum { animation: cg-rise .6s .2s ease-out both; }
  .cg-card { animation: cg-rise .55s ease-out both; }
  div[data-testid="stColumn"]:nth-child(2) .cg-card { animation-delay: .08s; }
  div[data-testid="stElementContainer"]:nth-of-type(2) .cg-card { animation-delay: .16s; }
  div[data-testid="stElementContainer"]:nth-of-type(3) .cg-card { animation-delay: .24s; }
  .cg-notfound { animation: cg-pop .6s ease-out both; }

  /* hover */
  .cg-card:hover { transform: translateY(-2px); }
  .cg-legend div { transition: transform .2s ease, box-shadow .2s ease; }
  .cg-legend div:hover { transform: translateY(-3px); box-shadow: 0 12px 26px rgba(11,37,64,.1); }
  .stButton button[kind="primary"] { position: relative; overflow: hidden; }
  .stButton button[kind="primary"]::after { content: ""; position: absolute; top: 0; bottom: 0; width: 40%; left: 0;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,.22), transparent);
    transform: translateX(-150%) skewX(-18deg); transition: transform .6s ease; }
  .stButton button[kind="primary"]:hover::after { transform: translateX(320%) skewX(-18deg); }

  /* scroll reveal where the browser supports scroll-driven animations; elsewhere content is simply shown */
  @supports (animation-timeline: view()) {
    .cg-trust div, .cg-how div, .cg-legend div, .cg-section, div[data-testid="stMetric"], .cg-footer,
    div[data-testid="stExpander"] {
      /* finish once fully on screen, so the last items at the page bottom also end fully visible */
      animation: cg-rise linear both; animation-timeline: view(); animation-range: entry 0% entry 100%; }
  }
}
@media (max-width: 760px) {
  .cg-hero { padding: 1.6rem 1.2rem 4rem 1.2rem; } .cg-hero h1 { font-size: 1.8rem; }
  .cg-trust, .cg-how { grid-template-columns: 1fr 1fr; } .cg-legend { grid-template-columns: 1fr; }
  .cg-verdict { flex-direction: column; align-items: flex-start; } .cg-nav nav { display: none; }
}
</style>
"""


def t(text: str, **values) -> str:
    """UI string in the chosen language (English is the key; see clinicguard/i18n.py)."""
    return translate(text, st.session_state.get("lang", "en"), **values)


def esc(s) -> str:
    return html.escape(str(s or ""))


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host or url[:30]


def is_gov(url: str) -> bool:
    return any(h in domain(url) + "." for h in GOV_HINTS)


def is_practice_note(f: dict) -> bool:
    """G8: the agent's registry note that a surgeon's private practice is authorised (check `other`)."""
    return (f.get("check") == "other" and f.get("status") == "verified" and "private practice" in
            (f.get("detail") or "").lower() and any(is_gov(u) for u in f.get("source_urls") or []))


def check_label(f: dict) -> str:
    return t("Practice authorisation") if is_practice_note(f) else t(CHECK_LABELS.get(f.get("check"), f.get("check")))


@st.cache_resource
def _store(path: str) -> Store:
    return Store(path)


def get_store() -> Store:
    return _store(config.DB_PATH)


@st.cache_data
def _samples(directory: str) -> list[dict]:
    return load_samples(Path(directory))


def get_samples() -> list[dict]:
    return _samples(str(samples_mod.SAMPLES_DIR))


DAILY_LIMIT = int(os.getenv("CLINICGUARD_DAILY_LIMIT", "50") or 50)  # model-backed checks per day (UTC)


@st.cache_resource
def start_registry_bootstrap() -> dict:
    """A fresh server has no registry (data/ is not in git): download the Ministry lists once, in the
    background, so the first visitor is not kept waiting. Off with CLINICGUARD_AUTO_REGISTRY=0."""
    state = {"running": False, "error": ""}
    if os.getenv("CLINICGUARD_AUTO_REGISTRY", "1") == "0" or registry_sources() >= {"moh_health_tourism", "pl_rpwdl"}:
        return state
    from clinicguard import registries

    def work():
        try:
            registries.refresh()
        except Exception as e:  # the app works without the registry; the trust strip says so
            state["error"] = type(e).__name__
        finally:
            state["running"] = False
            registry_status.clear()

    state["running"] = True
    threading.Thread(target=work, daemon=True, name="registry-bootstrap").start()
    return state


def fully_cached(name: str, procedure: str) -> bool:
    """True when every required check is fresh in the store, so a run costs nothing."""
    return {f["check"] for f in get_store().fresh_findings(name, procedure)} >= set(REQUIRED_CHECKS)


def registry_sources() -> set[str]:
    """Registers already downloaded on this server (a new one is fetched on the next boot)."""
    import sqlite3

    from clinicguard import registries
    if not Path(registries.DB_PATH).exists():
        return set()
    try:
        with sqlite3.connect(registries.DB_PATH) as c:
            return {r[0] for r in c.execute("SELECT DISTINCT source FROM registry_entry")}
    except sqlite3.Error:
        return set()


@st.cache_data(ttl=60)
def registry_status() -> tuple[int, str]:
    """(facilities, last refresh date) of the local Ministry registry; (0, '') if never downloaded."""
    import sqlite3
    from datetime import datetime
    from pathlib import Path

    from clinicguard import registries
    if not Path(registries.DB_PATH).exists():
        return 0, ""
    try:
        with sqlite3.connect(registries.DB_PATH) as c:
            n, ts = c.execute("SELECT COUNT(*), MAX(fetched_at) FROM registry_entry "
                              "WHERE source='moh_health_tourism'").fetchone()  # the strip names the Turkish list
    except sqlite3.Error:
        return 0, ""
    return n or 0, datetime.fromtimestamp(ts).strftime("%d %b %Y") if ts else ""


def friendly_error(err: str) -> tuple[str, str]:
    """Map raw API errors to a short headline and what to do next."""
    e = err.lower()
    if "missing settings" in e:
        return t("API keys are missing."), t("Add them to `.env` (see `.env.example`), or open a sample report.")
    if "ratelimit" in e or "429" in e or "rate limit" in e:
        return t("The model provider is rate limiting us."), t("Wait a minute and try again, or switch model.")
    if "authentication" in e or "401" in e or "invalid api key" in e:
        return t("The API key was rejected."), t("Check the key in `.env` for the selected model.")
    if "timeout" in e or "connect" in e:
        return t("A network request timed out."), t("Check the connection and try again.")
    if "no report after" in e:
        return t("The investigation ran out of steps."), t("Try again, or add the city to narrow the search.")
    return t("The check could not finish."), t("Try again. Details are below.")


def steps_html(state: dict) -> str:
    rows = []
    for key, label in STEPS:
        if key == "registry" and not state["registry"]:
            continue
        cls = "done" if key in state["done"] else "active" if key == state["active"] else "todo"
        mark = "✓" if cls == "done" else "<i class='cg-spin'></i>" if cls == "active" else ""
        rows.append(f"<li class='{cls}'><span class='cg-dot'>{mark}</span>{esc(t(label))}</li>")
    counts = t("{n} searches · {m} pages read", n=state["searches"], m=state["reads"])
    if state["cached"]:
        counts += f" · {state['cached']}"
    return f"<div class='cg-progress'><ul class='cg-steps'>{''.join(rows)}</ul><div class='cg-count'>{counts}</div></div>"


def run_check(name: str, city: str, country: str, procedure: str, provider: str, fresh: bool, surgeon: str = ""):
    location = ", ".join(x for x in (city, country) if x)
    state = {"done": set(), "active": "cache", "searches": 0, "reads": 0, "cached": "", "registry": False}
    box = st.empty()
    box.markdown(steps_html(state), unsafe_allow_html=True)

    def on_event(msg: str):
        if msg.startswith("Reusing"):
            state["cached"] = t("reused") + " " + msg.split(":", 1)[1].strip()
        elif "registry" in msg.lower():
            state["registry"] = True
            state["done"].update({"cache", "registry"})
        elif msg.startswith("Searching"):
            state["done"].add("cache")
            state["active"], state["searches"] = "search", state["searches"] + 1
        elif msg.startswith("Reading"):
            state["done"].update({"cache", "search"})
            state["active"], state["reads"] = "read", state["reads"] + 1
        elif msg.startswith(("Grounding", "Checking claims")):
            state["active"] = "verify"
        elif msg.startswith(("Report accepted", "All checks are fresh")):
            state["done"].update(k for k, _ in STEPS)
            state["active"] = ""
        box.markdown(steps_html(state), unsafe_allow_html=True)

    params = inspect.signature(agent.run).parameters
    kwargs = {"location": location} if "location" in params else {}
    if surgeon and "surgeon" in params:
        kwargs["surgeon"] = surgeon
    elif surgeon:  # an agent without the surgeon field: send one combined name
        name = check_key(name, surgeon)
    target = name if kwargs or not location else f"{name}, {location}"
    result = agent.run(target, procedure, provider, on_event=on_event, use_cache=not fresh, **kwargs)
    name = check_key(name, surgeon) if "surgeon" in kwargs else name
    if result.prompt_tokens:
        get_store().record_run()
    if result.report:
        box.empty()
    query = {"name": name, "location": location, "procedure": procedure, "provider": provider, "sample": False}
    runlog.record(result, query)  # cost, time and tokens go to the owner's log, not on the patient's screen
    st.session_state.update(result=result, query=query, chat=[])


def show_sample(sample: dict):
    q = sample.get("query", {})
    st.session_state.update(result=as_result(sample), chat=[],
                            query={"name": q.get("name", ""), "location": q.get("location", ""),
                                   "procedure": q.get("procedure", ""), "provider": default_provider(),
                                   "sample": sample.get("recorded", "earlier")})


def ring(points: int, colour: str) -> str:
    # --deg drives the fill; CSS animates it from 0 (registered with @property), static where unsupported
    return (f"<div class='cg-ring' style='--deg:{points * 3.6}deg; background:conic-gradient(#fff {points * 3.6}deg, "
            f"rgba(255,255,255,.25) 0)'><div style='background:{colour}'>{points}<small>/ 100</small></div></div>")


def sources_html(urls: list[str]) -> str:
    links = "".join(f"<a class='{'gov' if is_gov(u) else ''}' href='{esc(u)}' target='_blank' rel='noopener'>"
                    f"{'🏛 ' if is_gov(u) else ''}{esc(domain(u))}</a>" for u in urls)
    return f"<div class='cg-src'>{links}</div>" if links else ""


def render_report(result, query: dict):
    report, risk = result.report, result.risk
    lang = st.session_state.get("lang", "en")
    original = report
    if lang != "en" and not advisor.is_unmatched(report):
        with st.spinner(t("Translating the report…")):
            report = translate_report(report, lang, query.get("provider") or default_provider())
    title, text, colour = LIGHTS[risk["light"]]
    title, text = t(title), t(text)
    findings = report.get("findings", [])
    all_urls = list(dict.fromkeys(u for f in findings for u in f.get("source_urls") or []))
    tags = [t("{n} verified", n=sum(f.get("status") == "verified" for f in findings)),
            t("{n} sources read", n=len(all_urls))]
    if any(is_gov(u) for u in all_urls):
        tags.append(t("🏛 government registry"))
    if any(is_practice_note(f) for f in findings):
        tags.append(t("🏛 practice authorised"))
    if result.cached_checks:
        tags.append(t("{n} reused", n=len(result.cached_checks)))
    where = f"{esc(query['location'])} · " if query["location"] else ""
    if query.get("sample"):
        st.markdown("<div class='cg-sample'>" + esc(t("Sample report recorded {date} with {model}. Run your own "
                    "check above for fresh results.", date=query["sample"], model=result.model)) + "</div>",
                    unsafe_allow_html=True)
    if getattr(advisor, "is_unmatched", lambda r: False)(report):
        st.markdown("<div class='cg-notfound'><h2>🔍 " + t("No match found") + "</h2><p>"
                    + t("We could not find {name} in the government registries or in public sources. Check the "
                        "spelling of the clinic and the surgeon, and add the city.",
                        name="<b>" + esc(report.get("clinic_name") or query["name"]) + "</b>")
                    + "</p></div>", unsafe_allow_html=True)
        with st.expander(t("What was searched")):
            st.code("\n".join(result.events) or "(no events)", language=None)
        return
    st.markdown(
        f"<div class='cg-verdict' style='background-color:{colour}'>{ring(risk['points'], colour)}<div>"
        f"<h2>{esc(title)} · {esc(report.get('clinic_name') or query['name'])}</h2>"
        f"<p>{where}{esc(t(query['procedure']))} · {esc(text)}</p>"
        f"<div class='cg-tags'>{''.join(f'<span class=cg-tag>{esc(t)}</span>' for t in tags)}</div></div></div>",
        unsafe_allow_html=True)
    if g := report.get("google"):
        line = t("{r} stars from {n} reviews on Google Maps", r=g["rating"], n=g["count"])
        if g["count"] < MIN_REVIEWS:
            line += " · " + t("too few reviews to count")
        st.markdown(f"[{line}]({g['url']})" if g.get("url", "").startswith("https://") else line)
    if report.get("summary"):
        st.markdown(f"<div class='cg-sum'>{esc(report['summary'])}</div>", unsafe_allow_html=True)
    if lang != "en":
        st.caption(t("Translated automatically from the English report. Names and sources are unchanged.")
                   if report is not original else t("Report text comes from the sources and is shown in English."))

    tab_checks, tab_why, tab_ask, tab_src, tab_book = st.tabs(
        [t("Checks"), t("Why this score"), t("Questions for the clinic"), t("Sources ({n})", n=len(all_urls)),
         t("Before you book")])
    with tab_checks:
        order = {"concern": 0, "not_found": 1, "verified": 2}
        cols = st.columns(2)
        for i, f in enumerate(sorted(findings, key=lambda f: order.get(f.get("status"), 3))):
            icon, label, cls = STATUS.get(f.get("status"), ("·", f.get("status"), "na"))
            label = t(label)
            if f.get("status") == "concern" and f.get("severity"):
                label += f" ({t(f['severity'])})"
            cols[i % 2].markdown(
                f"<div class='cg-card {cls}'><h4><span class='cg-badge {cls}'>{icon}</span>"
                f"{esc(check_label(f))}<em>{esc(label)}</em></h4>"
                f"<p>{esc(f.get('detail'))}</p>{sources_html(f.get('source_urls') or [])}"
                f"</div>", unsafe_allow_html=True)
    with tab_why:
        why = explain_score(report)
        st.caption(t("Credentials start at 100 and lose points for missing evidence and problems. With 50 or more "
                     "Google reviews, a weak rating pulls the score down; a good one never raises it. Green needs 75 "
                     "or more with licence and surgeon confirmed; below 45 or any high concern is red. The model "
                     "reports evidence; this fixed rule, not the model, sets the colour."))
        if not why["deductions"]:
            st.markdown(t("No points deducted: every core check was verified and no concern was found."))
        for d in why["deductions"]:
            status = t(STATUS[d["status"]][1]) if d["status"] in STATUS else d["status"]
            st.markdown(f"**−{d['penalty']}** · {t(CHECK_LABELS.get(d['check'], d['check']))} · {status}"
                        + (f" — {d['detail']}" if d.get("detail") else ""))
    with tab_ask:
        for q in report.get("questions_to_ask") or [t("Which surgeon will operate, and what is their "
                                                       "specialist registration number?")]:
            st.markdown(f"- {q}")
    with tab_src:
        for u in all_urls:
            st.markdown(f"- {'🏛 ' if is_gov(u) else ''}[{domain(u)}]({u})")
    with tab_book:
        st.caption(t("General checklist for any procedure abroad. Not medical advice."))
        for i, item in enumerate(CHECKLIST):
            st.checkbox(t(item), key=f"book-{i}")

    if admin:  # run metrics are for the product owner (also in data/run_log.jsonl), not for patients
        render_metrics(result)
    slug = query["name"][:40].replace(" ", "-") or "report"
    d1, d2 = st.columns(2)
    d1.download_button(t("⬇ Report (Markdown)"), report_markdown(report, risk, query["location"]),
                       file_name=f"clinicguard-{slug}.md", use_container_width=True)
    if export is not None and hasattr(export, "report_html"):
        d2.download_button(t("⬇ Report (HTML, printable)"), export.report_html(report, risk, query["location"]),
                           file_name=f"clinicguard-{slug}.html", mime="text/html", use_container_width=True)


def render_metrics(result):
    c = st.columns([1, 1, 1, 1])
    c[0].metric(t("Time"), f"{result.latency_s:.0f}s")
    c[1].metric(t("Cost"), f"${result.cost_usd:.3f}")
    c[2].metric(t("Tokens"), f"{(result.prompt_tokens + result.completion_tokens) / 1000:.0f}k")
    c[3].metric(t("Cited & read"), "n/a" if result.grounded_ratio is None else f"{result.grounded_ratio:.0%}")
    with st.expander(t("Investigation log")):
        st.code("\n".join(result.events) or "(no events)", language=None)


def ask(q: str):
    st.session_state.pending_q = q


def render_advisor(result, query: dict):
    head, clear = st.columns([5, 1])
    head.markdown("#### " + t("Ask the advisor"))
    if st.session_state.chat and clear.button(t("Clear"), key="clear-chat"):
        st.session_state.chat = []
        st.rerun()
    st.caption(t("Answers come only from this report and clinics already checked. No new research, not medical "
                 "advice."))
    if getattr(advisor, "is_unmatched", lambda r: False)(result.report):
        return  # nothing to discuss when nothing was found
    if not signed_in(st.session_state, required_password()):
        st.info(t("🔒 Sign in above to ask the advisor. The report itself is open to everyone."))
        return
    missing = config.provider(query["provider"]).missing()
    if missing:
        st.info(t("The advisor needs a model key ({missing} in `.env`). The report above is complete without it.",
                  missing=", ".join(missing)))
        return
    for m in st.session_state.chat:
        st.chat_message(m["role"]).markdown(m["content"])
    suggest = getattr(advisor, "suggest_questions", None)
    ideas = (suggest(result.report, result.risk) if suggest else None) or [
        f"Why is this {result.risk['light']}?", t("What should I ask about the surgeon?"), t("Is there a safer option?")]
    cols = st.columns(len(ideas[:3]))
    for col, idea in zip(cols, ideas[:3]):
        col.button(idea, on_click=ask, args=(idea,), use_container_width=True, key=f"idea-{idea}")
    # an inline form, not st.chat_input: chat_input makes Streamlit scroll the page to the bottom on load
    with st.form("advisor-form", clear_on_submit=True, border=False):
        f1, f2 = st.columns([5, 1], vertical_alignment="bottom")
        typed = f1.text_input(t("Ask a follow-up question"), key="adv_q", label_visibility="collapsed",
                              placeholder=t("Ask a follow-up question"))
        sent = f2.form_submit_button(t("Ask"), use_container_width=True, key="adv-send")
    q = (typed.strip() if sent else "") or st.session_state.pop("pending_q", None)
    if q:
        st.chat_message("user").markdown(q)
        others = [o for o in get_store().recent_reports(query["procedure"])
                  if o["report"].get("clinic_name") != result.report.get("clinic_name")]
        with st.spinner(t("Thinking…")):
            try:
                extra = {"lang": st.session_state.get("lang", "en")} if "lang" in inspect.signature(answer).parameters else {}
                reply = answer(q, result.report, result.risk, st.session_state.chat, query["provider"], others,
                               **extra)
            except Exception as e:  # keep the report on screen even if the model call fails
                reply = t("The advisor is unavailable right now ({err}).", err=type(e).__name__)
        st.chat_message("assistant").markdown(reply)
        st.session_state.chat += [{"role": "user", "content": q}, {"role": "assistant", "content": reply}]


def split_title(full: str) -> tuple[str, str]:
    """'Op. Dr. Jane Doe' -> ('Op. Dr.', 'Jane Doe'); a name without a known title keeps the default title."""
    full = " ".join(full.split())
    for alias in sorted(TITLE_ALIASES, key=len, reverse=True):
        if full.casefold().startswith(alias.casefold() + " "):
            return TITLE_ALIASES[alias], full[len(alias):].strip()
    return "Dr.", full


def full_surgeon(title: str, name: str) -> str:
    """Title + name for the agent; a title the user typed into the name field wins over the picker."""
    name = " ".join(name.split())
    if not name:
        return ""
    return name if split_title(name)[1] != name or agent.as_surgeon(name) == name else f"{title} {name}"


def fill_example(name: str, city: str, country: str, procedure: str, surgeon: str | None = None):
    st.session_state.update(f_name=name, f_city=city)
    if surgeon is not None:  # the example buttons fill the clinic only and keep a surgeon already typed
        title, st.session_state.f_surgeon = split_title(surgeon)
        set_choice("title", title)
    set_choice("country", country if country in FLAGS else "Other")
    set_choice("procedure", procedure if procedure in PROCEDURES else "Other")


def choice_key(field: str) -> str:
    """Widget key for the country/procedure select boxes. It carries the UI language, so switching language
    re-creates the box and its selected label is shown translated (a fixed key keeps the old label)."""
    return f"w_{field}_{st.session_state.get('lang', 'en')}"


def set_choice(field: str, value: str):
    """Change a select box from code: store the value and drop the widget state in every language."""
    st.session_state[f"f_{field}"] = value
    for code in LANGS:
        st.session_state.pop(f"w_{field}_{code}", None)


def choice_box(col, field: str, label: str, options: list[str], default: str, fmt, help: str | None = None):
    key = choice_key(field)
    if st.session_state.get(key, st.session_state.get(f"f_{field}", default)) not in options:
        st.session_state.pop(key, None)
        st.session_state[f"f_{field}"] = default
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get(f"f_{field}", default)
    value = col.selectbox(label, options, key=key, format_func=fmt, help=help)
    st.session_state[f"f_{field}"] = value
    return value


def city_changed():
    """Enter in the city field picks the country when the city is known (clinicguard/places.py)."""
    if (c := country_for(st.session_state.get("f_city", ""))) and c in FLAGS:
        set_choice("country", c)


def check_key(name: str, surgeon: str) -> str:
    """Same key as agent.run builds: clinic and surgeon (with a Dr. title) joined; used for cache lookups."""
    doctor = agent.as_surgeon(surgeon) if hasattr(agent, "as_surgeon") else surgeon.strip()
    return ", ".join(x for x in (name.strip(), doctor) if x)


def reopen(name: str, procedure: str):
    """Open a recent check: saved evidence is reused, so it is instant and free while it is fresh."""
    fill_example(name, "", "Other", procedure, "")  # the saved name already holds clinic and surgeon
    st.session_state.autorun = True


def load_query_params():
    """A shared link (?clinic=...&city=...&country=...&procedure=...) pre-fills the form once."""
    qp = st.query_params
    if (qp.get("clinic") or qp.get("surgeon")) and not st.session_state.get("qp_loaded"):
        fill_example(qp.get("clinic", ""), qp.get("city", ""), qp.get("country", "Other"),
                     qp.get("procedure", "Other"), qp.get("surgeon", ""))
        st.session_state.qp_loaded = True


def render_sign_in(password: str):
    """Invite-only gate for model-backed actions; sample reports and recent checks stay open."""
    if signed_in(st.session_state, password):
        if st.button(t("Sign out"), key="sign-out"):
            st.session_state.signed_in = False
            st.rerun()
        return
    st.markdown("<div class='cg-note'>" + t("🔒 New checks are invite-only during the beta. The sample report and "
                "clinics checked recently stay open to everyone.") + "</div>", unsafe_allow_html=True)
    with st.form("sign-in", border=False):
        entered = st.text_input(t("Access password"), type="password", key="pw")
        if st.form_submit_button(t("Sign in"), key="sign-in-submit"):
            status = try_sign_in(st.session_state, entered, password)
            if status == "ok":
                st.rerun()
            elif status == "locked":
                st.warning(t("Too many wrong passwords. Wait a minute and try again."))
            else:
                st.error(t("Wrong password."))


def find_surgeons(clinic: str, surgeon: str, location: str, provider: str) -> list[dict]:
    """Doctors at this clinic who match the typed name (one quick search + one short model call)."""
    with st.spinner(t("Looking for the surgeon at this clinic…")):
        return surgeons.find_candidates(clinic, surgeon, location, provider, lang=st.session_state.get("lang", "en"))


def choose_surgeon(c: dict | None, typed: str):
    """Button callback: put the chosen doctor into the form and start the check with them."""
    if c is None:
        st.session_state.picked = typed
        return
    title = TITLE_ALIASES.get(c.get("title") or "", st.session_state.get("f_title", "Dr."))
    set_choice("title", title)
    st.session_state.f_surgeon = c["name"]
    st.session_state.picked = surgeons.full_name(c, title)


def render_pick(pick: dict):
    st.markdown("<div class='cg-pick'><h2>👥 " + t("We found {n} doctors with this name. Which one do you mean?",
                n=len(pick["list"])) + "</h2></div>", unsafe_allow_html=True)
    cols = st.columns(2)
    for i, c in enumerate(pick["list"]):
        with cols[i % 2].container(border=True):
            st.markdown(f"<div class='cg-cand'><b>{esc(c.get('title') or '')} {esc(c['name'])}</b>"
                        + "".join(f"<span>{esc(x)}</span>" for x in (c.get("specialty"), c.get("where")) if x)
                        + f"<a href='{esc(c['url'])}' target='_blank' rel='noopener'>{esc(domain(c['url']))} ↗</a>"
                        "</div>", unsafe_allow_html=True)
            st.button(t("Check this surgeon"), key=f"pick-{i}", type="primary", use_container_width=True,
                      on_click=choose_surgeon, args=(c, pick["surgeon"]))
    st.button(t("None of these: check the name as I typed it"), key="pick-none", on_click=choose_surgeon,
              args=(None, pick["surgeon"]))


def new_check():
    for k in ("result", "query", "chat", "pick"):
        st.session_state.pop(k, None)
    st.query_params.clear()


def default_provider() -> str:
    """The open model when its key is set, else the baseline. End users never choose a model."""
    return next((p for p in config.PROVIDERS if not config.provider(p).missing()), config.PROVIDERS[-1])


st.set_page_config(page_title="ClinicGuard · Check a clinic before you book", page_icon="🛡️", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)
load_query_params()
if st.query_params.get("lang") in LANGS and "lang" not in st.session_state:
    st.session_state.lang = st.query_params.get("lang")
PASSWORD = required_password()
# ?admin=1 alone must not unlock operator settings or skip the daily limit once a password is set
admin = st.query_params.get("admin") == "1" and signed_in(st.session_state, PASSWORD)
samples = get_samples()
bootstrap = start_registry_bootstrap()
n_reg, reg_date = registry_status()
has_result = "result" in st.session_state

nav, lang_col = st.columns([6, 1], vertical_alignment="center")
nav.markdown("<div class='cg-nav'><div class='cg-logo'>🛡️ Clinic<span>Guard</span></div><nav>"
             f"<a href='#how-it-works'>{t('How it works')}</a><a href='#what-the-colours-mean'>"
             f"{t('What the colours mean')}</a><a href='#methodology'>{t('Methodology')}</a></nav></div>",
             unsafe_allow_html=True)
if st.session_state.get("lang") not in LANGS:
    st.session_state.lang = "en"
with lang_col.popover("🌐 " + LANGS[st.session_state.lang], use_container_width=True):
    st.radio("Language", list(LANGS), format_func=LANGS.get, key="lang", label_visibility="collapsed")
if has_result:
    st.markdown(f"<div class='cg-hero compact'><div class='eyebrow'>{t('Independent pre-booking check')}</div>"
                f"<h1>{t('Check another clinic or surgeon')}</h1></div>", unsafe_allow_html=True)
else:
    st.markdown(
        f"<div class='cg-hero'><div class='eyebrow'>{t('Independent pre-booking check')}</div>"
        f"<h1>{t('Is this clinic safe? Know before you book surgery abroad.')}</h1>"
        "<p>" + t("ClinicGuard checks a clinic or surgeon against government licence registries, international "
                  "accreditation, malpractice news and patient complaints, then links every claim to the page it "
                  "came from.") + "</p></div>", unsafe_allow_html=True)

provider, fresh = default_provider(), False
if admin:
    with st.expander(t("Operator settings"), expanded=False):
        provider = st.radio(t("Model"), config.PROVIDERS, index=config.PROVIDERS.index(provider), horizontal=True,
                            format_func=lambda p: f"{p}: {config.provider(p).model or 'not set'}")
        fresh = st.checkbox(t("Fresh check (ignore saved evidence)"))
        if log := runlog.read_text():
            st.download_button(t("⬇ Run log (cost, time, tokens)"), log, file_name="clinicguard-run-log.jsonl",
                               mime="application/json", key="run-log")

with st.container(border=True):
    n1, n2, n3 = st.columns([5, 2, 4])
    name = n1.text_input(t("Clinic"), key="f_name", placeholder=t("e.g. Acibadem Maslak Hospital"))
    title = choice_box(n2, "title", t("Title"), list(TITLES), "Dr.", lambda v: t(TITLES[v]),
                       help=t("Pick the surgeon's title as the clinic writes it."))
    surgeon_name = n3.text_input(t("Surgeon"), key="f_surgeon", placeholder=t("e.g. Jane Doe"))
    surgeon = full_surgeon(title, surgeon_name)
    st.markdown("<div class='cg-note'>" + t("Enter both. Many surgeons share a name, so the clinic tells us which "
                                            "one you mean.") + "</div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    city = c1.text_input(t("City"), key="f_city", placeholder="Istanbul", on_change=city_changed,
                         help=t("Press Enter: a known city selects its country."))
    country = choice_box(c2, "country", t("Country"), COUNTRIES, COUNTRIES[0], lambda c: f"{FLAGS[c]} {t(c)}")
    procedure = choice_box(c3, "procedure", t("Procedure"), PROCEDURES, PROCEDURES[0], t)
    if country in REGISTRY_COUNTRIES:
        st.markdown(f"<div class='cg-note'>{FLAGS[country]} " + t(REGISTRY_NOTES[country]) + "</div>",
                    unsafe_allow_html=True)
    elif country != "Other":
        st.markdown(f"<div class='cg-note'>{FLAGS[country]} " + t("No government registry connected for {country} "
                    "yet: licences are checked through official websites and other public sources found in search.",
                    country=esc(t(country))) + "</div>", unsafe_allow_html=True)
    submitted = st.button(t("Run safety check"), type="primary", use_container_width=True, key="run")
    if PASSWORD:
        render_sign_in(PASSWORD)

autorun = st.session_state.pop("autorun", False)
picked = st.session_state.pop("picked", "")  # a surgeon chosen from the list of same-name doctors
if submitted or picked:
    st.session_state.pop("pick", None)
surgeon = picked or surgeon
key = check_key(name, surgeon)
location = ", ".join(x for x in (city.strip(), "" if country == "Other" else country) if x)
go = submitted or autorun or bool(picked)
if submitted and not (name.strip() and surgeon):  # a surgeon's name alone can match thousands of people
    st.warning(t("Enter both the clinic and the surgeon's name."))
elif go and not signed_in(st.session_state, PASSWORD) and not fully_cached(key, procedure):
    st.warning(t("Sign in to run a new check. Clinics checked recently open without signing in, and the sample "
                 "report shows a full result."))
    if samples:
        st.button(t("📄 See a sample report"), on_click=show_sample, args=(samples[0],), key="sample-after-signin")
elif go and not admin and get_store().runs_today() >= DAILY_LIMIT \
        and not fully_cached(key, procedure):
    st.warning(t("Today's free checks are used up. Clinics checked recently still open instantly, and the "
                 "sample report shows a full result. New checks reopen tomorrow."))
    if samples:
        st.button(t("📄 See a sample report"), on_click=show_sample, args=(samples[0],), key="sample-after-limit")
elif submitted and not fully_cached(key, procedure) and         len(found := find_surgeons(name.strip(), surgeon, location, provider)) > 1:
    st.session_state.pick = {"surgeon": surgeon, "list": found, "for": key}  # wait for the patient to choose
elif go:
    run_check(name.strip(), city.strip(), "" if country == "Other" else country, procedure, provider,
              fresh and not autorun, surgeon)
    st.query_params.from_dict({k: v for k, v in {"clinic": name.strip(), "surgeon": surgeon,
                                                 "city": city.strip(),
                                                 "country": country, "procedure": procedure,
                                                 "lang": st.session_state.get("lang", "en")}.items() if v})
    has_result = "result" in st.session_state
if (pick := st.session_state.get("pick")) and not has_result and pick["for"] == key:
    render_pick(pick)
elif not has_result:
    st.markdown(f"<div class='cg-label'>{t('Try an example')}</div>", unsafe_allow_html=True)
    ex = st.columns(len(EXAMPLES) + (1 if samples else 0))
    for col, e in zip(ex, EXAMPLES):
        col.button(e[0].replace(" Hospital", ""), on_click=fill_example, args=e, use_container_width=True,
                   key=f"ex-{e[0]}", help=f"{e[0]}, {e[1]} · {e[3]}")
    if samples:
        s0 = samples[0]
        ex[-1].button(t("📄 See a sample report"), on_click=show_sample, args=(s0,), key=f"sample-{s0['id']}",
                      use_container_width=True, help=t("A real recorded check. No API key needed."))


if res := st.session_state.get("result"):
    st.button(t("← New check"), on_click=new_check, key="new-check")
    if res.error and not res.report:
        head, todo = friendly_error(res.error)
        st.error(f"**{head}** {todo}")
        with st.expander(t("Technical details")):
            st.code(res.error, language=None)
        if samples:
            st.info(t("Meanwhile, open the sample report to see what a result looks like."))
            st.button(t("📄 See a sample report"), on_click=show_sample, args=(samples[0],), key="sample-after-error")
    else:
        render_report(res, st.session_state.query)
        if not st.session_state.query.get("sample"):
            st.caption(t("🔗 Share this check: the link in your address bar opens it with the same clinic and "
                         "procedure; while the evidence is fresh it loads instantly and free."))
        st.divider()
        render_advisor(res, st.session_state.query)
else:
    reg_stat = t("<b>{n}</b><span>licensed facilities from the Turkish Ministry of Health{updated}</span>",
                 n=f"{n_reg:,}", updated=t(", updated {date}", date=reg_date) if reg_date else "") if n_reg else \
        (t("<b>🏛</b><span>Downloading the Turkish Ministry registry, ready in about a minute</span>")
         if bootstrap.get("running") else
         t("<b>🏛</b><span>Government licence registries checked first where available</span>"))
    st.markdown(
        f"<div class='cg-trust'><div>{reg_stat}</div><div>"
        + t("<b>100%</b><span>of cited sources must be pages the agent actually read; others are removed</span>")
        + "</div><div>" + t("<b>Fixed rules</b><span>set the colour, not the AI, so every score is explainable</span>")
        + "</div><div>" + t("<b>Independent</b><span>No clinic commissions, no paid placements</span>")
        + "</div></div>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='cg-section' id='how-it-works'><h3>{t('How it works')}</h3><p>"
        + t("Four steps, usually under three minutes. A clinic checked recently opens instantly.")
        + "</p></div><div class='cg-how'>"
        + "".join(f"<div><i>{i}</i><b>{t(b)}</b><span>{t(sp)}</span></div>" for i, b, sp in [
            ("🏛", "1. Licence", "The government registry is checked first (Turkey and Poland today)."),
            ("🔎", "2. Research", "Accreditation, surgeon credentials, malpractice news, complaints and price."),
            ("🔗", "3. Verify", "Every claim must cite a page that was really read. Unsupported claims are dropped."),
            ("⚖️", "4. Score", "Fixed rules turn the evidence into green, yellow or red.")])
        + "</div>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='cg-section' id='what-the-colours-mean'><h3>{t('What the colours mean')}</h3><p>"
        + t("Missing evidence is not proof of wrongdoing; it is a question to ask the clinic.")
        + "</p></div><div class='cg-legend'>"
        + "".join(f"<div class='{k}'><b>{t(b)}</b><span>{t(sp)}</span></div>" for k, b, sp in [
            ("green", "🟢 Low risk", "Licence and surgeon verified, no serious concerns found."),
            ("yellow", "🟡 Ask before booking", "Key evidence missing or minor concerns. Ask the clinic the suggested questions."),
            ("red", "🔴 Serious concerns", "A serious, sourced concern or too little evidence to trust. Review the sources.")])
        + "</div>", unsafe_allow_html=True)
    if recent := get_store().recent_reports(limit=6):
        st.markdown(f"<div class='cg-section'><h3>{t('Recently checked')}</h3><p>"
                    f"{t('Open instantly from saved evidence.')}</p></div>", unsafe_allow_html=True)
        cols = st.columns(3)
        for i, r in enumerate(recent):
            dot = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(r["risk"].get("light"), "⚪")
            cols[i % 3].button(f"{dot} {r['target']} · {t(r['procedure'])} · {r['risk'].get('points', '?')}/100",
                               on_click=reopen, args=(r["target"], r["procedure"]),
                               key=f"recent-{r['target']}-{r['procedure']}", use_container_width=True)
    with st.expander(t("Compare two clinics you have checked")):
        a, b = st.columns(2)
        first, second = a.text_input(t("Clinic A")), b.text_input(t("Clinic B"))
        if st.button(t("Compare"), disabled=not (first and second)):
            cmp = compare([first, second], procedure, get_store())

            def verdict(clinic):
                v = cmp["scores"][clinic]
                return t("no saved evidence") if v is None else f"{t(LIGHTS[v['light']][0])} {v['points']}/100"

            st.markdown(f"| {t('Check')} | {first} | {second} |\n|---|---|---|\n"
                        + "".join(f"| {t(CHECK_LABELS.get(c, c))} | {cmp['rows'][first][c]} | "
                                  f"{cmp['rows'][second][c]} |\n" for c in cmp["checks"])
                        + f"| **{t('Verdict')}** | {verdict(first)} | {verdict(second)} |")
    st.markdown(
        f"<div class='cg-section' id='methodology'><h3>{t('Methodology')}</h3><p>"
        + t("An AI agent plans the research and reads public sources; code rejects any citation it did not actually "
            "retrieve; a fixed scoring rule sets the colour. Findings are reused for 3 to 90 days depending on the "
            "check, then researched again. Accreditation bodies that block automated access (such as JCI) are "
            "checked through cited pages instead.")
        + "</p></div>", unsafe_allow_html=True)

st.markdown(f"<div class='cg-footer'><span>{t('🛡️ ClinicGuard · independent, no clinic commissions')}</span>"
            f"<span>{t('Summarises public sources. Not medical advice.')}</span></div>", unsafe_allow_html=True)
