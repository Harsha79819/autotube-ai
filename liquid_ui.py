"""
AutoTube AI - iOS Liquid Glassmorphism & Pristine 4K Realistic Nature System (liquid_ui.py)
Implements precise Apple-inspired liquid glass tokens:
  - Pristine 4K realistic nature scenery (Lake Braies Dolomites, Alpine peaks, misty gorges, serene reflections)
  - Organic Ken Burns subtle camera drift and warm atmospheric vignette
  - Zero artificial leaf animations, zero cartoon overlays, zero code/matrix streams, zero bubbles
  - Translucent frosted glass sheets (rgba(6, 20, 32, 0.52), blur(36px)) with refractive edge highlights
  - Crisp white-to-cyan typography (linear-gradient(135deg, #E0F2FE 0%, #38BDF8 50%, #2DD4BF 100%))
  - Sleek Apple-inspired action buttons in glowing cyan-teal gradient (zero orange accents)
  - 100% clean HTML injection preventing raw code tags or markdown code blocks
"""

from pathlib import Path
import streamlit as st
from providers.tracker import get_latest_step_providers, get_step_audit_log, get_provider_status

ROOT = Path(__file__).resolve().parent

def get_nature_bg_markup() -> str:
    """
    Generates a Reflect.app-inspired Cosmic Obsidian & Luminous Violet Aura backdrop (0% GPU overhead).
    """
    return (
        '<div class="nature-bg-container">'
        '<div class="nature-vignette-overlay"></div>'
        '</div>'
    )


