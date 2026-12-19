from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from paydash.app import create_app, format_ddmmyyyy, safe_redirect_target
from paydash.config import Settings
from paydash.models import ParsedEvent


def test_format_ddmmyyyy() -> None:
    assert format_ddmmyyyy("2026-12-19") == "19.12.2026"
    assert format_ddmmyyyy("invalid") == "invalid"


def test_safe_redirect_target() -> None:
    assert safe_redirect_target("/?preset=week") == "/?preset=week"
    assert safe_redirect_target("https://evil.example") == "/"
    assert safe_redirect_target("//evil.example") == "/"


def test_dashboard_and_mutations(tmp_path: Path) -> None:
    settings = Settings(
        ical_url="",
        db_path=tmp_path / "tutor.db",
        default_price=1500,
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        today_iso = date.today().isoformat()
        app.state.repo.upsert_synced_lessons(
            [
                ParsedEvent(
                    lesson_key=f"uid1_{today_iso}",
                    title="Иван - английский",
                    student_name="Иван",
                    lesson_date=today_iso,
                )
            ],
            default_price=1500,
        )

        resp = client.get("/")
        assert resp.status_code == 200
        assert "Иван - английский" in resp.text
        assert format_ddmmyyyy(today_iso) in resp.text
        assert 'class="active" href="/?preset=week"' in resp.text

        price_resp = client.post(
            f"/lessons/uid1_{today_iso}/price",
            data={"price": "2200", "redirect_to": "/?preset=day"},
            follow_redirects=False,
        )
        assert price_resp.status_code == 303
        assert price_resp.headers["location"] == "/?preset=day"

        toggle_resp = client.post(
            f"/toggle/uid1_{today_iso}",
            data={"redirect_to": "/"},
            follow_redirects=False,
        )
        assert toggle_resp.status_code == 303

        sub_resp = client.post(
            "/subscriptions",
            data={
                "student_name": "Иван",
                "valid_from": today_iso,
                "valid_until": today_iso,
            },
            follow_redirects=False,
        )
        assert sub_resp.status_code == 303

        final_resp = client.get("/?preset=day")
        assert final_resp.status_code == 200
        assert "2200" in final_resp.text
        assert "абонемент" in final_resp.text

        json_toggle = client.post(
            f"/toggle/uid1_{today_iso}",
            headers={"X-Requested-With": "fetch", "Accept": "application/json"},
            data={"start_date": today_iso, "end_date": today_iso},
        )
        assert json_toggle.status_code == 200
        assert json_toggle.json()["is_paid"] is False
        assert json_toggle.json()["totals"]["pending"] == 2200

        rate_resp = client.post(
            "/students/price",
            data={"student_name": "Иван", "price": "2500", "redirect_to": "/"},
            follow_redirects=False,
        )
        assert rate_resp.status_code == 303
        assert app.state.repo.list_all_lessons()[0].price == 2500
