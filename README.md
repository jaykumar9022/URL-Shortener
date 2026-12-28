# URL Shortener API

Flask URL shortener with custom aliases, link expiry, click analytics, rate limiting and Redis caching.

## Run locally (SQLite, no Redis needed)
    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    flask --app wsgi run

Open http://127.0.0.1:5000

## Run with PostgreSQL + Redis
    docker compose up --build

Open http://localhost:8000

## API
| Method | Path | Purpose |
|---|---|---|
| POST | /api/shorten | `{"url": "...", "alias": "optional", "expires_in_days": 7}` |
| GET | /<code> | Redirect and record click |
| GET | /api/stats/<code> | Total and daily clicks |

## Tests
    python -m pytest

## Limitations
Stats are public and there is no user login yet.
