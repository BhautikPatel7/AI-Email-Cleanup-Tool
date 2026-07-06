# 📧 Gmail AI Cleaner

> Smart email classification & safe cleanup powered by local AI

A Python CLI tool that connects to your Gmail via the Gmail API, scans your entire inbox, classifies emails using intelligent rules + local AI (Ollama), and safely deletes only after your explicit approval.

**Nothing gets deleted until you say so.**

---

## ✨ Features

### 🔍 Phase 1 — Scan
- Reads all Gmail metadata (sender, subject, labels, attachments)
- Progress bars with speed indicators
- **Resume support** — interrupt and continue large scans

### 🏷️ Phase 2 — Smart Classification

**Rule-Based (instant, no setup):**
- 25+ pre-configured rules for Indian email patterns
- LinkedIn, UPI (Google Pay, PhonePe, Paytm), OTPs, delivery apps, marketing
- Protects HR, college, tax, bank, government, and personal emails

**AI-Powered (optional, via Ollama):**
- Uses a small local model (`qwen2.5:3b`) — no API keys, fully offline
- Classifies ambiguous emails the rules couldn't handle
- Safety-first: uncertain emails are marked for review, never auto-deleted

### 📊 Phase 3 — Preview
- Beautiful terminal UI with color-coded tables
- Delete candidates vs. protected emails with counts and sizes
- Top senders analysis

### 🗑️ Phase 4 — Safe Deletion
- **Default: Move to Trash** (recoverable for 30 days)
- Optional permanent delete (requires typing `PERMANENTLY DELETE`)
- Batch processing with rate limiting
- Full audit log in SQLite

---

## 🚀 Quick Start

### Prerequisites
- Python 3.12+
- [Ollama](https://ollama.ai) (optional, for AI classification)

### 1. Google Cloud Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project
3. Enable the **Gmail API** (APIs & Services → Enable APIs)
4. Configure **OAuth consent screen** (add your email as Test User)
5. Create **OAuth 2.0 Client ID** → Desktop App
6. Download `credentials.json` → place in project root

### 2. Install

```bash
# Clone the repo
git clone https://github.com/your-username/gmail-ai-cleaner.git
cd gmail-ai-cleaner

# Install dependencies
pip install -e .
```

### 3. Run

```bash
# Full workflow (scan → classify → preview → confirm → delete)
python -m gmail_cleaner

# Or use individual commands:
python -m gmail_cleaner scan
python -m gmail_cleaner classify
python -m gmail_cleaner preview
python -m gmail_cleaner clean
```

### 4. (Optional) AI Classification

```bash
# Install and start Ollama
ollama serve

# Pull a small model
ollama pull qwen2.5:3b

# Classify with AI
python -m gmail_cleaner classify --ai
```

---

## 📋 Commands

| Command | Description |
|---------|-------------|
| `python -m gmail_cleaner` | Full workflow (scan → classify → preview → clean) |
| `python -m gmail_cleaner scan` | Scan and index emails |
| `python -m gmail_cleaner scan --max-emails 50` | Scan first 50 emails (testing) |
| `python -m gmail_cleaner classify` | Classify with rules |
| `python -m gmail_cleaner classify --ai` | Classify with rules + Ollama AI |
| `python -m gmail_cleaner preview` | Show inbox summary |
| `python -m gmail_cleaner preview --senders` | Show top senders |
| `python -m gmail_cleaner clean` | Preview + confirm + trash |
| `python -m gmail_cleaner clean --dry-run` | Show what would be deleted |
| `python -m gmail_cleaner clean --permanent` | Permanently delete (careful!) |
| `python -m gmail_cleaner reset` | Clear database, start fresh |

---

## 🏷️ Default Categories

### 🗑️ Delete (safe to remove)
| Category | Match |
|----------|-------|
| LinkedIn Notifications | `linkedin.com` sender |
| Google Pay / UPI | Google payment notifications |
| PhonePe | `phonepe.com` sender |
| Paytm | `paytm.com` sender |
| OTP / Verification | Subject contains OTP patterns |
| Amazon/Flipkart Delivery | Delivery update emails |
| Swiggy / Zomato | Food delivery notifications |
| Marketing / Promotions | Gmail `CATEGORY_PROMOTIONS` label |
| Newsletters | Newsletter/digest patterns |
| Social Notifications | Gmail `CATEGORY_SOCIAL` label |
| CRED / Myntra / Nykaa | Shopping app notifications |

### ✅ Keep (protected, never auto-deleted)
| Category | Match |
|----------|-------|
| HR / Jobs | Interview, offer, resume keywords |
| College / Education | `.edu`, `.ac.in` senders |
| Documents (PDF/DOC) | Emails with PDF/DOC attachments |
| Tax / Finance | Tax, ITR, Form 16 keywords |
| Bank Statements | Major Indian bank senders |
| Government | `.gov.in`, `.nic.in` senders |
| Insurance | Insurance company senders |
| Important | Gmail IMPORTANT/STARRED labels |

---

## ⚙️ Configuration

### Custom Rules

Create your own rules file:

```json
{
  "delete_rules": [
    {
      "category": "My Custom Category",
      "match": {
        "sender_contains": ["example.com"],
        "subject_contains": ["unwanted"]
      },
      "action": "delete",
      "priority": 1
    }
  ],
  "keep_rules": []
}
```

Use it with:
```bash
python -m gmail_cleaner classify --rules my_rules.json
```

### Environment Variables

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_MODEL` | `qwen2.5:3b` | Ollama model for AI classification |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |

---

## 🛡️ Safety Guarantees

1. **No automatic deletion** — everything requires your explicit approval
2. **Keep rules have higher priority** — HR/bank/tax emails are always protected
3. **Default is Trash** — emails can be recovered for 30 days
4. **Permanent delete requires confirmation** — you must type `PERMANENTLY DELETE`
5. **AI safety threshold** — low-confidence AI results are marked "review", not "delete"
6. **Full audit log** — every deletion is logged in SQLite
7. **Dry-run mode** — preview deletions without making any changes
8. **Resume support** — interrupt and continue without losing progress

---

## 📁 Project Structure

```
gmail-ai-cleaner/
├── gmail_cleaner/
│   ├── __init__.py          # Package metadata
│   ├── __main__.py          # Entry point
│   ├── cli.py               # CLI argument parsing
│   ├── config.py            # Constants & paths
│   ├── auth.py              # Gmail OAuth 2.0
│   ├── scanner.py           # Inbox scanning
│   ├── database.py          # SQLite storage
│   ├── rules.py             # Rule-based classifier
│   ├── ai_classifier.py     # Ollama AI classifier
│   ├── preview.py           # Rich terminal UI
│   ├── deleter.py           # Safe batch deletion
│   └── ui.py                # Rich console helpers
├── rules/
│   └── default_rules.json   # Default classification rules
├── tests/
│   ├── test_rules.py
│   └── test_database.py
├── pyproject.toml
├── .env.example
├── .gitignore
└── README.md
```

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.
