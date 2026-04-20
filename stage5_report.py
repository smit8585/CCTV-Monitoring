"""
Stage 5: HTML report generator — the "morning digest" demo output

This is the artifact you screenshot for client demos. Designed to look like
what the production WhatsApp message would reference (the owner taps a link
to see this full report).

Self-contained HTML with inline CSS. No network calls, no dependencies.
"""

from __future__ import annotations

from pathlib import Path
from datetime import datetime

from jinja2 import Template


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Shop Intelligence Report — {{ shop_name }}</title>
<style>
  :root {
    --bg: #fafaf7; --card: #ffffff; --text: #1a1a1a; --muted: #6b6b6b;
    --border: #e5e5e0; --accent: #1f4e78;
    --good: #0f7a3a; --warn: #9c5700; --bad: #a32d2d;
    --chip-bg: #f1efe8;
  }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: var(--bg); color: var(--text);
    margin: 0; padding: 24px 16px 48px; line-height: 1.5;
  }
  .wrap { max-width: 820px; margin: 0 auto; }
  header { padding: 16px 0 24px; border-bottom: 1px solid var(--border); margin-bottom: 24px; }
  header h1 { margin: 0 0 4px; font-size: 22px; font-weight: 600; color: var(--accent); }
  header .sub { color: var(--muted); font-size: 14px; }
  header .when { color: var(--muted); font-size: 13px; margin-top: 8px; }

  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px; margin-bottom: 16px;
  }
  .card h2 { font-size: 16px; margin: 0 0 12px; font-weight: 600; }

  .kpi-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 12px; margin-bottom: 16px;
  }
  .kpi {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 10px; padding: 14px 16px;
  }
  .kpi .label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .kpi .value { font-size: 26px; font-weight: 600; margin-top: 4px; }
  .kpi .value.warn { color: var(--warn); }
  .kpi .value.bad { color: var(--bad); }
  .kpi .value.good { color: var(--good); }
  .kpi .hint { font-size: 12px; color: var(--muted); margin-top: 2px; }

  .summary {
    background: #f5f5f0; border-left: 3px solid var(--accent);
    padding: 12px 16px; border-radius: 4px;
    margin-bottom: 16px; font-size: 14px; color: #333;
  }

  .event-list { list-style: none; padding: 0; margin: 0; }
  .event {
    padding: 12px 0; border-bottom: 1px solid var(--border);
    display: flex; gap: 12px; align-items: flex-start;
  }
  .event:last-child { border-bottom: none; }
  .event-badge {
    flex-shrink: 0; font-size: 11px; font-weight: 600;
    padding: 3px 8px; border-radius: 4px;
    text-transform: uppercase; letter-spacing: 0.03em;
  }
  .event-badge.high { background: #fce4e4; color: var(--bad); }
  .event-badge.medium { background: #fff1d6; color: var(--warn); }
  .event-badge.low { background: #e4f1e4; color: var(--good); }
  .event-body { flex: 1; }
  .event-title { font-weight: 500; font-size: 14px; }
  .event-time { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .event-desc { font-size: 13px; color: #444; margin-top: 4px; }

  .chip {
    display: inline-block; background: var(--chip-bg); color: var(--text);
    padding: 3px 8px; border-radius: 4px; font-size: 12px;
    margin-right: 4px; margin-bottom: 4px;
  }
  .chip.staff { background: #e6f1fb; color: #0c447c; }
  .chip.customer { background: #fbeaf0; color: #72243e; }
  .chip.unknown { background: var(--chip-bg); color: var(--muted); }

  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); }
  th { font-weight: 500; color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }
  td.role-staff { color: #0c447c; font-weight: 500; }
  td.role-customer { color: #72243e; }

  .timeline { position: relative; padding: 12px 0; }
  .timeline-bar { position: relative; height: 8px; background: var(--chip-bg); border-radius: 4px; }
  .timeline-event { position: absolute; top: 0; height: 8px; border-radius: 4px; }
  .timeline-event.high { background: var(--bad); opacity: 0.9; }
  .timeline-event.medium { background: var(--warn); opacity: 0.8; }
  .timeline-event.low { background: var(--good); opacity: 0.7; }
  .timeline-labels { display: flex; justify-content: space-between; margin-top: 6px; font-size: 11px; color: var(--muted); }

  footer { margin-top: 32px; color: var(--muted); font-size: 12px; text-align: center; }
  .watermark {
    background: #fff8dc; border: 1px dashed #d4a832;
    padding: 10px 14px; border-radius: 6px;
    font-size: 12px; color: #8a6d1f; margin-bottom: 16px;
  }
</style>
</head>
<body>
<div class="wrap">

<header>
  <h1>Morning Digest — {{ shop_name }}</h1>
  <div class="sub">{{ kpis.customers_identified }} customers, {{ kpis.staff_identified }} staff, {{ video_duration_min }} minutes of footage</div>
  <div class="when">Generated {{ generated_at }}</div>
</header>

<div class="watermark">
  PROTOTYPE MODE — generated from a single test video, not live shop footage. In production this arrives as a WhatsApp message every morning at 9am IST.
</div>

<div class="summary">
  <strong>What happened:</strong> {{ video_summary }}
</div>

<h2 style="font-size: 14px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; margin: 24px 0 12px;">Key metrics</h2>
<div class="kpi-grid">
  <div class="kpi">
    <div class="label">Customers</div>
    <div class="value">{{ kpis.customers_identified }}</div>
    <div class="hint">identified in footage</div>
  </div>
  <div class="kpi">
    <div class="label">Engaged</div>
    <div class="value {{ engagement_class }}">{{ kpis.engagement_rate_pct }}%</div>
    <div class="hint">received staff attention</div>
  </div>
  <div class="kpi">
    <div class="label">Staff active</div>
    <div class="value {{ active_class }}">{{ kpis.staff_active_time_pct }}%</div>
    <div class="hint">of floor time engaging customers</div>
  </div>
  <div class="kpi">
    <div class="label">Unattended</div>
    <div class="value {{ unattended_class }}">{{ kpis.unattended_events }}</div>
    <div class="hint">events flagged</div>
  </div>
  <div class="kpi">
    <div class="label">Phone use</div>
    <div class="value {{ phone_class }}">{{ kpis.phone_use_incidents }}</div>
    <div class="hint">incidents · {{ kpis.phone_use_total_sec|int }}s total</div>
  </div>
</div>

{% if kpis.top_performer or kpis.needs_coaching %}
<div class="card">
  <h2>Staff spotlight</h2>
  {% if kpis.top_performer %}
  <div style="margin-bottom: 8px;">
    <span class="chip" style="background:#e4f1e4; color: var(--good);">Top performer</span>
    <span style="font-size: 14px;">{{ kpis.top_performer }}</span>
  </div>
  {% endif %}
  {% if kpis.needs_coaching %}
  <div>
    <span class="chip" style="background:#fff1d6; color: var(--warn);">Needs coaching</span>
    <span style="font-size: 14px;">{{ kpis.needs_coaching }}</span>
  </div>
  {% endif %}
</div>
{% endif %}

{% if events %}
<div class="card">
  <h2>Flagged events ({{ events|length }})</h2>
  <ul class="event-list">
    {% for e in events %}
    <li class="event">
      <div class="event-badge {{ e.severity }}">{{ e.severity }}</div>
      <div class="event-body">
        <div class="event-title">{{ event_type_label(e.event_type) }}</div>
        <div class="event-time">{{ fmt_time(e.start_sec) }} → {{ fmt_time(e.end_sec) }} · {{ (e.end_sec - e.start_sec)|int }}s · source: {{ e.source }}{% if e.track_id is not none %} · tracked ID {{ e.track_id }}{% endif %}</div>
        <div class="event-desc">{{ e.description }}</div>
      </div>
    </li>
    {% endfor %}
  </ul>
</div>
{% endif %}

{% if people %}
<div class="card">
  <h2>Everyone we saw</h2>
  <table>
    <thead><tr><th>Role</th><th>Description</th><th>On camera</th><th>Activities</th></tr></thead>
    <tbody>
    {% for p in people %}
    <tr>
      <td class="role-{{ p.role }}">{{ p.role }}</td>
      <td>{{ p.person_description }}</td>
      <td style="white-space: nowrap; color: var(--muted); font-size: 12px;">{{ fmt_time(p.first_seen_sec) }}–{{ fmt_time(p.last_seen_sec) }}</td>
      <td>
        {% for a in p.activities %}<span class="chip">{{ a.label }}</span>{% endfor %}
      </td>
    </tr>
    {% endfor %}
    </tbody>
  </table>
</div>
{% endif %}

{% if timeline_events %}
<div class="card">
  <h2>Event timeline</h2>
  <div class="timeline">
    <div class="timeline-bar">
      {% for te in timeline_events %}
      <div class="timeline-event {{ te.severity }}"
           style="left: {{ te.left_pct }}%; width: {{ te.width_pct }}%;"
           title="{{ te.title }}"></div>
      {% endfor %}
    </div>
    <div class="timeline-labels">
      <span>0:00</span>
      <span>{{ video_duration_str }}</span>
    </div>
  </div>
  <div style="font-size: 12px; color: var(--muted); margin-top: 12px;">
    Red = high severity · Amber = medium · Green = positive event
  </div>
</div>
{% endif %}

<div class="card">
  <h2>What this data enables</h2>
  <p style="font-size: 13px; color: #444; margin: 0 0 8px;">
    In production, this prototype becomes three shipped features:
  </p>
  <ol style="font-size: 13px; color: #444; margin: 0; padding-left: 20px;">
    <li><strong>Unattended customer alert</strong> — WhatsApp alerts when customers wait too long</li>
    <li><strong>Staff activity classifier</strong> — daily leaderboard of who's actively engaging customers</li>
    <li><strong>Daily digest</strong> — this report, delivered via WhatsApp every morning</li>
  </ol>
</div>

<footer>
  Open-source pipeline: YOLOv8 + ByteTrack + Qwen2.5-VL-7B (local) + custom fusion.<br>
  {{ num_tracks }} distinct persons tracked by CV · {{ people|length }} identified by VLM · {{ events|length }} events flagged
</footer>

</div>
</body>
</html>
"""

EVENT_LABELS = {
    "unattended_customer": "Customer was unattended",
    "staff_on_phone": "Staff on personal phone",
    "good_engagement": "Good staff engagement",
    "missed_opportunity": "Missed opportunity (customer left un-engaged)",
}


def fmt_time(sec):
    m, s = int(sec) // 60, int(sec) % 60
    return f"{m}:{s:02d}"


def event_type_label(etype):
    return EVENT_LABELS.get(etype, etype.replace("_", " ").title())


def _severity_class(count, warn_at, bad_at):
    if count >= bad_at: return "bad"
    if count >= warn_at: return "warn"
    return "good"


def _pct_class(pct, good_above, bad_below):
    if pct >= good_above: return "good"
    if pct < bad_below: return "bad"
    return "warn"


def generate(fused: dict, output_dir: Path, shop_name: str = "Test Shop") -> Path:
    print(f"\n[Stage 5] Generating HTML report...")

    kpis = fused["kpis"]
    duration = kpis["video_duration_sec"]

    timeline_events = []
    for e in fused["events"]:
        if duration <= 0:
            continue
        left = (e["start_sec"] / duration) * 100
        width = max(0.5, ((e["end_sec"] - e["start_sec"]) / duration) * 100)
        timeline_events.append({
            "severity": "high" if e.get("event_type") == "good_engagement" else e["severity"],
            "left_pct": round(left, 2),
            "width_pct": round(width, 2),
            "title": e["description"],
        })

    html = Template(TEMPLATE).render(
        shop_name=shop_name,
        generated_at=datetime.now().strftime("%B %d, %Y · %I:%M %p"),
        video_summary=fused["video_summary"],
        video_duration_min=round(duration / 60, 1),
        video_duration_str=fmt_time(duration),
        kpis=kpis,
        people=fused["people"],
        events=fused["events"],
        timeline_events=timeline_events,
        num_tracks=len(fused["tracks_summary"]),
        engagement_class=_pct_class(kpis["engagement_rate_pct"], 70, 40),
        active_class=_pct_class(kpis["staff_active_time_pct"], 60, 30),
        unattended_class=_severity_class(kpis["unattended_events"], 1, 3),
        phone_class=_severity_class(kpis["phone_use_incidents"], 1, 3),
        fmt_time=fmt_time,
        event_type_label=event_type_label,
    )

    out_path = output_dir / "report.html"
    out_path.write_text(html, encoding="utf-8")

    print(f"[Stage 5] Done. Open {out_path} in a browser.")
    return out_path
