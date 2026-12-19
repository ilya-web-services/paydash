"""FastAPI application factory and HTTP route handlers."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from paydash.calendar_sync import sync_calendar
from paydash.config import Settings
from paydash.db import LessonRepository
from paydash.periods import resolve_date_range


def format_ddmmyyyy(value: str) -> str:
    """Format an ISO-8601 date string (YYYY-MM-DD) as DD.MM.YYYY.

    Args:
        value: Date string to format.

    Returns:
        Formatted ``DD.MM.YYYY`` string, or the original value if unparseable.
    """
    parts = value.split("-")
    if len(parts) == 3 and all(parts):
        return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return value


def safe_redirect_target(redirect_to: str) -> str:
    """Sanitize a redirect path to prevent open-redirect vulnerabilities.

    Args:
        redirect_to: Candidate redirect target from form input.

    Returns:
        A safe relative path starting with ``/``, or ``"/"`` as fallback.
    """
    if redirect_to.startswith("/") and not redirect_to.startswith("//"):
        return redirect_to
    return "/"


def _wants_json(request: Request) -> bool:
    """Return True when the client expects a JSON response instead of a redirect."""
    return request.headers.get(
        "x-requested-with"
    ) == "fetch" or "application/json" in request.headers.get("accept", "")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Paydash FastAPI application.

    Args:
        settings: Optional Settings override; defaults to environment config.

    Returns:
        Configured FastAPI application instance.
    """
    cfg = settings or Settings.from_env()
    repo = LessonRepository(cfg.db_path)
    templates = Jinja2Templates(directory=str(cfg.templates_dir))
    templates.env.filters["ddmmyyyy"] = format_ddmmyyyy

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        """Initialize database schema on application startup."""
        repo.init_schema()
        yield

    app = FastAPI(title="Paydash", lifespan=lifespan)
    app.state.repo = repo
    app.state.settings = cfg

    @app.get("/", response_class=HTMLResponse)
    def index(
        request: Request,
        preset: str | None = Query("week"),
        start: str | None = Query(None),
        end: str | None = Query(None),
    ) -> HTMLResponse:
        """Render the lesson payment dashboard for the selected period."""
        date_range = resolve_date_range(preset=preset, start=start, end=end)
        lessons = repo.list_lessons(date_range.start_date, date_range.end_date)
        calendar_lessons = repo.list_all_lessons()
        totals = repo.get_period_totals(date_range.start_date, date_range.end_date)
        subs = repo.list_subscriptions()
        student_rates = repo.list_student_rates(cfg.default_price)

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "lessons": lessons,
                "calendar_lessons": calendar_lessons,
                "totals": totals,
                "subs": subs,
                "student_rates": student_rates,
                "start_date": date_range.start_date,
                "end_date": date_range.end_date,
                "active_preset": date_range.active_preset,
                "ical_url": cfg.ical_url,
            },
        )

    @app.post("/sync")
    def do_sync() -> RedirectResponse:
        """Trigger iCalendar synchronization and redirect to the dashboard."""
        sync_calendar(
            repo=repo,
            ical_url=cfg.ical_url,
            default_price=cfg.default_price,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/toggle/{event_uid}", response_model=None)
    def toggle_payment(
        request: Request,
        event_uid: str,
        redirect_to: str = Form("/"),
        start_date: str = Form(""),
        end_date: str = Form(""),
    ) -> Response:
        """Toggle the payment status of a lesson."""
        is_paid = repo.toggle_lesson_payment(event_uid)
        if _wants_json(request):
            totals = (
                repo.get_period_totals(start_date, end_date)
                if start_date and end_date
                else None
            )
            return JSONResponse(
                {
                    "ok": True,
                    "event_uid": event_uid,
                    "is_paid": is_paid,
                    "totals": (
                        {
                            "earned": totals.earned,
                            "pending": totals.pending,
                            "total_lessons": totals.total_lessons,
                        }
                        if totals is not None
                        else None
                    ),
                }
            )
        return RedirectResponse(url=safe_redirect_target(redirect_to), status_code=303)

    @app.post("/subscriptions")
    def add_subscription(
        student_name: str = Form(...),
        valid_from: str = Form(...),
        valid_until: str = Form(...),
    ) -> RedirectResponse:
        """Register a prepaid subscription and apply it to matching lessons."""
        repo.add_subscription(
            student_name=student_name,
            valid_from=valid_from,
            valid_until=valid_until,
        )
        return RedirectResponse(url="/", status_code=303)

    @app.post("/lessons/{event_uid}/price", response_model=None)
    def update_price(
        request: Request,
        event_uid: str,
        price: int = Form(...),
        redirect_to: str = Form("/"),
        start_date: str = Form(""),
        end_date: str = Form(""),
    ) -> Response:
        """Update a lesson's price and propagate the rate to the student."""
        student_name = repo.update_lesson_price(event_uid=event_uid, price=price)
        if _wants_json(request):
            totals = (
                repo.get_period_totals(start_date, end_date)
                if start_date and end_date
                else None
            )
            return JSONResponse(
                {
                    "ok": True,
                    "event_uid": event_uid,
                    "student_name": student_name,
                    "price": price,
                    "totals": (
                        {
                            "earned": totals.earned,
                            "pending": totals.pending,
                            "total_lessons": totals.total_lessons,
                        }
                        if totals is not None
                        else None
                    ),
                }
            )
        return RedirectResponse(url=safe_redirect_target(redirect_to), status_code=303)

    @app.post("/students/price")
    def set_student_price(
        student_name: str = Form(...),
        price: int = Form(...),
        redirect_to: str = Form("/"),
    ) -> RedirectResponse:
        """Bind a default lesson price to a student and update unpaid lessons."""
        repo.set_student_rate(student_name=student_name, price=price)
        return RedirectResponse(url=safe_redirect_target(redirect_to), status_code=303)

    return app
