"""
Streamlit app — robust version.

Handles any video robustly:
- Pre-normalizes to 960p/4fps MP4 before processing
- Shows warnings for low-light / long-duration videos
- Gracefully handles empty videos and API failures
- CV-only fallback if Gemini is down

Run locally:
    export GEMINI_API_KEY="..."
    streamlit run app.py

Deploy to Streamlit Cloud:
    1. Push this folder to GitHub
    2. share.streamlit.io → New app → point at the repo
    3. Advanced → Secrets: GEMINI_API_KEY = "..."
    4. Deploy
"""

import json
import os
import tempfile
import time
from pathlib import Path

import streamlit as st

from stage0_preprocess import preprocess
from stage1_detect import run_detection
from stage2_gemini import analyze_video
from stage3_fuse import fuse
from stage4_store import store
from stage5_report import generate as generate_report


st.set_page_config(
    page_title="Jewelry Shop AI — Morning Digest",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

try:
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass

st.markdown("""
<style>
    .main .block-container { padding-top: 2rem; max-width: 1100px; }
    h1 { color: #1f4e78; font-size: 28px !important; }
    .stProgress > div > div > div { background-color: #1f4e78; }
    .event-high { border-left: 3px solid #a32d2d; padding: 8px 12px; margin: 8px 0; background: #fdf3f3; }
    .event-medium { border-left: 3px solid #9c5700; padding: 8px 12px; margin: 8px 0; background: #fff9ed; }
    .event-low { border-left: 3px solid #0f7a3a; padding: 8px 12px; margin: 8px 0; background: #f3faf4; }
</style>
""", unsafe_allow_html=True)

st.title("💎 Jewelry Shop AI")
st.caption("Upload a shop video → get tomorrow's morning digest today. YOLO + Gemini 2.5 Pro.")

with st.sidebar:
    st.header("Settings")
    shop_name = st.text_input("Shop name", "Saraf Jewellers (Andheri)")
    use_vlm = st.checkbox("Use Gemini VLM analysis", value=True,
                          help="Disable to test CV-only pipeline (no API calls)")
    st.markdown("---")
    st.markdown("### Works on")
    st.caption(
        "- Any MP4/MOV/AVI/MKV video\n"
        "- Portrait or landscape\n"
        "- 720p up to 4K (auto-downscaled)\n"
        "- Up to 10 min (auto-trimmed if longer)\n"
        "- CCTV, phone recordings, anything"
    )

uploaded = st.file_uploader(
    "Drop a shop video here",
    type=["mp4", "mov", "avi", "mkv"],
    help="Any format. Up to ~200MB."
)

if uploaded is None:
    st.info(
        "👆 Upload a video to begin. No footage? Record 2 minutes on your phone — "
        "mount it high to mimic a CCTV angle. The tool works on any video."
    )
    st.stop()

with tempfile.NamedTemporaryFile(delete=False, suffix=Path(uploaded.name).suffix) as f:
    f.write(uploaded.read())
    raw_video_path = f.name

st.video(uploaded)

if st.button("🚀 Run analysis", type="primary", use_container_width=True):
    output_dir = Path(tempfile.mkdtemp(prefix="digest_"))
    total_start = time.time()

    # Stage 0: Preprocess
    with st.status("Stage 0: Normalizing video...", expanded=False) as status:
        t0 = time.time()
        pre = preprocess(raw_video_path, output_dir)
        if not pre["ok"]:
            status.update(label="✗ Preprocessing failed", state="error")
            st.error("Could not process this video:\n\n" + "\n".join(pre["warnings"]))
            st.stop()
        status.update(
            label=f"✓ Stage 0: {pre['width']}x{pre['height']} @ {pre['fps']:.0f}fps, {pre['duration_sec']:.0f}s ({time.time() - t0:.1f}s)",
            state="complete",
        )

    for warning in pre["warnings"]:
        st.warning(warning)

    video_path = pre["path"]

    # Stage 1: Detection
    with st.status("Stage 1: Detecting and tracking people...", expanded=False) as status:
        t0 = time.time()
        try:
            tracks_data = run_detection(video_path, output_dir)
        except Exception as e:
            status.update(label="✗ Stage 1 failed", state="error")
            st.error(f"Detection failed: {e}")
            st.stop()
        num_tracks = len(tracks_data["tracks"])
        status.update(
            label=f"✓ Stage 1: {num_tracks} person{'s' if num_tracks != 1 else ''} found ({time.time() - t0:.1f}s)",
            state="complete",
        )

    if num_tracks == 0:
        st.warning(
            "No people detected. Pipeline is working — the footage just shows an empty shop. "
            "Try a clip with customer/staff activity."
        )
        st.stop()

    # Stage 2: VLM
    if use_vlm:
        with st.status("Stage 2: Gemini is watching...", expanded=False) as status:
            t0 = time.time()
            try:
                vlm_data = analyze_video(video_path, output_dir)
                status.update(
                    label=f"✓ Stage 2: {len(vlm_data.get('people', []))} people, {len(vlm_data.get('events', []))} events ({time.time() - t0:.1f}s)",
                    state="complete",
                )
            except Exception as e:
                status.update(label="⚠ Stage 2 failed — continuing CV-only", state="error")
                st.warning(
                    f"Gemini analysis failed: {e}. Continuing in CV-only mode — "
                    f"you'll still see person detection + unattended-event flags."
                )
                vlm_data = {"video_summary": "", "people": [], "events": []}
    else:
        vlm_data = {"video_summary": "VLM analysis skipped.", "people": [], "events": []}

    # Stage 3: Fuse
    with st.status("Stage 3: Fusing CV + VLM...", expanded=False) as status:
        t0 = time.time()
        fused = fuse(tracks_data, vlm_data)
        status.update(label=f"✓ Stage 3: Fused ({time.time() - t0:.1f}s)", state="complete")

    # Stage 4: Store
    with st.status("Stage 4: Storing events...", expanded=False) as status:
        store(fused, raw_video_path, output_dir / "events.db")
        status.update(label="✓ Stage 4: Stored", state="complete")

    # Results
    total_elapsed = time.time() - total_start
    st.success(f"🎉 Analysis complete in {total_elapsed:.0f}s")

    st.markdown("---")
    st.markdown(f"## Morning digest — {shop_name}")
    if fused.get("video_summary"):
        st.caption(fused["video_summary"])

    k = fused["kpis"]

    cols = st.columns(5)
    cols[0].metric("Customers", k["customers_identified"])
    cols[1].metric("Engaged", f"{k['engagement_rate_pct']}%")
    cols[2].metric("Staff active", f"{k['staff_active_time_pct']}%")
    cols[3].metric("Unattended", k["unattended_events"],
                   delta="flagged" if k["unattended_events"] >= 2 else None,
                   delta_color="inverse")
    cols[4].metric("Phone use", k["phone_use_incidents"],
                   delta=f"{int(k['phone_use_total_sec'])}s" if k['phone_use_total_sec'] > 0 else None,
                   delta_color="inverse")

    col1, col2 = st.columns(2)
    with col1:
        if k.get("top_performer"):
            st.success(f"**🌟 Top performer:** {k['top_performer']}")
    with col2:
        if k.get("needs_coaching"):
            st.warning(f"**⚠️ Needs coaching:** {k['needs_coaching']}")

    st.markdown("### Flagged events")
    if not fused["events"]:
        st.info("No events flagged. Either staff is doing great, or there's nothing noteworthy.")
    else:
        for e in fused["events"]:
            label = {
                "unattended_customer": "Customer was unattended",
                "staff_on_phone": "Staff on personal phone",
                "good_engagement": "Good staff engagement",
                "missed_opportunity": "Missed opportunity",
            }.get(e["event_type"], e["event_type"])
            duration = int(e["end_sec"] - e["start_sec"])
            st.markdown(
                f"""<div class="event-{e['severity']}">
                <strong>{label}</strong>
                <span style="color:#6b6b6b">· {int(e['start_sec']//60)}:{int(e['start_sec']%60):02d}–{int(e['end_sec']//60)}:{int(e['end_sec']%60):02d} · {duration}s · {e['severity']}</span><br>
                {e['description']}
                </div>""",
                unsafe_allow_html=True,
            )

    if fused["people"]:
        st.markdown("### Everyone we saw")
        import pandas as pd
        rows = []
        for p in fused["people"]:
            activities = ", ".join(a["label"] for a in p.get("activities", []))
            rows.append({
                "Role": p["role"],
                "Description": p["person_description"],
                "First seen": f"{int(p['first_seen_sec']//60)}:{int(p['first_seen_sec']%60):02d}",
                "Last seen": f"{int(p['last_seen_sec']//60)}:{int(p['last_seen_sec']%60):02d}",
                "Activities": activities,
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("### Downloads")
    report_path = generate_report(fused, output_dir, shop_name=shop_name)
    with open(report_path) as f:
        html_content = f.read()
    col1, col2, col3 = st.columns(3)
    col1.download_button("📄 HTML report", html_content, "morning_digest.html", "text/html")
    col2.download_button("📊 Raw JSON", json.dumps(fused, indent=2), "analysis.json", "application/json")
    if (output_dir / "events.db").exists():
        with open(output_dir / "events.db", "rb") as f:
            col3.download_button("💾 SQLite DB", f.read(), "events.db", "application/x-sqlite3")

    st.balloons()


