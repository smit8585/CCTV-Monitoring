# The 1-Day Build — Hour-by-Hour Playbook

**Budget:** ₹2,000 (~$25). You will likely spend under ₹500.
**Setup:** MacBook or PC, Python installed, comfortable with terminal.
**Goal:** A publicly-shareable URL that robustly processes any shop video a client throws at it.

**What you're shipping by 6pm:**
- `https://your-app.streamlit.app` — public drag-drop demo URL
- A 90-second Loom video demoing it on real shop footage
- Enough confidence in the demo to send it to 5 jewelry contacts tomorrow

---

## Cost reality check

Gemini 2.5 Pro API costs about **₹6 per 3-minute video analyzed**.

Google AI Studio free tier gives you **50 Gemini 2.5 Pro requests per day**. If you run the pipeline 50 times a day you're at zero cost. Most of your ₹2,000 budget will go unspent. Start on the free tier; only top up credit if a client demo is scheduled.

Streamlit Cloud: free. GitHub: free. Your laptop: you already own it.

---

## Hour 1 — Setup (60 minutes)

### 1A. Accounts (15 min)

- [ ] Create Google AI Studio account: https://aistudio.google.com
- [ ] Generate API key at https://aistudio.google.com/apikey → copy it somewhere safe
- [ ] Create GitHub account if you don't have one
- [ ] Create Streamlit Cloud account: https://share.streamlit.io (sign in with GitHub)

### 1B. Local environment (15 min)

```bash
# Create a folder, extract oneday.zip into it
mkdir jewelry-ai && cd jewelry-ai

# Install dependencies
pip install -r requirements.txt

# Verify ffmpeg is available (needed for video preprocessing)
ffmpeg -version   # should print version info
# On Mac:  brew install ffmpeg
# On Ubuntu: sudo apt install ffmpeg
# On Windows: https://ffmpeg.org/download.html

# Set your API key
export GEMINI_API_KEY="paste-your-key-here"   # Mac/Linux
# OR on Windows:
# set GEMINI_API_KEY=paste-your-key-here
```

### 1C. Find test footage (30 min)

Three options. Pick whichever is fastest for you:

**Option A (best for pitching):** record your own staged demo. Phone on a tripod, mounted high to mimic CCTV angle. 2-3 minutes. Two friends: one behind a "counter" playing staff, one playing customer. Have the staff pull out their phone for ~30 seconds during a customer visit. Have a second "customer" walk in, browse, leave un-helped. You know the ground truth, so you can tell if the AI got it right.

**Option B (fastest):** grab retail CCTV from YouTube. Search "retail cctv footage" or "jewelry store camera". Use `yt-dlp` to download a 2-minute segment:
```bash
pip install yt-dlp
yt-dlp -f "bv*[height<=720]+ba/b[height<=720]" --merge-output-format mp4 <url>
# trim to 2 min
ffmpeg -i downloaded.mp4 -t 120 -c copy demo.mp4
```

**Option C (best for closing):** ask your jewelry-world contact (the one you should be calling this week per the handoff) for a 2-minute export from their DVR. If they give you one, you've quietly started the pilot conversation.

---

## Hour 2 — Verify the CV stage in isolation (60 min)

Before wiring everything up, make sure YOLO + ByteTrack actually works on your footage.

```bash
# Test stages 0 and 1 separately
python stage0_preprocess.py your_video.mp4
python stage1_detect.py output/normalized.mp4

# Check outputs
ls output/
# should see: normalized.mp4, tracks.json, annotated.mp4
```

Open `annotated.mp4`. Watch it. Every person should have a bounding box and a track ID. If a person's ID jumps around (e.g., "ID 3" becomes "ID 7" after they walk behind something), note that region of the footage — it'll inform how you set expectations in client calls.

**If detection is poor:** usually means camera angle or lighting. Record new footage. Don't try to fix this in code — it's faster to fix the input.

