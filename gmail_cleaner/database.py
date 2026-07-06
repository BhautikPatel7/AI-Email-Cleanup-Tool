"""SQLite database for storing scanned email metadata and classification results."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from gmail_cleaner.config import DB_PATH


class EmailDatabase:
    """SQLite database manager for email metadata and classifications."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Create tables if they don't exist."""
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS emails (
                    id TEXT PRIMARY KEY,
                    thread_id TEXT,
                    sender TEXT,
                    sender_email TEXT,
                    subject TEXT,
                    snippet TEXT,
                    date TEXT,
                    labels TEXT,
                    has_attachments BOOLEAN DEFAULT 0,
                    attachment_types TEXT,
                    size_bytes INTEGER DEFAULT 0,
                    category TEXT DEFAULT NULL,
                    classification_source TEXT DEFAULT NULL,
                    action TEXT DEFAULT NULL,
                    scanned_at TEXT
                );

                CREATE TABLE IF NOT EXISTS scan_state (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE TABLE IF NOT EXISTS deletion_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT,
                    category TEXT,
                    mode TEXT,
                    deleted_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_emails_category
                    ON emails(category);
                CREATE INDEX IF NOT EXISTS idx_emails_action
                    ON emails(action);
                CREATE INDEX IF NOT EXISTS idx_emails_sender_email
                    ON emails(sender_email);
            """)

    @contextmanager
    def _connect(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ──────────────────────────────────────────
    # Email Operations
    # ──────────────────────────────────────────

    def insert_emails(self, emails: list[dict]):
        """Bulk insert emails, ignoring duplicates."""
        if not emails:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO emails
                    (id, thread_id, sender, sender_email, subject, snippet,
                     date, labels, has_attachments, attachment_types,
                     size_bytes, scanned_at)
                VALUES
                    (:id, :thread_id, :sender, :sender_email, :subject,
                     :snippet, :date, :labels, :has_attachments,
                     :attachment_types, :size_bytes, :scanned_at)
                """,
                emails,
            )

    def get_total_count(self) -> int:
        """Get total number of scanned emails."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) as cnt FROM emails").fetchone()
            return row["cnt"]

    def get_unclassified(self) -> list[sqlite3.Row]:
        """Get all emails without a classification."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM emails WHERE category IS NULL"
            ).fetchall()

    def get_unclassified_count(self) -> int:
        """Get count of unclassified emails."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails WHERE category IS NULL"
            ).fetchone()
            return row["cnt"]

    def get_by_category(self, category: str) -> list[sqlite3.Row]:
        """Get all emails in a specific category."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM emails WHERE category = ?", (category,)
            ).fetchall()

    def get_by_action(self, action: str) -> list[sqlite3.Row]:
        """Get all emails with a specific action (delete/keep/review)."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM emails WHERE action = ?", (action,)
            ).fetchall()

    def get_delete_candidate_ids(self) -> list[str]:
        """Get all message IDs marked for deletion."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id FROM emails WHERE action = 'delete'"
            ).fetchall()
            return [row["id"] for row in rows]

    def update_classification(
        self,
        email_id: str,
        category: str,
        source: str,
        action: str,
    ):
        """Update classification for a single email."""
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE emails
                SET category = ?, classification_source = ?, action = ?
                WHERE id = ?
                """,
                (category, source, action, email_id),
            )

    def batch_update_classification(self, updates: list[dict]):
        """Batch update classifications. Each dict has: id, category, source, action."""
        if not updates:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                UPDATE emails
                SET category = :category,
                    classification_source = :source,
                    action = :action
                WHERE id = :id
                """,
                updates,
            )

    # ──────────────────────────────────────────
    # Summary & Statistics
    # ──────────────────────────────────────────

    def get_summary(self) -> list[dict]:
        """Get aggregated counts per category and action."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    COALESCE(category, 'Uncategorized') as category,
                    COALESCE(action, 'review') as action,
                    COUNT(*) as count,
                    SUM(size_bytes) as total_size
                FROM emails
                GROUP BY category, action
                ORDER BY count DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def get_stats(self) -> dict:
        """Get overall statistics."""
        with self._connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails"
            ).fetchone()["cnt"]

            classified = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails WHERE category IS NOT NULL"
            ).fetchone()["cnt"]

            delete_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails WHERE action = 'delete'"
            ).fetchone()["cnt"]

            keep_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails WHERE action = 'keep'"
            ).fetchone()["cnt"]

            review_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM emails WHERE action IS NULL OR action = 'review'"
            ).fetchone()["cnt"]

            total_size = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) as total FROM emails"
            ).fetchone()["total"]

            delete_size = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) as total FROM emails WHERE action = 'delete'"
            ).fetchone()["total"]

            # Unique senders
            unique_senders = conn.execute(
                "SELECT COUNT(DISTINCT sender_email) as cnt FROM emails"
            ).fetchone()["cnt"]

            return {
                "total": total,
                "classified": classified,
                "unclassified": total - classified,
                "delete_count": delete_count,
                "keep_count": keep_count,
                "review_count": review_count,
                "total_size": total_size,
                "delete_size": delete_size,
                "unique_senders": unique_senders,
            }

    def get_top_senders(self, limit: int = 20) -> list[dict]:
        """Get top senders by email count."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT sender_email, sender, COUNT(*) as count
                FROM emails
                GROUP BY sender_email
                ORDER BY count DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    # ──────────────────────────────────────────
    # Scan State (Resume Support)
    # ──────────────────────────────────────────

    def save_scan_state(self, key: str, value: str):
        """Save a scan state value for resume support."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO scan_state (key, value)
                VALUES (?, ?)
                """,
                (key, value),
            )

    def get_scan_state(self, key: str) -> Optional[str]:
        """Get a scan state value."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM scan_state WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else None

    def clear_scan_state(self):
        """Clear all scan state (for --reset)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM scan_state")

    # ──────────────────────────────────────────
    # Deletion Log
    # ──────────────────────────────────────────

    def log_deletion(self, message_ids: list[str], category: str, mode: str):
        """Log deleted message IDs for audit trail."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO deletion_log (message_id, category, mode, deleted_at)
                VALUES (?, ?, ?, ?)
                """,
                [(mid, category, mode, now) for mid in message_ids],
            )

    # ──────────────────────────────────────────
    # Reset
    # ──────────────────────────────────────────

    def reset(self):
        """Clear all data and start fresh."""
        with self._connect() as conn:
            conn.executescript("""
                DELETE FROM emails;
                DELETE FROM scan_state;
                DELETE FROM deletion_log;
            """)
