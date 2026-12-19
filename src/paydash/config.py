"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for the Paydash application.

    Attributes:
        ical_url: Public or secret iCalendar feed URL to sync lessons from.
        db_path: Filesystem path to the SQLite database file.
        default_price: Default lesson price when a student has no custom rate.
        templates_dir: Directory containing Jinja2 HTML templates.
    """

    ical_url: str = ""
    db_path: Path = Path("data/tutor.db")
    default_price: int = 1500
    templates_dir: Path = Path(__file__).resolve().parent / "templates"

    @classmethod
    def from_env(cls) -> Settings:
        """Create a Settings instance from process environment variables.

        Returns:
            A populated Settings object with defaults for unset variables.
        """
        return cls(
            ical_url=os.getenv("ICAL_URL", ""),
            db_path=Path(os.getenv("DB_PATH", "data/tutor.db")),
            default_price=int(os.getenv("DEFAULT_PRICE", "1500")),
        )