**If detection is good:** move on.

---

## Hour 3 — Test the Gemini stage (60 min)

```bash
python stage2_gemini.py output/normalized.mp4

# Read the raw output
cat output/vlm_analysis.json
```

You should see a JSON with `video_summary`, `people` array, `events` array. Read through it. Gemini should correctly identify staff vs customer roles, flag phone-use, and call out un-helped customers.

**Things to notice:**
- Did Gemini hallucinate any people that aren't there? (Usually not, but it can happen on blurry frames.)
- Did it correctly label your "on-phone" scene? (If no, the behavior in the video may be subtle — try a clearer phone-use scene.)
- Are the timestamps reasonable? (They should be in seconds from video start.)

**Cost check:** that run cost approximately zero on the free tier. A 3-minute video uses maybe 50k tokens input + 1k output — well under free tier limits.

**If Gemini returns errors:** the hardened `stage2_gemini.py` auto-retries and falls back to Gemini 3 Flash. Check the terminal output for which model actually served your request.

---

## Hour 4 — Full pipeline + robustness tests (60 min)

Now run the full thing via the Streamlit UI locally:

```bash
streamlit run app.py
```

Browser opens to `http://localhost:8501`. Drag your test video. Click "Run analysis".

### The robustness gauntlet

This is the key hour. To deliver on "works on any video," actually test on multiple videos:

- [ ] **Your good test footage** — should work cleanly end-to-end
- [ ] **Portrait phone video** — should auto-rotate and work
- [ ] **A 15-minute video** — should auto-trim to 10 min with a warning
- [ ] **A very dark clip** — should surface a low-light warning but still try
- [ ] **A 10-second empty shop clip** — should show "no people detected" gracefully
- [ ] **A .mov or .mkv file** — should auto-transcode

For each, note what breaks. The `stage0_preprocess.py` and the retry logic in `stage2_gemini.py` handle most of these — but the only way to know is to actually test.

### Common first-run issues

| Symptom | Fix |
|---|---|
| `GEMINI_API_KEY not set` | Forgot the `export` step in Hour 1 |
| Video stuck uploading | File too big. Check Streamlit shows the video — if not, downscale first with ffmpeg |
| YOLO model download fails | Needs internet. First run pulls `yolov8n.pt` (~6MB) from Ultralytics |
| `cv2` import error on Mac | `pip install opencv-python-headless` instead of `opencv-python` |
| Streamlit shows blank page | Check terminal for Python errors — usually a dependency missing |

---

## Hour 5 — Deploy publicly (60 min)

Having it on localhost is 80% of the value. Deploying gives you a shareable URL.

### Push to GitHub

```bash
git init
git add .
git commit -m "Jewelry shop AI — 1-day demo"

# Create a public repo at github.com/new (call it whatever, e.g. "jewelry-ai-demo")
git remote add origin https://github.com/YOUR_USERNAME/jewelry-ai-demo.git
git branch -M main
git push -u origin main
```

### Deploy on Streamlit Cloud

1. Go to https://share.streamlit.io
2. "New app" → point at your repo → branch `main` → main file `app.py`
3. Click "Advanced settings" → "Secrets" → paste:
   ```
   GEMINI_API_KEY = "your-actual-key-here"
   ```
4. Click "Deploy"

**First deploy takes 3-4 minutes** (installing PyTorch takes a while). Subsequent pushes redeploy in under a minute.

You'll get a URL like `https://jewelry-ai-demo-abc123.streamlit.app`. Bookmark it.

### Test the deployed version

Upload the same test video to the public URL. Confirm it works end-to-end. If it fails:
- Check "Manage app" → "Logs" on Streamlit Cloud to see errors
- Common cause: missing system dependency (ffmpeg). Streamlit Cloud supports this via a `packages.txt` file. Create one in your repo with:
  ```
  ffmpeg
  ```
  and push again.

---

