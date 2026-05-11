import os
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from datetime import date, timedelta

app = FastAPI(title="InstaPulse API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

DATABASE_URL = os.environ.get("DATABASE_URL")


def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


@app.get("/")
def root():
    return {"status": "ok", "service": "InstaPulse API"}


@app.get("/accounts")
def list_accounts():
    """Return all connected account handles."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT DISTINCT handle, MAX(pulled_at) as last_synced
        FROM daily_metrics
        GROUP BY handle
        ORDER BY handle;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return {"accounts": [dict(r) for r in rows]}


@app.get("/metrics/{handle}")
def get_metrics(handle: str, days: int = 30):
    """
    Return daily metrics for a given account over the last N days.
    Used by the dashboard to populate all charts.
    """
    conn = get_db()
    cur = conn.cursor()
    since = date.today() - timedelta(days=days)

    cur.execute("""
        SELECT
            snapshot_date,
            followers,
            reach,
            profile_views,
            impressions,
            avg_likes,
            avg_comments,
            avg_shares,
            engagement_rate,
            pulled_at
        FROM daily_metrics
        WHERE handle = %s AND snapshot_date >= %s
        ORDER BY snapshot_date ASC;
    """, (handle, since))
    rows = cur.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No data found for {handle}")

    latest = rows[-1]
    cur.close()
    conn.close()

    return {
        "handle": handle,
        "last_synced": str(latest["pulled_at"]),
        "latest": {
            "followers": latest["followers"],
            "reach": latest["reach"],
            "profile_views": latest["profile_views"],
            "avg_likes": latest["avg_likes"],
            "avg_comments": latest["avg_comments"],
            "avg_shares": latest["avg_shares"],
            "engagement_rate": latest["engagement_rate"],
        },
        "history": [
            {
                "date": str(r["snapshot_date"]),
                "followers": r["followers"],
                "reach": r["reach"],
                "profile_views": r["profile_views"],
                "avg_likes": r["avg_likes"],
                "avg_comments": r["avg_comments"],
                "avg_shares": r["avg_shares"],
                "engagement_rate": r["engagement_rate"],
            }
            for r in rows
        ],
    }


@app.get("/posts/{handle}")
def get_posts(handle: str, days: int = 7):
    """Return individual post metrics for the last N days."""
    conn = get_db()
    cur = conn.cursor()
    since = date.today() - timedelta(days=days)

    cur.execute("""
        SELECT
            post_id,
            snapshot_date,
            likes,
            comments,
            shares,
            reach,
            impressions,
            timestamp
        FROM post_metrics
        WHERE handle = %s AND snapshot_date >= %s
        ORDER BY timestamp DESC;
    """, (handle, since))
    rows = cur.fetchall()
    cur.close()
    conn.close()

    return {
        "handle": handle,
        "posts": [dict(r) for r in rows],
    }


@app.get("/summary")
def get_summary():
    """
    Return a summary across all accounts — used for the overview header
    on the dashboard.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT
            handle,
            followers,
            reach,
            avg_likes,
            avg_comments,
            avg_shares,
            engagement_rate,
            pulled_at
        FROM daily_metrics
        WHERE (handle, snapshot_date) IN (
            SELECT handle, MAX(snapshot_date)
            FROM daily_metrics
            GROUP BY handle
        )
        ORDER BY handle;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()

    total_followers = sum(r["followers"] or 0 for r in rows)
    total_reach = sum(r["reach"] or 0 for r in rows)
    avg_eng = round(
        sum(r["engagement_rate"] or 0 for r in rows) / len(rows), 2
    ) if rows else 0

    return {
        "accounts": [dict(r) for r in rows],
        "totals": {
            "total_followers": total_followers,
            "total_reach": total_reach,
            "avg_engagement_rate": avg_eng,
            "accounts_connected": len(rows),
        },
        "last_synced": str(rows[0]["pulled_at"]) if rows else None,
    }


@app.get("/agent-log")
def get_agent_log(limit: int = 20):
    """Return the last N agent run log entries — useful for debugging."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT run_at, handle, status, message
        FROM agent_log
        ORDER BY run_at DESC
        LIMIT %s;
    """, (limit,))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return {"log": [dict(r) for r in rows]}
