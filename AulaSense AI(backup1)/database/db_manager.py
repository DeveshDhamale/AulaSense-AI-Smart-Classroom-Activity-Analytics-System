"""SQLite database manager with automatic initialization, versioning, and transactions."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, List, Optional

from config import DB_PATH, SCHEMA_PATH, SCHEMA_VERSION
from database.models import SessionRecord
from utils.error_handler import DatabaseError
from utils.logger import get_logger

logger = get_logger("db_manager")


class DatabaseManager:
    """Manages SQLite persistence for aggregate session summaries."""

    def __init__(self, db_path: Path = DB_PATH, schema_path: Path = SCHEMA_PATH) -> None:
        self.db_path = Path(db_path)
        self.schema_path = Path(schema_path)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection with transaction handling."""
        conn: Optional[sqlite3.Connection] = None
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            yield conn
            conn.commit()
        except sqlite3.OperationalError as exc:
            if conn is not None:
                conn.rollback()
            msg = str(exc)
            if "locked" in msg.lower():
                raise DatabaseError(f"Database is temporarily locked: {msg}") from exc
            raise DatabaseError(f"Database operation failed: {msg}") from exc
        except sqlite3.Error as exc:
            if conn is not None:
                conn.rollback()
            raise DatabaseError(f"SQLite error: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()

    def initialize(self) -> None:
        """Create schema if missing and apply version checks/migrations."""
        if not self.schema_path.exists():
            raise DatabaseError(f"Database schema file missing: {self.schema_path}")
        schema_sql = self.schema_path.read_text(encoding="utf-8")

        with self._connection() as conn:
            conn.executescript(schema_sql)
            row = conn.execute(
                "SELECT value FROM schema_meta WHERE key = ?",
                ("schema_version",),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO schema_meta (key, value) VALUES (?, ?)",
                    ("schema_version", str(SCHEMA_VERSION)),
                )
                logger.info("Initialized SQLite database at %s (schema v%s)", self.db_path, SCHEMA_VERSION)
            else:
                current_version = int(row["value"])
                if current_version < SCHEMA_VERSION:
                    self._migrate(conn, current_version, SCHEMA_VERSION)

    def _migrate(self, conn: sqlite3.Connection, from_ver: int, to_ver: int) -> None:
        """Apply incremental schema migrations when schema version advances."""
        logger.info("Migrating database schema from v%s to v%s", from_ver, to_ver)
        conn.execute(
            "UPDATE schema_meta SET value = ? WHERE key = ?",
            (str(to_ver), "schema_version"),
        )

    def get_schema_version(self) -> int:
        """Return the current stored schema version."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT value FROM schema_meta WHERE key = ?",
                ("schema_version",),
            ).fetchone()
            return int(row["value"]) if row else 0

    def insert_session(self, record: SessionRecord) -> SessionRecord:
        """Insert a finalized session summary and return it with assigned row ID."""
        query = """
            INSERT INTO sessions (
                session_uid, session_date, start_time, end_time, duration_seconds,
                movement_summary, sitting_observation, standing_observation,
                head_movement_count, body_movement_count, posture_change_count,
                eye_event_count, eye_closure_duration,
                low_noise_duration, moderate_noise_duration, high_noise_duration,
                calibration_status, source_mode, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            record.session_uid,
            record.session_date,
            record.start_time,
            record.end_time,
            float(record.duration_seconds),
            record.movement_summary,
            int(record.sitting_observation),
            int(record.standing_observation),
            int(record.head_movement_count),
            int(record.body_movement_count),
            int(record.posture_change_count),
            int(record.eye_event_count),
            float(record.eye_closure_duration),
            float(record.low_noise_duration),
            float(record.moderate_noise_duration),
            float(record.high_noise_duration),
            record.calibration_status,
            record.source_mode,
            1 if record.is_demo else 0,
            record.created_at,
        )
        with self._connection() as conn:
            cursor = conn.execute(query, params)
            record.id = int(cursor.lastrowid)
        logger.info("Saved session %s (id=%s) to database.", record.session_uid, record.id)
        return record

    def get_session_by_id(self, session_id: int) -> Optional[SessionRecord]:
        """Fetch one session by primary key ID."""
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return self._row_to_record(row) if row else None

    def get_session_by_uid(self, session_uid: str) -> Optional[SessionRecord]:
        """Fetch one session by unique session UID."""
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE session_uid = ?", (session_uid,)).fetchone()
        return self._row_to_record(row) if row else None

    def list_sessions(
        self,
        date_filter: str = "",
        calibration_filter: str = "",
        source_filter: str = "",
        limit: int = 200,
    ) -> List[SessionRecord]:
        """Return stored sessions ordered newest first with optional parameterized filters."""
        clauses: List[str] = []
        params: List[object] = []

        if date_filter.strip():
            clauses.append("session_date = ?")
            params.append(date_filter.strip())

        if calibration_filter.strip() and calibration_filter != "All":
            clauses.append("calibration_status LIKE ?")
            params.append(f"%{calibration_filter.strip()}%")

        if source_filter.strip() and source_filter != "All":
            clauses.append("source_mode = ?")
            params.append(source_filter.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM sessions {where_sql} ORDER BY id DESC LIMIT ?"
        params.append(int(limit))

        with self._connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [self._row_to_record(row) for row in rows]

    def delete_session(self, session_id: int) -> bool:
        """Delete a single session record by ID. Returns True if a row was deleted."""
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM sessions WHERE id = ?", (int(session_id),))
            deleted = cursor.rowcount > 0
        if deleted:
            logger.info("Deleted session id=%s from database.", session_id)
        return deleted

    def count_sessions(self) -> int:
        """Return total number of saved sessions."""
        with self._connection() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM sessions").fetchone()
        return int(row["cnt"]) if row else 0

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> SessionRecord:
        return SessionRecord(
            id=int(row["id"]),
            session_uid=str(row["session_uid"]),
            session_date=str(row["session_date"]),
            start_time=str(row["start_time"]),
            end_time=str(row["end_time"]),
            duration_seconds=float(row["duration_seconds"]),
            movement_summary=str(row["movement_summary"]),
            sitting_observation=int(row["sitting_observation"]),
            standing_observation=int(row["standing_observation"]),
            head_movement_count=int(row["head_movement_count"]),
            body_movement_count=int(row["body_movement_count"]),
            posture_change_count=int(row["posture_change_count"]),
            eye_event_count=int(row["eye_event_count"]),
            eye_closure_duration=float(row["eye_closure_duration"]),
            low_noise_duration=float(row["low_noise_duration"]),
            moderate_noise_duration=float(row["moderate_noise_duration"]),
            high_noise_duration=float(row["high_noise_duration"]),
            calibration_status=str(row["calibration_status"]),
            source_mode=str(row["source_mode"]),
            is_demo=bool(row["is_demo"]),
            created_at=str(row["created_at"]),
        )