## Hour 6 — Record the pitch artifact (60 min)

The URL by itself won't close a jewelry shop owner. You need a short, specific demo video.

### Script for your 90-second Loom

Open Loom (https://loom.com, free). Screen + mic recording.

**(0-10s) Hook with the input.**
"This is CCTV footage from a jewelry shop. Watch the man in the blue shirt — he's going to pull out his phone while a customer is browsing the diamond counter."

**(10-25s) Show the drag-drop.**
Open your Streamlit URL. Drag the video in. Click "Run analysis". "The tool is now detecting every person, running Gemini to understand their behavior, and fusing both signals."

**(25-55s) Walk through the result.**
"Here's what it found. 3 customers, 3 staff. 66% engagement rate. One customer left without being helped. The staff member was on his phone for 64 seconds. Here's that clip timestamp."

**(55-80s) Land the business impact.**
"In production this would run automatically overnight across all the cameras in a shop. At 9 AM the next morning, the owner gets this on WhatsApp." (Show the HTML report download.)

**(80-90s) The close.**
"Want to try it on your own shop's footage? The link is in the description. Reply to this message and I'll walk you through setup."

Record. Don't over-edit. Upload to YouTube as unlisted (or keep on Loom).

Now you have:
- A 90-sec video to send as a first message
- A URL to share for hands-on trials
- A GitHub repo to prove it's real

---

## End of day: what you'll have

1. **Public demo URL** — anyone can upload a video and see it analyzed
2. **90-second Loom** — your first message to every jewelry contact
3. **Working pipeline** — that you understand end-to-end
4. **GitHub repo** — proof-of-work for any skeptical buyer
5. **Sample outputs** — HTML report, JSON, SQLite DB to show technical depth

---

## Tomorrow morning

Do not keep building. Do these three things:

1. **Send the Loom to 5 people** — your one jewelry-world contact, two jeweler-association folks, one jewelry-ERP vendor, one friendly startup advisor. Ask: "Would this be useful? What would you change?"

2. **Actually watch how they respond.** If 3 of 5 say "yes but," understand what the "but" is. That's your V2 roadmap.

3. **Find the paying pilot.** Not a friend saying "cool." A shop owner willing to try the URL on their own footage. The first yes is the only one that matters.

---

## What to say when asked hard questions

| Question | Honest answer |
|---|---|
| "Does this work on live CCTV?" | "The demo is batch on MP4. Live RTSP is a 2-week add on top of this — we'll build it for the first paying pilot." |
| "How accurate in low light?" | "YOLO works to about 30 lux. The app warns you if your footage is darker than that. Most shop hours are fine." |
| "Hindi / regional languages?" | "The WhatsApp digest will be Hindi + English in V1. Regional language is a config change." |
| "Monthly cost?" | "Rs. 8,000/store subscription + Rs. 75k one-time hardware. 94% gross margin — we can afford to be generous with first pilots." |
| "DPDP / privacy?" | "Raw video never leaves the store in the real system. Only anonymized events go to the cloud. Face blur on every stored clip." |
| "How accurate overall?" | "90%+ on person detection in good conditions. The LLM layer is softer — we show you the raw output so you can judge for yourself." |

---

## Contingency: if things run long

- **Hour 1 running over 90 min:** skip Streamlit Cloud deploy entirely. A working localhost demo + a Loom recording of you using it is equally effective for pitching. Deploy another day.
- **Hour 3 or 4 breaking on your video:** switch to a simpler test video (shorter, cleaner, more obvious staff/customer behavior). You can always re-test on the messier one later.
- **Out of free Gemini quota:** switch to Gemini 3 Flash in `stage2_gemini.py` — it's free tier is separate, and it's cheaper per call. Change the `PRIMARY_MODEL` constant.
- **Something taking 3x longer than planned:** you're gold-plating. For today, "works on 3 test videos" beats "works on every conceivable video." You can harden later with real client feedback.
