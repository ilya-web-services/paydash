"""SQLite persistence layer for lessons, students, and subscriptions."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from pathlib import Path

from paydash.models import Lesson, ParsedEvent, PeriodTotals, StudentRate, Subscription


class LessonRepository:
    """Repository managing SQLite storage for Paydash domain entities."""

    def __init__(self, db_path: Path) -> None:
        """Initialize the repository with a target SQLite database path.

        Args:
            db_path: Path to the SQLite database file.
        """
        self._db_path = db_path

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        """Open a transactional SQLite connection and close it on exit.

        Yields:
            An open ``sqlite3.Connection`` configured with ``sqlite3.Row``.
        """
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.create_function(
            "unicode_lower",
            1,
            lambda value: value.casefold() if isinstance(value, str) else value,
        )
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create database parent directories and tables if they do not exist."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS students (
                    name TEXT PRIMARY KEY,
                    price INTEGER NOT NULL DEFAULT 1500
                );
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_name TEXT NOT NULL,
                    valid_from TEXT NOT NULL,
                    valid_until TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lessons (
                    event_uid TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    lesson_date TEXT NOT NULL,
                    lesson_time TEXT NOT NULL DEFAULT '',
                    price INTEGER NOT NULL,
                    is_paid INTEGER NOT NULL DEFAULT 0,
                    paid_via_sub INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(lessons)").fetchall()
            }
            if "lesson_time" not in cols:
                conn.execute(
                    """
                    ALTER TABLE lessons
                    ADD COLUMN lesson_time TEXT NOT NULL DEFAULT ''
                    """
                )

    def _apply_subscriptions_on_conn(self, conn: sqlite3.Connection) -> None:
        """Mark lessons covered by active subscriptions as paid."""
        subs = conn.execute(
            "SELECT student_name, valid_from, valid_until FROM subscriptions"
        ).fetchall()
        for sub in subs:
            conn.execute(
                """
                UPDATE lessons
                SET is_paid = 1, paid_via_sub = 1
                WHERE unicode_lower(student_name) = unicode_lower(?)
                  AND lesson_date BETWEEN ? AND ?
                """,
                (sub["student_name"], sub["valid_from"], sub["valid_until"]),
            )

    def _upsert_student_rate_on_conn(
        self, conn: sqlite3.Connection, student_name: str, price: int
    ) -> None:
        """Bind a default price to a student and update their unpaid lessons."""
        clean_name = student_name.strip()
        if not clean_name:
            return
        existing = conn.execute(
            "SELECT name FROM students WHERE unicode_lower(name) = unicode_lower(?)",
            (clean_name,),
        ).fetchone()
        if existing is not None:
            conn.execute(
                "UPDATE students SET price = ? WHERE name = ?",
                (price, existing["name"]),
            )
        else:
            conn.execute(
                "INSERT INTO students (name, price) VALUES (?, ?)",
                (clean_name, price),
            )
        conn.execute(
            """
            UPDATE lessons
            SET price = ?
            WHERE unicode_lower(student_name) = unicode_lower(?)
              AND is_paid = 0
            """,
            (price, clean_name),
        )

    @staticmethod
    def _row_to_lesson(row: sqlite3.Row) -> Lesson:
        """Convert a SQLite row into a typed Lesson dataclass."""
        return Lesson(
            event_uid=str(row["event_uid"]),
            title=str(row["title"]),
            student_name=str(row["student_name"]),
            lesson_date=str(row["lesson_date"]),
            lesson_time=str(row["lesson_time"]),
            price=int(row["price"]),
            is_paid=bool(row["is_paid"]),
            paid_via_sub=bool(row["paid_via_sub"]),
        )

    def upsert_synced_lessons(
        self, events: Sequence[ParsedEvent], default_price: int
    ) -> int:
        """Insert or update synced calendar events and apply subscriptions atomically.

        Args:
            events: Normalized calendar events to persist.
            default_price: Fallback lesson price when no student rate is stored.

        Returns:
            The number of events processed.
        """
        with self._connect() as conn:
            for event in events:
                row = conn.execute(
                    """
                    SELECT price FROM students
                    WHERE unicode_lower(name) = unicode_lower(?)
                    """,
                    (event.student_name,),
                ).fetchone()
                price = int(row["price"]) if row is not None else default_price

                conn.execute(
                    """
                    INSERT INTO lessons (
                        event_uid, title, student_name, lesson_date, lesson_time, price
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(event_uid) DO UPDATE SET
                        title = excluded.title,
                        lesson_date = excluded.lesson_date,
                        lesson_time = excluded.lesson_time
                    """,
                    (
                        event.lesson_key,
                        event.title,
                        event.student_name,
                        event.lesson_date,
                        event.lesson_time,
                        price,
                    ),
                )
            self._apply_subscriptions_on_conn(conn)
        return len(events)

    def list_lessons(self, start_date: str, end_date: str) -> list[Lesson]:
        """Return lessons within an inclusive date range, newest first.

        Args:
            start_date: Inclusive start date (YYYY-MM-DD).
            end_date: Inclusive end date (YYYY-MM-DD).

        Returns:
            A list of Lesson objects ordered by descending date and time.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_uid, title, student_name, lesson_date, lesson_time,
                       price, is_paid, paid_via_sub
                FROM lessons
                WHERE lesson_date BETWEEN ? AND ?
                ORDER BY lesson_date DESC, lesson_time DESC
                """,
                (start_date, end_date),
            ).fetchall()

        return [self._row_to_lesson(row) for row in rows]

    def list_all_lessons(self) -> list[Lesson]:
        """Return all synced lessons ordered chronologically for calendar browsing.

        Returns:
            All stored Lesson records ordered by ascending date and time.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_uid, title, student_name, lesson_date, lesson_time,
                       price, is_paid, paid_via_sub
                FROM lessons
                ORDER BY lesson_date ASC, lesson_time ASC
                """
            ).fetchall()

        return [self._row_to_lesson(row) for row in rows]

    def get_period_totals(self, start_date: str, end_date: str) -> PeriodTotals:
        """Compute earned, pending, and total lesson counts for a date range.

        Args:
            start_date: Inclusive start date (YYYY-MM-DD).
            end_date: Inclusive end date (YYYY-MM-DD).

        Returns:
            Aggregated PeriodTotals for the requested window.
        """
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN is_paid = 1 THEN price ELSE 0 END), 0)
                        AS earned,
                    COALESCE(SUM(CASE WHEN is_paid = 0 THEN price ELSE 0 END), 0)
                        AS pending,
                    COUNT(*) AS total_lessons
                FROM lessons
                WHERE lesson_date BETWEEN ? AND ?
                """,
                (start_date, end_date),
            ).fetchone()

        if row is None:
            return PeriodTotals(earned=0, pending=0, total_lessons=0)

        return PeriodTotals(
            earned=int(row["earned"]),
            pending=int(row["pending"]),
            total_lessons=int(row["total_lessons"]),
        )

    def toggle_lesson_payment(self, event_uid: str) -> bool | None:
        """Toggle a lesson's paid flag and clear its subscription badge.

        Args:
            event_uid: Unique identifier of the lesson to update.

        Returns:
            The new ``is_paid`` boolean state, or ``None`` if not found.
        """
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE lessons
                SET is_paid = CASE WHEN is_paid = 1 THEN 0 ELSE 1 END,
                    paid_via_sub = 0
                WHERE event_uid = ?
                """,
                (event_uid,),
            )
            row = conn.execute(
                "SELECT is_paid FROM lessons WHERE event_uid = ?",
                (event_uid,),
            ).fetchone()
        return bool(row["is_paid"]) if row is not None else None

    def update_lesson_price(self, event_uid: str, price: int) -> str | None:
        """Update a lesson's price, bind it to the student, and update unpaid lessons.

        Args:
            event_uid: Unique identifier of the lesson to update.
            price: New price value.

        Returns:
            The student name associated with the lesson, or ``None`` if not found.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT student_name FROM lessons WHERE event_uid = ?",
                (event_uid,),
            ).fetchone()
            if row is None:
                return None

            student_name = str(row["student_name"])
            conn.execute(
                "UPDATE lessons SET price = ? WHERE event_uid = ?",
                (price, event_uid),
            )
            self._upsert_student_rate_on_conn(conn, student_name, price)
        return student_name

    def set_student_rate(self, student_name: str, price: int) -> None:
        """Set a student's bound price and apply it to all their unpaid lessons.

        Args:
            student_name: Student name.
            price: Lesson price to bind.
        """
        with self._connect() as conn:
            self._upsert_student_rate_on_conn(conn, student_name, price)

    def list_student_rates(self, default_price: int) -> list[StudentRate]:
        """Return all known students with their bound or default lesson price.

        Args:
            default_price: Fallback price for students without an explicit rate.

        Returns:
            Alphabetically sorted list of StudentRate entries.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                WITH lesson_students AS (
                    SELECT MIN(student_name) AS name
                    FROM lessons
                    GROUP BY unicode_lower(student_name)
                )
                SELECT name, price FROM students
                UNION
                SELECT ls.name AS name, ? AS price
                FROM lesson_students ls
                WHERE NOT EXISTS (
                    SELECT 1 FROM students s
                    WHERE unicode_lower(s.name) = unicode_lower(ls.name)
                )
                ORDER BY name COLLATE NOCASE ASC
                """,
                (default_price,),
            ).fetchall()

        return [
            StudentRate(name=str(row["name"]), price=int(row["price"])) for row in rows
        ]

    def add_subscription(
        self, student_name: str, valid_from: str, valid_until: str
    ) -> None:
        """Create a subscription and immediately apply it to matching lessons.

        Args:
            student_name: Student name as it appears in lesson titles.
            valid_from: Inclusive start date (YYYY-MM-DD).
            valid_until: Inclusive end date (YYYY-MM-DD).
        """
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO subscriptions (student_name, valid_from, valid_until)
                VALUES (?, ?, ?)
                """,
                (student_name.strip(), valid_from, valid_until),
            )
            self._apply_subscriptions_on_conn(conn)

    def list_subscriptions(self) -> list[Subscription]:
        """Return all subscriptions ordered by most recent expiration date.

        Returns:
            A list of Subscription records.
        """
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, student_name, valid_from, valid_until
                FROM subscriptions
                ORDER BY valid_until DESC
                """
            ).fetchall()

        return [
            Subscription(
                id=int(row["id"]),
                student_name=str(row["student_name"]),
                valid_from=str(row["valid_from"]),
                valid_until=str(row["valid_until"]),
            )
            for row in rows
        ]
