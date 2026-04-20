import json
import logging
import os
from datetime import datetime, timezone

import boto3
import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://neondb_owner:npg_1ylG7YaQxUKM@ep-tiny-art-a166y101-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
)

S3_BUCKET = os.getenv("AWS_S3_BUCKET", "pre-screen-sessions")
S3_BASE_PREFIX = os.getenv("S3_BASE_PREFIX", "agents")
AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")

logging.getLogger("streamlit.runtime.scriptrunner_utils.script_run_context").setLevel(
    logging.ERROR
)

SESSION_QUERY = """
    SELECT
        s.id AS session_id,
        s.status AS session_status,
        s."roomName" AS room_name,
        s."egressId" AS egress_id,
        s."videoUrl" AS video_url,
        s."startedAt" AS started_at,
        s."endedAt" AS ended_at,
        s.transcript,
        s."sessionMetadata" AS session_metadata,
        u.id AS user_id,
        u.name AS user_name,
        u.email AS user_email,
        u."phoneNumber" AS phone_number,
        p."preferredName" AS preferred_name,
        p.institution,
        p.degree,
        p.stream,
        p."yearOfStudy" AS year_of_study,
        p."englishLevel" AS english_level,
        r.id AS report_id,
        r.status AS report_status,
        r."reportJson" AS report_json,
        r."errorMessage" AS error_message,
        r."promptVersion" AS prompt_version,
        r.metadata AS report_metadata,
        r."createdAt" AS report_created_at
    FROM pre_diagnostic_session s
    LEFT JOIN "user" u ON s."userId" = u.id
    LEFT JOIN profile p ON u.id = p."userId"
    LEFT JOIN pre_diagnostic_session_report r ON s.id = r."sessionId"
    ORDER BY s."startedAt" DESC
"""


@st.cache_resource
def get_db_connection():
    return psycopg2.connect(DATABASE_URL)


@st.cache_data(ttl=3600)
def load_sessions():
    try:
        conn = get_db_connection()
        df = pd.read_sql(SESSION_QUERY, conn)
        return df, None
    except Exception as e:
        return None, str(e)


def format_datetime(dt_val) -> str:
    if dt_val is None or pd.isna(dt_val):
        return "—"
    try:
        if isinstance(dt_val, str):
            dt = datetime.fromisoformat(dt_val.replace("Z", "+00:00"))
        else:
            dt = dt_val
        return dt.strftime("%Y-%m-%d %I:%M %p")
    except (ValueError, AttributeError):
        return str(dt_val)


def _to_utc_ts(val) -> float | None:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(tzinfo=timezone.utc).timestamp()
        return val.astimezone(timezone.utc).timestamp()
    if isinstance(val, str):
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc).timestamp()
        except (ValueError, AttributeError):
            return None
    return None


def format_duration(started_at, ended_at) -> str:
    s = _to_utc_ts(started_at)
    e = _to_utc_ts(ended_at)
    if s is None or e is None:
        return "—"
    total = int(e - s)
    if total <= 0:
        return "—"
    if total < 60:
        return f"{total}s"
    minutes = total // 60
    secs = total % 60
    if minutes < 60:
        return f"{minutes}m {secs:02d}s"
    hours = minutes // 60
    mins = minutes % 60
    return f"{hours}h {mins}m {secs:02d}s"


def parse_transcript_messages(transcript_raw) -> list[dict]:
    if not transcript_raw or pd.isna(transcript_raw):
        return []
    if isinstance(transcript_raw, str):
        try:
            transcript_raw = json.loads(transcript_raw)
        except (json.JSONDecodeError, TypeError):
            return []
    if not isinstance(transcript_raw, dict):
        return []
    messages = transcript_raw.get("messages", [])
    if not isinstance(messages, list):
        return []
    return [m for m in messages if isinstance(m, dict) and m.get("text")]


def parse_report_json(report_raw):
    if not report_raw or pd.isna(report_raw):
        return None
    if isinstance(report_raw, str):
        try:
            return json.loads(report_raw)
        except (json.JSONDecodeError, TypeError):
            return None
    return report_raw if isinstance(report_raw, dict) else None


@st.cache_resource
def get_s3_client():
    return boto3.client(
        "s3",
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET_KEY,
    )


@st.cache_data(ttl=518400)
def build_s3_audio_lookup() -> dict[str, str]:
    client = get_s3_client()
    lookup: dict[str, str] = {}
    prefix = f"{S3_BASE_PREFIX.rstrip('/')}/interview-agent/sessions/"
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/audio.mp3"):
                room_name = key.split("/")[-2]
                lookup[room_name] = key
    return lookup


@st.cache_data(ttl=518400)
def presign_s3_key(s3_key: str) -> str:
    client = get_s3_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET, "Key": s3_key},
        ExpiresIn=518400,
    )


def get_audio_url(row) -> str:
    room_name = row.get("room_name")
    if not room_name:
        return ""
    s3_key = build_s3_audio_lookup().get(room_name)
    if not s3_key:
        return ""
    try:
        return presign_s3_key(s3_key)
    except Exception:
        return ""


def transcript_text(transcript_raw) -> str:
    messages = parse_transcript_messages(transcript_raw)
    if not messages:
        return ""
    lines = []
    for msg in messages:
        role = "Agent" if msg.get("role") == "agent" else "Student"
        lines.append(f"{role}: {msg.get('text', '')}")
    return "\n".join(lines)


def awareness_badge(category: str) -> str:
    mapping = {
        "Strong": "🟢 Strong",
        "Clear": "🟡 Clear",
        "Unclear": "🔴 Unclear",
        "Good": "🟢 Good",
        "Not Enough": "🔴 Not Enough",
    }
    return mapping.get(category, category or "—")


def research_badge(value: str) -> str:
    mapping = {
        "Good": "🟢 Good",
        "Clear": "🟢 Clear",
        "Some gaps": "🟡 Some gaps",
        "Rough idea": "🟠 Rough idea",
        "Not yet": "🔴 Not yet",
    }
    return mapping.get(value, value or "—")
