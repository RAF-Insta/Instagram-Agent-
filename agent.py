import os
import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, date
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL")
ACCOUNTS = [
    {
        "handle": os.environ.get("IG_HANDLE_1", "@account1"),
        "account_id": os.environ.get("IG_ACCOUNT_ID_1"),
        "access_token": os.environ.get("IG_ACCESS_TOKEN_1"),
    },
    {
        "handle": os.environ.get("IG_HANDLE_2", "@account2"),
        "account_id": os.environ.get("IG_ACCOUNT_ID_2"),
        "access_token": os.environ.get("IG_ACCESS_TOKEN_2"),
    },
    {
        "handle": os.environ.get("IG_HANDLE_3", "@account3"),
        "account_id": os.environ.get("IG_ACCOUNT_ID_3"),
        "access_token": os.environ.get("IG_ACCESS_TOKEN_3"),
    },
]

BASE_URL = "https://graph.facebook.com/v19.0"


def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def setup_db():
    """Create tables if they don't exist yet."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id SERIAL PRIMARY KEY,
            handle TEXT UNIQUE NOT NULL,
            account_id TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS daily_metrics (
            id SERIAL PRIMARY KEY,
            handle TEXT NOT NULL,
            snapshot_date DATE NOT NULL,
            followers INTEGER,
            reach INTEGER,
            profile_views INTEGER,
            impressions INTEGER,
            avg_likes FLOAT,
            avg_comments FLOAT,
            avg_shares FLOAT,
            engagement_rate FLOAT,
            pulled_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(handle, snapshot_date)
        );

        CREATE TABLE IF NOT EXISTS post_metrics (
            id SERIAL PRIMARY KEY,
            handle TEXT NOT NULL,
            post_id TEXT NOT NULL,
            snapshot_date DATE NOT NULL,
            likes INTEGER,
            comments INTEGER,
            shares INTEGER,
            reach INTEGER,
            impressions INTEGER,
            timestamp TIMESTAMP,
            pulled_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(post_id, snapshot_date)
        );

        CREATE TABLE IF NOT EXISTS agent_log (
            id SERIAL PRIMARY KEY,
            run_at TIMESTAMP DEFAULT NOW(),
            handle TEXT,
            status TEXT,
            message TEXT
        );
    """)
    conn.commit()
    cur.close()
    conn.close()
    log.info("Database tables verified.")


