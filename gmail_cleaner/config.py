"""Configuration constants and paths."""

import os
from pathlib import Path

# ──────────────────────────────────────────────
# Paths
# ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "emails.db"
CREDENTIALS_PATH = PROJECT_ROOT / "credentials.json"
TOKEN_PATH = PROJECT_ROOT / "token.json"
DEFAULT_RULES_PATH = PROJECT_ROOT / "rules" / "default_rules.json"

# ──────────────────────────────────────────────
# Gmail API
# ──────────────────────────────────────────────
GMAIL_SCOPES = ["https://mail.google.com/"]
GMAIL_USER = "me"
GMAIL_MAX_RESULTS_PER_PAGE = 500  # max messages.list page size
GMAIL_BATCH_DELETE_LIMIT = 1000   # max IDs per batchDelete call
GMAIL_FETCH_BATCH_SIZE = 50       # messages to fetch metadata for concurrently

# ──────────────────────────────────────────────
# Rate Limiting
# ──────────────────────────────────────────────
API_DELAY_SECONDS = 0.05  # delay between individual API calls
BATCH_DELAY_SECONDS = 1.0 # delay between batch operations

# ──────────────────────────────────────────────
# Ollama (AI Classification)
# ──────────────────────────────────────────────
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
AI_CONFIDENCE_THRESHOLD = 0.7  # below this → mark as "review" not "delete"
AI_BATCH_SIZE = 5              # emails per AI prompt

# ──────────────────────────────────────────────
# Categories & Display
# ──────────────────────────────────────────────
CATEGORY_COLORS = {
    # Delete candidates
    "LinkedIn Notifications": "blue",
    "Google Pay / UPI": "yellow",
    "PhonePe": "purple",
    "Paytm": "cyan",
    "OTP / Verification": "red",
    "Amazon Delivery": "orange1",
    "Flipkart Delivery": "orange3",
    "Swiggy": "dark_orange",
    "Zomato": "red3",
    "Marketing / Promotions": "magenta",
    "Newsletters": "grey62",
    "Social Notifications": "dodger_blue2",
    "Automated Alerts": "grey50",
    # Keep categories
    "HR / Jobs": "green",
    "College / Education": "green3",
    "Documents (PDF/DOC)": "green1",
    "Tax / Finance": "bright_green",
    "Bank Statements": "sea_green2",
    "Personal Conversations": "spring_green2",
    "Invoices / Receipts": "dark_sea_green",
    "Important": "bold bright_white",
    # Other
    "Uncategorized": "grey37",
}

ACTIONS = {
    "delete": "🗑️",
    "keep": "✅",
    "review": "⚠️",
}

# ──────────────────────────────────────────────
# Ensure data directory exists
# ──────────────────────────────────────────────
DATA_DIR.mkdir(parents=True, exist_ok=True)
