# InstaPulse — Instagram Analytics Agent
### Setup & Deployment Guide

---

## What this is

A background agent that pulls Instagram metrics daily (likes, comments, shares,
reach, profile visits, followers) from the Meta Graph API and stores them in a
PostgreSQL database. A FastAPI server exposes the data to your dashboard website.
No manual input needed after the initial setup.

---

## Files

| File | Purpose |
|---|---|
| `agent.py` | Pulls data from Instagram API and saves to database |
| `scheduler.py` | Runs the agent every day at 06:00 AM automatically |
| `api.py` | Serves live data to your dashboard website |
| `requirements.txt` | Python dependencies |

---

## Step 1 — Meta developer setup

You already have a Meta developer account. Now do the following:

### 1.1 Create or select your app
- Go to https://developers.facebook.com/apps
- Select your existing app or create a new one (type: Business)

### 1.2 Add Instagram Graph API product
- In your app dashboard → Add Product → Instagram Graph API

### 1.3 Get your Instagram Business Account ID
- Go to your app → Instagram Graph API → Basic Display
- Or use the Graph API Explorer: run `GET /me?fields=id,name` with your token
- Copy the numeric ID — this is your `IG_ACCOUNT_ID`

### 1.4 Generate a long-lived access token
- In Graph API Explorer: select your app, generate a User Token
- Then exchange it for a long-lived token (valid 60 days):
```
GET https://graph.facebook.com/v19.0/oauth/access_token
  ?grant_type=fb_exchange_token
  &client_id={app_id}
  &client_secret={app_secret}
  &fb_exchange_token={short_lived_token}
```
- Copy the returned token — this is your `IG_ACCESS_TOKEN`

### 1.5 Required permissions
Make sure your app has these permissions approved:
- `instagram_basic`
- `instagram_manage_insights`
- `pages_show_list`
- `pages_read_engagement`

---

## Step 2 — Deploy to Railway

### 2.1 Create a Railway account
- Go to https://railway.app and sign up (free tier available)

### 2.2 Create a new project
- Click "New Project" → "Deploy from GitHub repo"
- Push your agent files to a GitHub repository first, then connect it
- Or use Railway CLI: `npm install -g @railway/cli` → `railway login` → `railway init`

### 2.3 Add a PostgreSQL database
- Inside your Railway project → New → Database → PostgreSQL
- Railway automatically sets the `DATABASE_URL` environment variable

### 2.4 Set environment variables
In Railway → your service → Variables, add:

```
IG_HANDLE_1=@yourbrand
IG_ACCOUNT_ID_1=your_numeric_account_id
IG_ACCESS_TOKEN_1=your_long_lived_token

IG_HANDLE_2=@secondaccount
IG_ACCOUNT_ID_2=second_account_id
IG_ACCESS_TOKEN_2=second_access_token

IG_HANDLE_3=@thirdaccount
IG_ACCOUNT_ID_3=third_account_id
IG_ACCESS_TOKEN_3=third_access_token
```

DATABASE_URL is set automatically by Railway — do not add it manually.

### 2.5 Set the start command
In Railway → your service → Settings → Start Command:
```
python scheduler.py
```

### 2.6 Deploy
Railway will build and deploy automatically. The agent runs once on startup
to verify everything works, then again every day at 06:00 AM.

---

## Step 3 — Connect your dashboard website

Your dashboard website (instagram_dashboard.html) needs one small update
to read from the live API instead of simulated data.

### 3.1 Get your Railway API URL
- In Railway → your service → Settings → Networking → Generate Domain
- It will look like: `https://instapulse-production.up.railway.app`

### 3.2 Update the dashboard
In `instagram_dashboard.html`, find the `generateData` function and replace
the simulated data block with a real API call:

```javascript
async function loadLiveData(handle) {
  const API = 'https://your-railway-url.up.railway.app';
  const res = await fetch(`${API}/metrics/${encodeURIComponent(handle)}?days=30`);
  const data = await res.json();
  return data;
}
```

Then call `loadLiveData(handle)` wherever `generateData(acc)` is currently used.

### 3.3 Test the API endpoints
Open these URLs in your browser to confirm data is flowing:

```
GET /                          → health check
GET /summary                   → all accounts overview
GET /metrics/@yourbrand        → full metric history
GET /posts/@yourbrand          → recent post data
GET /agent-log                 → see when agent last ran
```

---

## Step 4 — Token refresh (important)

Long-lived tokens expire after 60 days. To avoid losing access:

Option A — Manual refresh every 55 days
Run this in your browser or Postman:
```
GET https://graph.facebook.com/v19.0/oauth/access_token
  ?grant_type=fb_exchange_token
  &client_id={app_id}
  &client_secret={app_secret}
  &fb_exchange_token={current_token}
```
Then update the token in Railway environment variables.

Option B — Add auto-refresh to the agent (recommended for production)
Add a `refresh_token()` function to `agent.py` that calls the exchange endpoint
and updates the token before each daily run.

---

## Verifying the agent is running

1. Go to Railway → your service → Logs — you'll see the agent output each day
2. Call `GET /agent-log` on your API URL — shows last 20 runs with status
3. Call `GET /summary` — if data appears, the agent is working

---

## Cost estimate

| Service | Cost |
|---|---|
| Railway Starter plan | ~$5/month |
| Meta Graph API | Free (within rate limits) |
| PostgreSQL on Railway | Included |
| Dashboard hosting (Netlify/Vercel) | Free |
| **Total** | **~$5/month** |

---

## Support

If the agent fails, check `/agent-log` first — every run is logged with a
status and error message so you can see exactly what went wrong.
