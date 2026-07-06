"""Tests for the SQLite database module."""

import tempfile
from pathlib import Path

from gmail_cleaner.database import EmailDatabase


def _make_db() -> EmailDatabase:
    """Create a temporary test database."""
    tmp = tempfile.mktemp(suffix=".db")
    return EmailDatabase(db_path=Path(tmp))


def _sample_email(
    email_id: str = "msg_001",
    sender: str = "Test Sender",
    sender_email: str = "test@example.com",
    subject: str = "Test Subject",
) -> dict:
    """Create a sample email dict for insertion."""
    return {
        "id": email_id,
        "thread_id": "thread_001",
        "sender": sender,
        "sender_email": sender_email,
        "subject": subject,
        "snippet": "This is a test email",
        "date": "2025-01-01T00:00:00",
        "labels": "INBOX",
        "has_attachments": False,
        "attachment_types": "",
        "size_bytes": 1024,
        "scanned_at": "2025-01-01T00:00:00",
    }


# ──────────────────────────────────────────────
# Insert & Query
# ──────────────────────────────────────────────

def test_insert_and_count():
    db = _make_db()
    db.insert_emails([_sample_email("msg_001"), _sample_email("msg_002")])
    assert db.get_total_count() == 2


def test_insert_ignores_duplicates():
    db = _make_db()
    email = _sample_email("msg_001")
    db.insert_emails([email])
    db.insert_emails([email])  # duplicate
    assert db.get_total_count() == 1


def test_get_unclassified():
    db = _make_db()
    db.insert_emails([_sample_email("msg_001"), _sample_email("msg_002")])
    unclassified = db.get_unclassified()
    assert len(unclassified) == 2


# ──────────────────────────────────────────────
# Classification
# ──────────────────────────────────────────────

def test_update_classification():
    db = _make_db()
    db.insert_emails([_sample_email("msg_001")])

    db.update_classification("msg_001", "LinkedIn", "rule", "delete")

    rows = db.get_by_category("LinkedIn")
    assert len(rows) == 1
    assert rows[0]["action"] == "delete"
    assert rows[0]["classification_source"] == "rule"


def test_batch_update_classification():
    db = _make_db()
    db.insert_emails([
        _sample_email("msg_001"),
        _sample_email("msg_002"),
        _sample_email("msg_003"),
    ])

    updates = [
        {"id": "msg_001", "category": "LinkedIn", "source": "rule", "action": "delete"},
        {"id": "msg_002", "category": "HR", "source": "rule", "action": "keep"},
        {"id": "msg_003", "category": "OTP", "source": "rule", "action": "delete"},
    ]
    db.batch_update_classification(updates)

    assert len(db.get_by_action("delete")) == 2
    assert len(db.get_by_action("keep")) == 1


def test_get_delete_candidate_ids():
    db = _make_db()
    db.insert_emails([_sample_email("msg_001"), _sample_email("msg_002")])
    db.update_classification("msg_001", "LinkedIn", "rule", "delete")
    db.update_classification("msg_002", "HR", "rule", "keep")

    ids = db.get_delete_candidate_ids()
    assert ids == ["msg_001"]


# ──────────────────────────────────────────────
# Summary & Stats
# ──────────────────────────────────────────────

def test_get_stats():
    db = _make_db()
    db.insert_emails([
        _sample_email("msg_001"),
        _sample_email("msg_002"),
        _sample_email("msg_003"),
    ])
    db.update_classification("msg_001", "LinkedIn", "rule", "delete")
    db.update_classification("msg_002", "HR", "rule", "keep")

    stats = db.get_stats()
    assert stats["total"] == 3
    assert stats["classified"] == 2
    assert stats["unclassified"] == 1
    assert stats["delete_count"] == 1
    assert stats["keep_count"] == 1


def test_get_summary():
    db = _make_db()
    db.insert_emails([
        _sample_email("msg_001"),
        _sample_email("msg_002"),
    ])
    db.update_classification("msg_001", "LinkedIn", "rule", "delete")
    db.update_classification("msg_002", "LinkedIn", "rule", "delete")

    summary = db.get_summary()
    linkedin = [s for s in summary if s["category"] == "LinkedIn"]
    assert len(linkedin) == 1
    assert linkedin[0]["count"] == 2


def test_get_top_senders():
    db = _make_db()
    db.insert_emails([
        _sample_email("msg_001", sender_email="a@test.com"),
        _sample_email("msg_002", sender_email="a@test.com"),
        _sample_email("msg_003", sender_email="b@test.com"),
    ])

    senders = db.get_top_senders(limit=10)
    assert len(senders) == 2
    assert senders[0]["sender_email"] == "a@test.com"
    assert senders[0]["count"] == 2


# ──────────────────────────────────────────────
# Scan State (Resume)
# ──────────────────────────────────────────────

def test_scan_state_save_and_load():
    db = _make_db()
    db.save_scan_state("next_page_token", "abc123")
    assert db.get_scan_state("next_page_token") == "abc123"


def test_scan_state_missing_key():
    db = _make_db()
    assert db.get_scan_state("nonexistent") is None


def test_scan_state_overwrite():
    db = _make_db()
    db.save_scan_state("key", "value1")
    db.save_scan_state("key", "value2")
    assert db.get_scan_state("key") == "value2"


# ──────────────────────────────────────────────
# Reset
# ──────────────────────────────────────────────

def test_reset():
    db = _make_db()
    db.insert_emails([_sample_email("msg_001")])
    db.save_scan_state("key", "value")
    db.reset()
    assert db.get_total_count() == 0
    assert db.get_scan_state("key") is None
