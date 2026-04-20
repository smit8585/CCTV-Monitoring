# Jewelry Shop AI — 1-Day Build (Robust)

Drag-drop web app that analyzes shop footage and produces a "morning digest" report. Works on **any** video you throw at it: any format, any resolution, any length up to 10 min.

**Stack:** Gemini 2.5 Pro API + Gemini 3 Flash (fallback) + YOLOv8 + ByteTrack + Streamlit. Runs on your laptop. Deploys free to Streamlit Cloud.

## Quick start

```bash
# 1. Install ffmpeg (one-time)
# Mac:     brew install ffmpeg
# Ubuntu:  sudo apt install ffmpeg
# Windows: https://ffmpeg.org/download.html

# 2. Get a Gemini API key (free tier: 50 Pro requests/day)
#    https://aistudio.google.com/apikey
export GEMINI_API_KEY="your-key"

# 3. Install Python deps
pip install -r requirements.txt

# 4. Run
streamlit run app.py
```

Browser opens to http://localhost:8501. Drop any MP4/MOV/AVI/MKV. Click "Run analysis".

## Deploy publicly

```bash
# Push this folder to GitHub
git init && git add . && git commit -m "initial"
# ... push to a public repo ...
```

Then at https://share.streamlit.io → New app → point at repo → Advanced → Secrets: `GEMINI_API_KEY = "..."` → Deploy.

Also create a `packages.txt` with just `ffmpeg` in your repo (Streamlit Cloud needs this).

You get a free public URL like `https://your-app.streamlit.app`.

## Cost

- Streamlit Cloud: free
- Gemini free tier: 50 Pro requests/day (enough for demo testing)
- Gemini paid: ~₹6 per 3-min video (you won't need it for the demo phase)

**Total budget needed: under ₹500.**

## How it's robust

Unlike the minimal version, this handles:

| Failure mode | Handled by |
|---|---|
| Wrong codec / H.265 / MOV | `stage0_preprocess.py` — transcodes to H.264 MP4 |
| Portrait phone video | `stage0_preprocess.py` — auto-orients |
| 4K or oversized file | `stage0_preprocess.py` — downscales to 960p |
| Video over 10 minutes | `stage0_preprocess.py` — auto-trims with warning |
| Very low light | `stage0_preprocess.py` — detects and warns |
| Gemini returns malformed JSON | `stage2_gemini.py` — retries with backoff |
| Gemini rate-limits | `stage2_gemini.py` — falls back to Gemini 3 Flash |
| Long video | `stage2_gemini.py` — auto-chunks into 2-min segments |
| No people detected | UI shows "no activity" state instead of crashing |
| Gemini API down entirely | Falls back to CV-only mode (still shows unattended events) |

## Files

- `app.py` — Streamlit UI
- `stage0_preprocess.py` — video normalization (NEW: robustness layer)
- `stage1_detect.py` — YOLOv8 + ByteTrack person detection/tracking
- `stage2_gemini.py` — Gemini video analysis (hardened with retries + fallback)
- `stage3_fuse.py` — combines CV and VLM signals, computes KPIs
- `stage4_store.py` — SQLite event storage
- `stage5_report.py` — HTML report generator
- `demo_report.py` — generates sample report with mock data (preview)
- `PLAYBOOK.md` — hour-by-hour build guide

## What this doesn't do yet

- Live RTSP from real CCTV (batch on MP4 only)
- WhatsApp delivery (browser download only)
- Multi-store tenancy (single-shop focus)
- Real-time processing (batch)

All of these are 2-4 weeks of work after a paying pilot.