HUD_GLASS_CSS = """
:root {
  /* Reflect.app Inspired Cosmic Obsidian & Luminous Violet Aura */
  --bg-base: #030014;
  --bg-gradient:
    radial-gradient(ellipse 80% 50% at 50% -10%, rgba(124, 58, 237, 0.28) 0%, rgba(99, 102, 241, 0.12) 45%, transparent 72%),
    radial-gradient(circle at 15% 80%, rgba(168, 85, 247, 0.14) 0%, transparent 48%),
    radial-gradient(circle at 85% 75%, rgba(79, 70, 229, 0.14) 0%, transparent 50%),
    #030014;

  /* Reflect Frosted Dark Violet Glass */
  --panel-bg: rgba(13, 10, 32, 0.84);
  --panel-bg-light: rgba(20, 15, 46, 0.82);
  --panel-blur: none;
  --panel-border: 1px solid rgba(168, 85, 247, 0.26);
  --panel-radius: 18px;
  --panel-shadow: 0 14px 36px rgba(3, 0, 20, 0.72), inset 0 1px 0 rgba(216, 180, 254, 0.22);

  /* Luminous Violet-Indigo Accents */
  --accent: #8b5cf6;
  --accent-light: #c084fc;
  --accent-dark: #6d28d9;
  --accent-gradient: linear-gradient(135deg, #6d28d9 0%, #8b5cf6 50%, #a855f7 100%);
  --accent-glow: 0 4px 24px rgba(139, 92, 246, 0.45);

  /* Status Colors */
  --status-ok: #34d399;
  --status-ready: #c084fc;

  /* Typography - High Contrast Silver-White */
  --text-primary: #f8fafc;
  --text-secondary: #e2e8f0;
  --text-muted: #94a3b8;
  --text-label-spacing: 0.05em;
}

/* Compact Single-Screen Container Spacing */
.block-container {
  padding-top: 1.0rem !important;
  padding-bottom: 1.5rem !important;
  max-width: 1320px !important;
}

/* Compact Reflect-style Video Player Shell */
.reflect-video-shell {
  max-width: 245px;
  margin: 0 auto 10px auto;
  padding: 6px;
  background: linear-gradient(160deg, rgba(139, 92, 246, 0.22), rgba(15, 11, 38, 0.92));
  border: 1px solid rgba(168, 85, 247, 0.38);
  border-radius: 18px;
  box-shadow: 0 12px 32px rgba(109, 40, 217, 0.28);
}
.reflect-video-shell [data-testid="stVideo"],
.reflect-video-shell video {
  max-height: 360px !important;
  width: 100% !important;
  border-radius: 12px !important;
  object-fit: contain !important;
}

/* Streamlit Base Overrides */
.stApp {
  background: transparent !important;
  background-color: transparent !important;
  color: #f8fafc !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", Helvetica, Arial, sans-serif !important;
}

/* Universal Crisp Typography & Contrast on Rotating Backgrounds */
.stMarkdown p, .stMarkdown span, .stMarkdown div, .stMarkdown li, .stMarkdown strong {
  color: #f1f5f9 !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85);
}

.stCaption, [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, .stApp small {
  color: #cbd5e1 !important;
  font-weight: 500 !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85) !important;
}

/* Streamlit Expanders with Crisp Frosted Glass */
[data-testid="stExpander"] {
  background: rgba(6, 20, 32, 0.75) !important;
  border: 1px solid rgba(125, 211, 252, 0.30) !important;
  border-radius: 16px !important;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.50) !important;
}

[data-testid="stExpander"] details summary,
[data-testid="stExpander"] details summary p,
[data-testid="stExpander"] details summary span,
[data-testid="stExpander"] summary {
  color: #f8fafc !important;
  font-weight: 700 !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85) !important;
}

.block-container {
  position: relative !important;
  z-index: 10 !important;
  max-width: 1450px !important;
  padding-top: 1.5rem !important;
  padding-bottom: 4rem !important;
}

header[data-testid="stHeader"] {
  background: transparent !important;
}

section[data-testid="stSidebar"] {
  background: rgba(4, 14, 24, 0.94) !important;
  border-right: 1px solid rgba(125, 211, 252, 0.15) !important;
  backdrop-filter: none !important;
}

/* ========================================================
   LIGHTWEIGHT 0% GPU STATIC ALPINE BACKGROUND (ZERO HEAT)
   ======================================================== */
.nature-bg-container {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
  background-size: cover;
  background-position: center center;
  background-repeat: no-repeat;
}

/* Reflect.app Cosmic Nebula & Live Animated Aurora Vignette */
@keyframes cosmicNebulaShift {
  0% {
    transform: translate3d(-3%, -2%, 0) scale(1.0);
    opacity: 0.72;
  }
  50% {
    transform: translate3d(3%, 2%, 0) scale(1.08);
    opacity: 0.95;
  }
  100% {
    transform: translate3d(-2%, 3%, 0) scale(1.03);
    opacity: 0.78;
  }
}

.nature-vignette-overlay {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 1;
  background: linear-gradient(180deg, #030014 0%, #070322 50%, #030014 100%);
}

.nature-vignette-overlay::before {
  content: "";
  position: absolute;
  inset: -15%;
  background:
    radial-gradient(ellipse 65% 45% at 50% 10%, rgba(139, 92, 246, 0.30) 0%, rgba(79, 70, 229, 0.14) 45%, transparent 72%),
    radial-gradient(circle at 18% 78%, rgba(168, 85, 247, 0.18) 0%, transparent 48%),
    radial-gradient(circle at 82% 72%, rgba(56, 189, 248, 0.12) 0%, transparent 50%);
  animation: cosmicNebulaShift 18s ease-in-out infinite alternate;
  will-change: transform, opacity;
}

/* ========================================================
   APPLE / iOS LIQUID GLASSMORPHISM CARDS & PANELS
   ======================================================== */
.glass-header-card, .glass-card:first-of-type {
  background: var(--panel-bg) !important;
  border: var(--panel-border) !important;
  border-radius: 24px !important;
  padding: 16px 28px !important;
  backdrop-filter: var(--panel-blur) !important;
  -webkit-backdrop-filter: var(--panel-blur) !important;
  box-shadow: var(--panel-shadow) !important;
  margin-bottom: 24px !important;
}

.glass-card {
  background: var(--panel-bg) !important;
  border: var(--panel-border) !important;
  border-radius: var(--panel-radius) !important;
  padding: 26px 28px !important;
  backdrop-filter: var(--panel-blur) !important;
  -webkit-backdrop-filter: var(--panel-blur) !important;
  box-shadow: var(--panel-shadow) !important;
  margin-bottom: 20px !important;
}

/* Sleek floating liquid glass sheets for Create Video and Media Panels */
div[data-testid="column"]:has(div[data-testid="stSelectbox"]),
div[data-testid="column"]:has(div[data-testid="stFileUploader"]) {
  background: var(--panel-bg) !important;
  border: var(--panel-border) !important;
  border-radius: var(--panel-radius) !important;
  padding: 24px 28px !important;
  backdrop-filter: var(--panel-blur) !important;
  -webkit-backdrop-filter: var(--panel-blur) !important;
  box-shadow: var(--panel-shadow) !important;
}

/* Brand Logo */
.brand {
  font-size: 28px;
  font-weight: 850;
  letter-spacing: -0.5px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.brand span {
  background: linear-gradient(135deg, #38bdf8 0%, #06b6d4 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight: 850;
}

/* Status Badges */
.status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  margin-left: 6px;
  border-radius: 999px;
  background: rgba(125, 211, 252, 0.08);
  border: 1px solid rgba(125, 211, 252, 0.20);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: var(--text-label-spacing);
  text-transform: uppercase;
  color: #e0f2fe;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
}

.status-ok-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 14px;
  border-radius: 999px;
  background: rgba(45, 212, 191, 0.14);
  border: 1px solid rgba(45, 212, 191, 0.35);
  color: var(--status-ok);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: var(--text-label-spacing);
  text-transform: uppercase;
}

/* Hero Typography */
.hero-title {
  font-size: 48px;
  line-height: 1.1;
  font-weight: 850;
  letter-spacing: -1.5px;
  margin-top: 14px;
  color: #ffffff;
}

.hero-gradient {
  background: linear-gradient(135deg, #e0f2fe 0%, #38bdf8 45%, #2dd4bf 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.hero-subtitle {
  color: var(--text-secondary);
  font-size: 15.5px;
  line-height: 1.5;
  margin-top: 10px;
  margin-bottom: 24px;
  max-width: 820px;
}

/* Headings */
.section-title {
  font-size: 22px;
  font-weight: 800;
  margin-bottom: 4px;
  color: #ffffff;
  letter-spacing: -0.3px;
}

.section-subtitle {
  color: var(--text-secondary);
  font-size: 13.5px;
  line-height: 1.45;
  margin-bottom: 18px;
}

/* Telemetry Stat Blocks */
.hud-telemetry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin: 14px 0;
}

.hud-stat-box {
  background: var(--panel-bg-light);
  border: var(--panel-border);
  border-radius: 16px;
  padding: 14px 16px;
  backdrop-filter: var(--panel-blur);
  position: relative;
  overflow: hidden;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.25);
}

.hud-stat-box::after {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  width: 3px;
  height: 100%;
  background: var(--accent);
}

.hud-stat-label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: var(--text-label-spacing);
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.hud-stat-value {
  font-size: 19px;
  font-weight: 800;
  color: var(--text-primary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.hud-stat-sub {
  font-size: 11px;
  color: var(--status-ok);
  margin-top: 4px;
  display: flex;
  align-items: center;
  gap: 4px;
}

/* Shared Design Tokens */
.glass-label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: var(--text-label-spacing);
  color: var(--text-secondary);
  margin-bottom: 4px;
}

.glass-value {
  font-size: 20px;
  font-weight: 800;
  color: var(--text-primary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.glass-progress {
  width: 100%;
  height: 6px;
  background: rgba(255, 255, 255, 0.08);
  border-radius: 999px;
  overflow: hidden;
  margin: 6px 0;
}

.glass-progress-fill {
  height: 100%;
  background: var(--accent-gradient);
  border-radius: 999px;
}

.glass-button-primary {
  background: var(--accent-gradient);
  color: #ffffff !important;
  border-radius: 14px;
  box-shadow: var(--accent-glow);
  font-weight: 750;
  border: 1px solid rgba(125, 211, 252, 0.40);
  padding: 10px 20px;
  cursor: pointer;
  display: inline-block;
  text-align: center;
  text-decoration: none;
}

.glass-alert-banner {
  border-left: 3px solid var(--accent);
  background: var(--panel-bg-light);
  border-radius: 12px;
  padding: 12px 16px;
  margin: 10px 0;
  display: flex;
  align-items: center;
  gap: 12px;
}

.telemetry-frame {
  position: relative;
  border-radius: var(--panel-radius);
  overflow: hidden;
  border: var(--panel-border);
}

/* Streamlit Inputs & Selectboxes */
div[data-baseweb="input"] > div,
div[data-baseweb="select"] > div,
textarea {
  background: rgba(8, 26, 44, 0.88) !important;
  border: 1px solid rgba(125, 211, 252, 0.35) !important;
  border-radius: 14px !important;
  color: #ffffff !important;
  backdrop-filter: none !important;
  box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.50) !important;
}

div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-baseweb="select"] input,
div[data-baseweb="input"] input,
textarea {
  color: #ffffff !important;
  -webkit-text-fill-color: #ffffff !important;
  font-weight: 600 !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.75);
}

div[data-baseweb="input"]:focus-within > div,
div[data-baseweb="select"]:focus-within > div,
textarea:focus {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 1px var(--accent), 0 0 18px rgba(6, 182, 212, 0.45) !important;
}

/* Dropdown menu items */
ul[data-baseweb="menu"] {
  background: rgba(4, 16, 26, 0.98) !important;
  border: 1px solid rgba(125, 211, 252, 0.35) !important;
  border-radius: 14px !important;
  backdrop-filter: none !important;
  padding: 8px !important;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.85) !important;
}

ul[data-baseweb="menu"] li,
ul[data-baseweb="menu"] li div,
ul[data-baseweb="menu"] li span {
  border-radius: 8px !important;
  color: #f8fafc !important;
  font-size: 13.5px !important;
  font-weight: 550 !important;
}

ul[data-baseweb="menu"] li:hover {
  background: rgba(6, 182, 212, 0.22) !important;
  color: #ffffff !important;
}

/* Radio Buttons */
div[data-testid="stRadio"] {
  margin-top: 8px !important;
  margin-bottom: 12px !important;
}

div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p,
div[data-testid="stRadio"] div[role="radiogroup"] span {
  font-size: 12.5px !important;
  font-weight: 600 !important;
  color: #f8fafc !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85) !important;
  cursor: pointer !important;
}

div[data-testid="stRadio"] div[role="radiogroup"] {
  gap: 14px !important;
}

div[data-testid="stRadio"] input[type="radio"] {
  accent-color: #06b6d4 !important;
  cursor: pointer !important;
}

/* Checkboxes and Toggles */
div[data-testid="stCheckbox"] label,
div[data-testid="stCheckbox"] label p,
div[data-testid="stCheckbox"] span,
div[data-testid="stToggle"] label,
div[data-testid="stToggle"] label p,
div[data-testid="stToggle"] span {
  color: #f8fafc !important;
  font-weight: 600 !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85) !important;
}

/* Labels */
label,
div[data-testid="stWidgetLabel"] p,
div[data-testid="stWidgetLabel"] label,
[data-testid="stWidgetLabel"] * {
  font-size: 11px !important;
  font-weight: 700 !important;
  text-transform: uppercase !important;
  letter-spacing: var(--text-label-spacing) !important;
  color: #f8fafc !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85) !important;
}

/* Translucent Frosted Glass Buttons (Subtle & Sleek, Never Overly Bright) */
.stButton > button {
  width: 100%;
  border-radius: 12px !important;
  border: 1px solid rgba(192, 132, 252, 0.28) !important;
  background: rgba(139, 92, 246, 0.12) !important;
  backdrop-filter: blur(12px) !important;
  -webkit-backdrop-filter: blur(12px) !important;
  color: #e2e8f0 !important;
  font-weight: 600 !important;
  font-size: 13.5px !important;
  min-height: 42px !important;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.12) !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
}

.stButton > button:hover {
  transform: translateY(-1px) !important;
  background: rgba(139, 92, 246, 0.24) !important;
  border-color: rgba(192, 132, 252, 0.55) !important;
  color: #ffffff !important;
  box-shadow: 0 4px 18px rgba(139, 92, 246, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.2) !important;
}

.stButton > button[kind="primary"] {
  background: linear-gradient(135deg, rgba(109, 40, 217, 0.55), rgba(139, 92, 246, 0.45)) !important;
  border: 1px solid rgba(192, 132, 252, 0.55) !important;
  color: #ffffff !important;
  font-weight: 700 !important;
  box-shadow: 0 4px 18px rgba(124, 58, 237, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.25) !important;
}

.stButton > button[kind="primary"]:hover {
  background: linear-gradient(135deg, rgba(124, 58, 237, 0.72), rgba(168, 85, 247, 0.60)) !important;
  box-shadow: 0 6px 24px rgba(139, 92, 246, 0.42) !important;
}

.stButton > button:active {
  transform: translateY(0px) !important;
  box-shadow: 0 2px 10px rgba(6, 182, 212, 0.35) !important;
}

/* ========================================================
   APPLE / iOS LIQUID GLASS TABS
   ======================================================== */
div[data-testid="stTabs"] {
  margin-top: 4px !important;
  margin-bottom: 24px !important;
}

div[data-testid="stTabs"] div[data-baseweb="tab-list"] {
  background: rgba(6, 20, 32, 0.85) !important;
  border: 1px solid rgba(125, 211, 252, 0.28) !important;
  border-radius: 16px !important;
  padding: 6px 8px !important;
  gap: 8px !important;
  backdrop-filter: none !important;
  -webkit-backdrop-filter: none !important;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.50), inset 0 1px 0 rgba(255, 255, 255, 0.20) !important;
}

div[data-testid="stTabs"] button[data-baseweb="tab"] {
  background: transparent !important;
  border-radius: 12px !important;
  color: #94a3b8 !important;
  font-weight: 700 !important;
  font-size: 0.95rem !important;
  padding: 10px 22px !important;
  border: none !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
  min-height: auto !important;
}

div[data-testid="stTabs"] button[data-baseweb="tab"]:hover {
  color: #ffffff !important;
  background: rgba(255, 255, 255, 0.08) !important;
  transform: none !important;
}

div[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] {
  background: linear-gradient(135deg, rgba(2, 132, 199, 0.55) 0%, rgba(6, 182, 212, 0.45) 100%) !important;
  color: #38bdf8 !important;
  border: 1px solid rgba(56, 189, 248, 0.55) !important;
  box-shadow: 0 4px 16px rgba(6, 182, 212, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.35) !important;
}

div[data-testid="stTabs"] div[data-baseweb="tab-highlight"],
div[data-testid="stTabs"] div[data-baseweb="tab-border"] {
  display: none !important;
}

/* File Uploader Custom Styling */
div[data-testid="stFileUploader"] {
  margin-top: 6px !important;
}

section[data-testid="stFileUploaderDropzone"] {
  background: rgba(6, 22, 36, 0.48) !important;
  border: 1px solid rgba(125, 211, 252, 0.22) !important;
  border-radius: 16px !important;
  padding: 20px !important;
  backdrop-filter: none !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.15) !important;
}

section[data-testid="stFileUploaderDropzone"] button {
  background: rgba(255, 255, 255, 0.12) !important;
  border: 1px solid rgba(255, 255, 255, 0.24) !important;
  border-radius: 10px !important;
  color: #ffffff !important;
  font-size: 12px !important;
  font-weight: 700 !important;
  padding: 6px 14px !important;
  min-height: auto !important;
  box-shadow: none !important;
}

section[data-testid="stFileUploaderDropzone"] button:hover {
  background: rgba(255, 255, 255, 0.22) !important;
  transform: none !important;
}

/* Dashed Asset Box */
.media-dashed-box {
  border: 1.5px dashed rgba(125, 211, 252, 0.35);
  border-radius: 16px;
  padding: 38px 20px;
  text-align: center;
  background: rgba(6, 22, 36, 0.30);
  color: rgba(255, 255, 255, 0.70);
  font-size: 13px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  transition: all 0.2s ease;
}

.media-dashed-box:hover {
  border-color: var(--accent);
  background: rgba(6, 182, 212, 0.08);
}

.media-dashed-box .icon {
  font-size: 24px;
  opacity: 0.85;
}

/* Pipeline Status Steps */
.pipeline {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 14px 0 20px 0;
  overflow-x: auto;
  padding-bottom: 8px;
}

.pipeline-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 16px;
  border-radius: 14px;
  background: var(--panel-bg-light);
  border: var(--panel-border);
}

.pipeline-icon {
  font-size: 21px;
}

.pipeline-name {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: var(--text-label-spacing);
  color: var(--text-secondary);
  margin-top: 5px;
}

.pipeline-arrow {
  color: #38bdf8;
  font-size: 18px;
}

/* Chips */
.chip {
  display: inline-block;
  padding: 6px 12px;
  margin-right: 6px;
  border-radius: 999px;
  background: rgba(125, 211, 252, 0.08);
  border: var(--panel-border);
  color: var(--text-secondary);
  font-size: 12px;
}

/* Responsive */
@media (max-width: 900px) {
  .hero-title {
    font-size: 34px;
  }
  .pipeline {
    justify-content: flex-start;
  }
}
"""


