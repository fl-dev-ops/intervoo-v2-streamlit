# Intervoo Diagnostics Browser

Streamlit app to browse Intervoo diagnostic sessions, transcripts, and evaluation reports.

## Setup

```bash
uv sync
```

Create a `.env` file with your database URL:

```
DATABASE_URL="postgresql://user:password@host/dbname?sslmode=require"
```

## Run

```bash
uv run streamlit run app.py
```

## Features

- Browse all diagnostic sessions with user and profile data
- Filter by session status, report status, institution, and user search
- View session transcripts in chat format
- View evaluation reports with job goals and research breakdown
- Export data as CSV