def fetch_account_insights(account_id, access_token):
    """Pull account-level insights: reach, profile views, impressions, followers."""
    url = f"{BASE_URL}/{account_id}/insights"
    params = {
        "metric": "reach,profile_views,impressions,follower_count",
        "period": "day",
        "access_token": access_token,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json().get("data", [])
    result = {}
    for item in data:
        name = item["name"]
        values = item.get("values", [])
        if values:
            result[name] = values[-1].get("value", 0)
    return result


def fetch_follower_count(account_id, access_token):
    """Pull current follower count directly from account fields."""
    url = f"{BASE_URL}/{account_id}"
    params = {
        "fields": "followers_count,name,username",
        "access_token": access_token,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def fetch_recent_posts(account_id, access_token, limit=10):
    """Pull the most recent posts and their engagement metrics."""
    url = f"{BASE_URL}/{account_id}/media"
    params = {
        "fields": "id,timestamp,like_count,comments_count",
        "limit": limit,
        "access_token": access_token,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("data", [])


def fetch_post_insights(post_id, access_token):
    """Pull reach, impressions and shares for a single post."""
    url = f"{BASE_URL}/{post_id}/insights"
    params = {
        "metric": "reach,impressions,shares",
        "access_token": access_token,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json().get("data", [])
        result = {}
        for item in data:
            result[item["name"]] = item.get("values", [{}])[0].get("value", 0)
        return result
    except Exception as e:
        log.warning(f"Could not fetch insights for post {post_id}: {e}")
        return {}


def save_daily_metrics(conn, handle, insights, account_info, post_stats):
    """Write one row of daily metrics to the database."""
    cur = conn.cursor()
    today = date.today()

    avg_likes = post_stats.get("avg_likes", 0)
    avg_comments = post_stats.get("avg_comments", 0)
    avg_shares = post_stats.get("avg_shares", 0)
    followers = account_info.get("followers_count", 0)
    engagement_rate = 0
    if followers > 0:
        engagement_rate = round(
            ((avg_likes + avg_comments + avg_shares) / followers) * 100, 2
        )

    cur.execute("""
        INSERT INTO daily_metrics
            (handle, snapshot_date, followers, reach, profile_views,
             impressions, avg_likes, avg_comments, avg_shares, engagement_rate)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (handle, snapshot_date) DO UPDATE SET
            followers = EXCLUDED.followers,
            reach = EXCLUDED.reach,
            profile_views = EXCLUDED.profile_views,
            impressions = EXCLUDED.impressions,
            avg_likes = EXCLUDED.avg_likes,
            avg_comments = EXCLUDED.avg_comments,
            avg_shares = EXCLUDED.avg_shares,
            engagement_rate = EXCLUDED.engagement_rate,
            pulled_at = NOW();
    """, (
        handle, today,
        followers,
        insights.get("reach", 0),
        insights.get("profile_views", 0),
        insights.get("impressions", 0),
        round(avg_likes, 1),
        round(avg_comments, 1),
        round(avg_shares, 1),
        engagement_rate,
    ))
    conn.commit()
    cur.close()


def save_post_metrics(conn, handle, posts, access_token):
    """Write individual post metrics and compute averages."""
    cur = conn.cursor()
    today = date.today()
    likes_list, comments_list, shares_list = [], [], []

    for post in posts:
        post_id = post["id"]
        post_insights = fetch_post_insights(post_id, access_token)
        likes = post.get("like_count", 0)
        comments = post.get("comments_count", 0)
        shares = post_insights.get("shares", 0)
        reach = post_insights.get("reach", 0)
        impressions = post_insights.get("impressions", 0)
        ts = post.get("timestamp")

        likes_list.append(likes)
        comments_list.append(comments)
        shares_list.append(shares)

        cur.execute("""
            INSERT INTO post_metrics
                (handle, post_id, snapshot_date, likes, comments,
                 shares, reach, impressions, timestamp)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (post_id, snapshot_date) DO UPDATE SET
                likes = EXCLUDED.likes,
                comments = EXCLUDED.comments,
                shares = EXCLUDED.shares,
                reach = EXCLUDED.reach,
                impressions = EXCLUDED.impressions,
                pulled_at = NOW();
        """, (handle, post_id, today, likes, comments, shares, reach, impressions, ts))

    conn.commit()
    cur.close()

    n = len(likes_list)
    return {
        "avg_likes": sum(likes_list) / n if n else 0,
        "avg_comments": sum(comments_list) / n if n else 0,
        "avg_shares": sum(shares_list) / n if n else 0,
    }


def log_run(conn, handle, status, message):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO agent_log (handle, status, message) VALUES (%s, %s, %s)",
        (handle, status, message)
    )
    conn.commit()
    cur.close()


def run_agent():
    log.info("=== Instagram agent starting ===")
    setup_db()
    conn = get_db()

    for acct in ACCOUNTS:
        handle = acct["handle"]
        account_id = acct["account_id"]
        access_token = acct["access_token"]

        if not account_id or not access_token:
            log.warning(f"Skipping {handle} — missing account_id or access_token.")
            continue

        log.info(f"Processing {handle}…")
        try:
            account_info = fetch_follower_count(account_id, access_token)
            insights = fetch_account_insights(account_id, access_token)
            posts = fetch_recent_posts(account_id, access_token, limit=10)
            post_stats = save_post_metrics(conn, handle, posts, access_token)
            save_daily_metrics(conn, handle, insights, account_info, post_stats)
            msg = (f"followers={account_info.get('followers_count',0)}, "
                   f"reach={insights.get('reach',0)}, "
                   f"avg_likes={round(post_stats['avg_likes'],1)}")
            log_run(conn, handle, "success", msg)
            log.info(f"  {handle} done — {msg}")

        except Exception as e:
            log.error(f"  {handle} failed: {e}")
            log_run(conn, handle, "error", str(e))

    conn.close()
    log.info("=== Agent run complete ===")


if __name__ == "__main__":
    run_agent()
