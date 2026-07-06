"""Tests for the rule-based classification engine."""

import json
import tempfile
from pathlib import Path

from gmail_cleaner.rules import RuleEngine


class FakeRow:
    """Mimics a sqlite3.Row for testing."""

    def __init__(self, data: dict):
        self._data = {
            "id": "",
            "thread_id": "",
            "sender": "",
            "sender_email": "",
            "subject": "",
            "snippet": "",
            "date": "",
            "labels": "",
            "has_attachments": False,
            "attachment_types": "",
            "size_bytes": 0,
            "category": None,
            "classification_source": None,
            "action": None,
            "scanned_at": "",
        }
        self._data.update(data)

    def __getitem__(self, key):
        return self._data[key]


def _make_engine(rules: dict) -> RuleEngine:
    """Create a RuleEngine with custom rules from a dict."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False
    ) as f:
        json.dump(rules, f)
        temp_path = Path(f.name)
    return RuleEngine(rules_path=temp_path)


# ──────────────────────────────────────────────
# Delete rule tests
# ──────────────────────────────────────────────

def test_linkedin_detected():
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "LinkedIn",
                "match": {"sender_contains": ["linkedin.com"]},
                "action": "delete",
                "priority": 1,
            }
        ],
        "keep_rules": [],
    })
    row = FakeRow({
        "sender": "LinkedIn",
        "sender_email": "notifications-noreply@linkedin.com",
        "subject": "You have 5 new connections",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "LinkedIn"
    assert result[1] == "delete"


def test_otp_detected_by_subject():
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "OTP",
                "match": {"subject_regex": "(?i)(\\botp\\b|verification code)"},
                "action": "delete",
                "priority": 1,
            }
        ],
        "keep_rules": [],
    })
    row = FakeRow({
        "sender_email": "noreply@somebank.com",
        "subject": "Your OTP is 482910",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "OTP"
    assert result[1] == "delete"


def test_upi_detected():
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "Google Pay",
                "match": {
                    "sender_contains": ["payments-noreply@google.com"],
                    "subject_contains": ["transaction", "payment", "₹"],
                },
                "action": "delete",
                "priority": 1,
            }
        ],
        "keep_rules": [],
    })
    row = FakeRow({
        "sender_email": "payments-noreply@google.com",
        "subject": "₹250 payment to Swiggy",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "Google Pay"
    assert result[1] == "delete"


# ──────────────────────────────────────────────
# Keep rule tests
# ──────────────────────────────────────────────

def test_hr_email_kept():
    engine = _make_engine({
        "delete_rules": [],
        "keep_rules": [
            {
                "category": "HR / Jobs",
                "match": {
                    "subject_regex": "(?i)(interview|offer letter|resume|shortlisted)"
                },
                "action": "keep",
                "priority": 100,
            }
        ],
    })
    row = FakeRow({
        "sender_email": "hr@company.com",
        "subject": "Interview Schedule for Software Engineer",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "HR / Jobs"
    assert result[1] == "keep"


def test_pdf_attachment_kept():
    engine = _make_engine({
        "delete_rules": [],
        "keep_rules": [
            {
                "category": "Documents",
                "match": {"attachment_types": ["pdf", "doc", "docx"]},
                "action": "keep",
                "priority": 80,
            }
        ],
    })
    row = FakeRow({
        "sender_email": "someone@example.com",
        "subject": "Please find attached",
        "attachment_types": "pdf",
        "has_attachments": True,
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "Documents"
    assert result[1] == "keep"


def test_college_email_kept():
    engine = _make_engine({
        "delete_rules": [],
        "keep_rules": [
            {
                "category": "College",
                "match": {"sender_regex": "(?i)(\\.edu|\\.ac\\.in)"},
                "action": "keep",
                "priority": 90,
            }
        ],
    })
    row = FakeRow({
        "sender": "Prof. Sharma",
        "sender_email": "sharma@iit.ac.in",
        "subject": "Assignment deadline extended",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "College"
    assert result[1] == "keep"


# ──────────────────────────────────────────────
# Priority / conflict tests
# ──────────────────────────────────────────────

def test_keep_wins_over_delete_on_higher_priority():
    """HR email from a noreply sender — keep should win."""
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "Automated",
                "match": {"sender_contains": ["noreply@"]},
                "action": "delete",
                "priority": 1,
            }
        ],
        "keep_rules": [
            {
                "category": "HR / Jobs",
                "match": {
                    "subject_regex": "(?i)(interview|offer letter)"
                },
                "action": "keep",
                "priority": 100,
            }
        ],
    })
    row = FakeRow({
        "sender_email": "noreply@company.com",
        "subject": "Interview Schedule - Tuesday",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "HR / Jobs"
    assert result[1] == "keep"


def test_no_match_returns_none():
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "LinkedIn",
                "match": {"sender_contains": ["linkedin.com"]},
                "action": "delete",
                "priority": 1,
            }
        ],
        "keep_rules": [],
    })
    row = FakeRow({
        "sender_email": "friend@gmail.com",
        "subject": "Hey, how are you?",
    })
    result = engine.classify_email(row)
    assert result is None


def test_label_based_classification():
    engine = _make_engine({
        "delete_rules": [
            {
                "category": "Promotions",
                "match": {"label_contains": ["CATEGORY_PROMOTIONS"]},
                "action": "delete",
                "priority": 0,
            }
        ],
        "keep_rules": [],
    })
    row = FakeRow({
        "sender_email": "deals@shop.com",
        "subject": "50% off today!",
        "labels": "INBOX,CATEGORY_PROMOTIONS",
    })
    result = engine.classify_email(row)
    assert result is not None
    assert result[0] == "Promotions"
    assert result[1] == "delete"
