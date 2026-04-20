#!/usr/bin/env python3
"""
Session detail page — view transcript, audio, and report for a single session.
"""

import json

import pandas as pd
import streamlit as st

from helpers import (
    awareness_badge,
    format_datetime,
    format_duration,
    get_audio_url,
    load_sessions,
    parse_report_json,
    parse_transcript_messages,
    research_badge,
)

st.set_page_config(
    page_title="Session Detail | Intervoo Diagnostics", page_icon="📋", layout="wide"
)

st.title("📋 Session Detail")

# ── Load data ────────────────────────────────────────────────────────────────

df, error = load_sessions()

if error:
    st.error(f"Database connection error: {error}")
    st.stop()

if df is None or df.empty:
    st.warning("No diagnostic sessions found.")
    st.stop()

# ── Session selector ─────────────────────────────────────────────────────────

params = st.query_params
preselected_id = params.get("session_id", None)

session_options = []
for _, r in df.iterrows():
    name = r["preferred_name"] or r["user_name"] or "Unknown"
    label = f"{name} — {format_datetime(r['started_at'])} ({r['session_status']})"
    session_options.append((label, r["session_id"]))

default_index = 0
if preselected_id:
    ids = [s[1] for s in session_options]
    if preselected_id in ids:
        default_index = ids.index(preselected_id)

selected_label = st.selectbox(
    "Select a session",
    options=[s[0] for s in session_options],
    index=default_index,
)
selected_id = next(s[1] for s in session_options if s[0] == selected_label)
row = df[df["session_id"] == selected_id].iloc[0]

# ── Student Info ─────────────────────────────────────────────────────────────

st.markdown("### Student Info")
info_cols = st.columns(4)
with info_cols[0]:
    st.write(f"**Name:** {row['preferred_name'] or row['user_name'] or '—'}")
    st.write(f"**Email:** {row['user_email'] or '—'}")
with info_cols[1]:
    st.write(f"**Phone:** {row['phone_number'] or '—'}")
    st.write(f"**Institution:** {row['institution'] or '—'}")
with info_cols[2]:
    st.write(f"**Degree:** {row['degree'] or '—'}")
    st.write(f"**Stream:** {row['stream'] or '—'}")
with info_cols[3]:
    st.write(f"**Year:** {row['year_of_study'] or '—'}")
    st.write(f"**English:** {row['english_level'] or '—'}")

# ── Session Info ─────────────────────────────────────────────────────────────

st.markdown("### Session Info")
sess_cols = st.columns(4)
with sess_cols[0]:
    st.write(f"**Status:** {row['session_status']}")
    st.write(f"**Room:** {row['room_name'] or '—'}")
with sess_cols[1]:
    st.write(f"**Started:** {format_datetime(row['started_at'])}")
    st.write(f"**Ended:** {format_datetime(row['ended_at'])}")
with sess_cols[2]:
    st.write(f"**Duration:** {format_duration(row['started_at'], row['ended_at'])}")
    st.write(f"**Egress ID:** {row.get('egress_id') or '—'}")
with sess_cols[3]:
    report_status = (
        row["report_status"] if pd.notna(row["report_status"]) else "No Report"
    )
    st.write(f"**Report:** {report_status}")
    if pd.notna(row["error_message"]):
        st.error(f"Error: {row['error_message']}")

# ── Audio player ─────────────────────────────────────────────────────────────

st.markdown("---")
st.markdown("### 🔊 Recording")

signed_url = get_audio_url(row)
if signed_url:
    st.audio(signed_url, format="audio/mp3")
else:
    st.info("No recording available for this session.")

# ── Transcript viewer ────────────────────────────────────────────────────────

st.markdown("---")
st.markdown("### 💬 Transcript")

transcript_data = row.get("transcript")
if transcript_data:
    transcript_json_str = (
        json.dumps(transcript_data, indent=2, ensure_ascii=False)
        if isinstance(transcript_data, dict)
        else str(transcript_data)
    )
    st.download_button(
        label="📄 Download Transcript JSON",
        data=transcript_json_str,
        file_name=f"{row['room_name'] or 'session'}_transcript.json",
        mime="application/json",
    )

messages = parse_transcript_messages(row["transcript"])
if not messages:
    st.info("No transcript available for this session.")
else:
    for msg in messages:
        role = msg.get("role", "unknown")
        text = msg.get("text", "")
        ts = msg.get("timestamp", "")
        if ts:
            try:
                from datetime import datetime

                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                ts_label = dt.strftime("%I:%M:%S %p")
            except (ValueError, AttributeError):
                ts_label = str(ts)
        else:
            ts_label = ""

        if role == "agent":
            st.chat_message("assistant").write(
                f"**Agent** <small>{ts_label}</small>  \n{text}",
                unsafe_allow_html=True,
            )
        else:
            st.chat_message("user").write(
                f"**Student** <small>{ts_label}</small>  \n{text}",
                unsafe_allow_html=True,
            )

# ── Report viewer ────────────────────────────────────────────────────────────

st.markdown("---")
st.markdown("### 📊 Report")

report = parse_report_json(row["report_json"])
if not report:
    st.info("No report available for this session.")
else:
    st.markdown("#### Your Job Goal")
    goal_cols = st.columns(3)
    with goal_cols[0]:
        st.markdown(f"**Dream Job:** {report.get('dream_job') or 'Not captured'}")
    with goal_cols[1]:
        st.markdown(f"**Target:** {report.get('aiming_for') or 'Not captured'}")
    with goal_cols[2]:
        st.markdown(f"**Backup:** {report.get('backup') or 'Not captured'}")

    if report.get("salary_expectation"):
        st.markdown(f"**Salary Expectation:** {report['salary_expectation']}")
    if report.get("reasoning"):
        st.info(f"**Why this goal fits:** {report['reasoning']}")

    companies = report.get("companies_mentioned") or []
    roles = report.get("roles_mentioned") or []
    if companies:
        st.markdown(f"**Companies mentioned:** {', '.join(companies)}")
    if roles:
        st.markdown(f"**Roles mentioned:** {', '.join(roles)}")

    st.markdown("#### Awareness Classification")
    aware_cols = st.columns(2)
    with aware_cols[0]:
        cat = report.get("job_awareness_category", "—")
        st.markdown(f"**Job Awareness:** {awareness_badge(cat)}")
    with aware_cols[1]:
        rcat = report.get("job_research_category") or "—"
        st.markdown(f"**Job Research:** {awareness_badge(rcat)}")

    breakdown = report.get("job_research_breakdown")
    if breakdown:
        st.markdown("#### Research Breakdown")
        bk_cols = st.columns(5)
        labels = {
            "skills_research": "Skills",
            "tools_and_role_clarity": "Role Clarity",
            "salary_clarity": "Salary",
            "jd_awareness": "JD Awareness",
            "company_clarity": "Company",
        }
        for i, (key, label) in enumerate(labels.items()):
            with bk_cols[i]:
                val = breakdown.get(key, "—")
                st.metric(label, research_badge(val))
