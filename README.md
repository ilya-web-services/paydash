# Paydash

A focused lesson-payment dashboard for tutors. Syncs scheduled sessions from an iCalendar feed (such as Google Calendar), tracks per-lesson payments, and automatically reconciles prepaid subscriptions.

---

## Architecture

Paydash is organized into small, single-purpose modules with clear boundaries between HTTP, domain logic, and persistence:

```text
src/paydash/
├── app.py             # FastAPI factory, lifespan, and HTTP route handlers
├── calendar_sync.py   # iCalendar feed fetching and recurring event expansion
├── config.py          # Environment-backed Settings dataclass
├── db.py              # SQLite LessonRepository with Unicode-aware matching
├── main.py            # ASGI entrypoint (paydash.main:app)
├── models.py          # Typed domain dataclasses (Lesson, Subscription, PeriodTotals)
├── periods.py         # Pure date-range preset resolution (day/week/month/year/custom)
└── templates/
    └── index.html     # Server-rendered dashboard UI
```

---

## Prerequisites

- Python **3.12+**
- [`uv`](https://docs.astral.sh/uv/) for dependency and environment management

---

## Running Locally

1. **Install dependencies**

   ```zsh
   uv sync
   ```

2. **Configure environment** *(optional)*

   | Variable | Default | Description |
   | --- | --- | --- |
   | `ICAL_URL` | `""` | Secret or public `.ics` feed URL for calendar sync |
   | `DB_PATH` | `data/tutor.db` | Path to the SQLite database file |
   | `DEFAULT_PRICE` | `1500` | Default lesson price when no student rate is set |

3. **Start the development server**

   ```zsh
   ICAL_URL="https://calendar.google.com/calendar/ical/.../basic.ics" \
   uv run uvicorn paydash.main:app --reload
   ```

   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

   If `ICAL_URL` is omitted, the dashboard still runs locally against the SQLite database (`POST /sync` becomes a safe no-op).

---

## Development & Verification

All formatting, linting (including Google-style docstrings), static type checking, and tests are managed through `uv`:

```zsh
uv run ruff format --check .
uv run ruff check .
uv run ty check
uv run pytest -v
```