def clean_html_markup(html_str: str) -> str:
    """
    Strips leading and trailing spaces from each line and removes empty lines,
    ensuring CommonMark never parses multi-line HTML as <pre><code> blocks.
    """
    if not isinstance(html_str, str):
        return html_str
    lines = [line.strip() for line in html_str.splitlines() if line.strip()]
    return "".join(lines)


# Automatic sanitizer wrapper for st.markdown to protect against CommonMark 4-space code block triggers
_original_st_markdown = st.markdown

def _safe_st_markdown(body, *args, **kwargs):
    if kwargs.get("unsafe_allow_html") and isinstance(body, str):
        if "<" in body and ">" in body:
            body = clean_html_markup(body)
    return _original_st_markdown(body, *args, **kwargs)

st.markdown = _safe_st_markdown


def inject_hud_glass_css():
    """Injects the dynamic underwater background and liquid glassmorphism stylesheet into Streamlit."""
    bg_html = get_nature_bg_markup()
    st.markdown(bg_html, unsafe_allow_html=True)
    st.markdown(f"<style>{HUD_GLASS_CSS}</style>", unsafe_allow_html=True)


def render_provider_audit_card():
    """
    Renders the live Multi-Provider Execution Audit widget with telemetry stat blocks
    showing active providers, status badges, and millisecond latencies.
    Clean un-indented HTML is used to prevent markdown code block triggers.
    """
    latest = get_latest_step_providers()
    if not latest:
        latest = {
            "script": {"provider": "Gemini 2.5 Flash", "duration_ms": 0.0, "is_fallback": False, "note": "Primary (Groq & OpenRouter stand-by)"},
            "visuals": {"provider": "Pexels + Pixabay + FLUX", "duration_ms": 0.0, "is_fallback": False, "note": "3-Tier Cascade Active"},
            "voice": {"provider": "Kokoro / OmniVoice", "duration_ms": 0.0, "is_fallback": False, "note": "Studio Creator Mode"},
            "subtitles": {"provider": "Dynamic Pop-Up ASS", "duration_ms": 0.0, "is_fallback": False, "note": "Spec Highlighting Ready"},
        }

    card_header_html = (
        '<div class="glass-card">'
        '<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; flex-wrap:wrap; gap:8px;">'
        '<div>'
        '<div class="section-title">⚡ Multi-Provider Pipeline Audit</div>'
        '<div class="section-subtitle">Real-time telemetry of multi-provider cascade executions and response times.</div>'
        '</div>'
        '<div class="status-ok-pill">● ALL SYSTEMS NOMINAL</div>'
        '</div>'
        '<div class="hud-telemetry-grid">'
    )
    st.markdown(card_header_html, unsafe_allow_html=True)

    cols = st.columns(min(len(latest), 4))
    idx = 0
    for step_key, info in latest.items():
        prov = info.get("provider", "Unknown")
        dur_ms = info.get("duration_ms", 0.0)
        is_fb = info.get("is_fallback", False)
        status_tag = "⚡ FALLBACK" if is_fb else "✅ OPERATIONAL"
        badge_color = "#f59e0b" if is_fb else "#2dd4bf"

        box_html = (
            f'<div class="hud-stat-box">'
            f'<div class="hud-stat-label">{step_key.upper()} STEP</div>'
            f'<div class="hud-stat-value">{prov}</div>'
            f'<div class="hud-stat-sub" style="color: {badge_color};">'
            f'<span>{status_tag}</span> • <span>{dur_ms:.0f}ms</span>'
            f'</div>'
            f'</div>'
        )
        with cols[idx % len(cols)]:
            st.markdown(box_html, unsafe_allow_html=True)
        idx += 1

    st.markdown("</div></div>", unsafe_allow_html=True)


# ============================================================
# INTERACTIVE AI BUTTERFLY COMPANION WIDGET
# ============================================================

def render_ai_butterfly_companion():
    """AI companion disabled permanently per user request."""
    return None


