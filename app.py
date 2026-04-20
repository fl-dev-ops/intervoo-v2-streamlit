#!/usr/bin/env python3
"""
Intervoo Diagnostics — browse sessions, transcripts, and reports.

Usage:
    streamlit run app.py
"""

import pandas as pd
import streamlit as st

from helpers import (
    format_datetime,
    format_duration,
    get_audio_url,
    load_sessions,
    transcript_text,
)

st.set_page_config(
    page_title="Intervoo Diagnostics", page_icon="🩺", layout="wide"
)

st.title("🩺 Intervoo Diagnostics Browser")
st.markdown("Browse diagnostic sessions, transcripts, and evaluation reports.")

st.sidebar.header("🔄 Data")
if st.sidebar.button("Refresh Data"):
    st.cache_data.clear()
    st.rerun()

df, error = load_sessions()

if error:
    st.error(f"Database connection error: {error}")
    st.info("Make sure the DATABASE_URL environment variable is set correctly.")
    st.stop()

if df is None or df.empty:
    st.warning("No diagnostic sessions found in the database.")
    st.stop()

# ── Sidebar filters ─────────────────────────────────────────────────────────

st.sidebar.header("🔍 Filters")

session_statuses = ["All"] + sorted(
    [s for s in df["session_status"].unique().tolist() if s]
)
selected_status = st.sidebar.selectbox("Session Status", session_statuses)

report_statuses = ["All", "No Report", "PENDING", "PROCESSING", "READY", "FAILED"]
selected_report_status = st.sidebar.selectbox("Report Status", report_statuses)

user_search = st.sidebar.text_input("Search User (name/email)", "")

institutions = ["All"] + sorted(
    [i for i in df["institution"].dropna().unique().tolist() if i]
)
selected_institution = st.sidebar.selectbox("Institution", institutions)

# Apply filters
filtered_df = df.copy()
if selected_status != "All":
    filtered_df = filtered_df[filtered_df["session_status"] == selected_status]

if selected_report_status == "No Report":
    filtered_df = filtered_df[filtered_df["report_id"].isna()]
elif selected_report_status != "All":
    filtered_df = filtered_df[filtered_df["report_status"] == selected_report_status]

if user_search:
    mask = (
        filtered_df["user_name"].str.contains(user_search, case=False, na=False)
        | filtered_df["user_email"].str.contains(user_search, case=False, na=False)
        | filtered_df["preferred_name"].str.contains(user_search, case=False, na=False)
    )
    filtered_df = filtered_df[mask]

if selected_institution != "All":
    filtered_df = filtered_df[filtered_df["institution"] == selected_institution]

st.sidebar.markdown("---")
st.sidebar.markdown(f"**Total Sessions:** {len(df)}")
st.sidebar.markdown(f"**Filtered:** {len(filtered_df)}")

# ── Stats cards ──────────────────────────────────────────────────────────────

st.markdown("---")

total = len(filtered_df)
started = len(filtered_df[filtered_df["session_status"] == "STARTED"])
completed = len(filtered_df[filtered_df["session_status"] == "COMPLETED"])
reports_ready = len(filtered_df[filtered_df["report_status"] == "READY"])

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Total Sessions", f"{total:,}")
with col2:
    st.metric("In Progress", f"{started:,}")
with col3:
    st.metric("Completed", f"{completed:,}")
with col4:
    st.metric("Reports Ready", f"{reports_ready:,}")

st.markdown("---")

# ── Sessions table ───────────────────────────────────────────────────────────

if filtered_df.empty:
    st.warning("No sessions match the selected filters.")
else:
    display_df = filtered_df.copy()
    display_df["date"] = display_df["started_at"].apply(format_datetime)
    display_df["duration"] = display_df.apply(
        lambda r: format_duration(r["started_at"], r["ended_at"]), axis=1
    )
    display_df["student"] = display_df.apply(
        lambda r: r["preferred_name"] or r["user_name"] or "—", axis=1
    )
    display_df["audio_url"] = display_df.apply(get_audio_url, axis=1)
    display_df["session_report"] = display_df["report_status"].fillna("No Report")
    display_df["transcript_text"] = display_df["transcript"].apply(transcript_text)

    table_cols = [
        "date",
        "student",
        "institution",
        "stream",
        "year_of_study",
        "session_status",
        "duration",
        "audio_url",
        "transcript_text",
        "session_report",
    ]
    table_names = {
        "date": "Date",
        "student": "Student",
        "institution": "Institution",
        "stream": "Stream",
        "year_of_study": "Year",
        "session_status": "Session",
        "duration": "Duration",
        "audio_url": "Audio",
        "transcript_text": "Transcript",
        "session_report": "Report",
    }

    column_config = {
        "Audio": st.column_config.LinkColumn(
            "Audio",
            display_text="Open audio",
            help="Pre-signed audio URL cached for 6 days",
        ),
        "Transcript": st.column_config.TextColumn(
            "Transcript",
            width="large",
            help="Full conversation transcript",
        ),
    }

    st.dataframe(
        display_df[table_cols].rename(columns=table_names),
        column_config=column_config,
        hide_index=True,
        use_container_width=True,
    )

    # ── Bulk download ─────────────────────────────────────────────────────────

    st.markdown("---")
    st.subheader("📥 Bulk Export")

    export_cols = [
        "session_id",
        "session_status",
        "room_name",
        "started_at",
        "ended_at",
        "user_name",
        "user_email",
        "phone_number",
        "preferred_name",
        "institution",
        "degree",
        "stream",
        "year_of_study",
        "video_url",
        "report_status",
    ]
    export_df = filtered_df[export_cols].copy()
    csv_data = export_df.to_csv(index=False)
    st.download_button(
        label="📊 Download CSV",
        data=csv_data,
        file_name="intervoo_diagnostics.csv",
        mime="text/csv",
    )

# Footer
st.markdown("---")
st.caption(
    "Data is cached for 1 hour. Click 'Refresh Data' in the sidebar to fetch latest records."
)
