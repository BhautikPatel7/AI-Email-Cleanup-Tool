"""Phase 2b: AI-powered email classification using Ollama (local LLM)."""

import json
import time
from typing import Optional

from gmail_cleaner.config import (
    OLLAMA_MODEL,
    OLLAMA_HOST,
    AI_CONFIDENCE_THRESHOLD,
    AI_BATCH_SIZE,
)
from gmail_cleaner.database import EmailDatabase
from gmail_cleaner.ui import (
    console,
    print_success,
    print_error,
    print_info,
    print_warning,
    print_step,
    format_count,
)

from rich.progress import (
    Progress,
    BarColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
    MofNCompleteColumn,
    SpinnerColumn,
)

# Classification categories for AI prompt
CATEGORIES = {
    "delete": [
        "UPI Transactions",
        "Portfolio Updates",
        "Payment Notifications",
        "One-time Notifications",
        "Marketing / Promotions",
        "Newsletters",
        "LinkedIn Notifications",
        "Google Pay / UPI",
        "PhonePe",
        "Paytm",
        "OTP / Verification",
        "Amazon Delivery",
        "Flipkart Delivery",
        "Swiggy",
        "Zomato",
        "Social Notifications",
        "Automated Alerts",
        "CRED",
        "Myntra / Nykaa",
        "Food Delivery (Others)",
        "General Updates",
    ],
    "keep": [
        "HR / Jobs",
        "College / Education",
        "Payslips",
        "Documents (PDF/DOC)",
        "Tax / Finance",
        "Bank Statements",
        "Invoices / Receipts",
        "Personal Conversations",
        "Important",
        "Government",
        "Insurance",
    ],
}

SYSTEM_PROMPT = """You are a ruthless and highly efficient email cleanup assistant. Your ONLY goal is to drastically reduce inbox size by deleting everything that is not absolutely essential.

CRITICAL 'KEEP' CRITERIA (Only keep if it strictly matches these):
- HR, job, interview, or offer-related emails.
- College or education-related emails.
- Payslips, bank statements, tax documents, or government communications.
- Emails with very important attachments (PDF, DOC) that the user must retain.
- Genuine personal conversations or direct communications from real people.

CRITICAL 'DELETE' CRITERIA (Aggressively delete these):
- ALL UPI transactions, payment notifications, and portfolio updates.
- ALL marketing, promotions, newsletters, and social media notifications.
- ALL automated alerts, OTPs, one-time notifications, and delivery updates.
- ALL promotional emails, even if they pretend to be important.

DELETE categories:
{delete_categories}

KEEP categories:
{keep_categories}

INSTRUCTION: 
1. If an email does not clearly and unambiguously fall into one of the strict KEEP criteria, you MUST mark it as "delete". 
2. Do not be overly cautious. The user wants almost all automated, promotional, and notification emails gone.
3. Default to "delete" for anything not explicitly critical.

For each email, respond with ONLY valid JSON (no markdown, no explanation):
{{"results": [{{"id": "email_id", "category": "category_name", "action": "delete" | "keep", "confidence": 0.0_to_1.0}}]}}
""".format(
    delete_categories="\n".join(f"- {c}" for c in CATEGORIES["delete"]),
    keep_categories="\n".join(f"- {c}" for c in CATEGORIES["keep"]),
)


def check_ollama_available() -> bool:
    """Check if Ollama server is running and the model is available."""
    try:
        import ollama

        client = ollama.Client(host=OLLAMA_HOST)
        # Check if server is reachable
        models = client.list()

        # Check if our model is pulled
        model_names = [m.model for m in models.models] if models.models else []

        # Normalize model name for comparison (handle tag suffixes)
        target = OLLAMA_MODEL.lower()
        found = any(
            target in name.lower() or name.lower().startswith(target.split(":")[0])
            for name in model_names
        )

        if not found:
            print_warning(
                f"Model '{OLLAMA_MODEL}' not found locally. "
                f"Available models: {', '.join(model_names) or 'none'}"
            )
            print_info(f"Pull it with: [bold]ollama pull {OLLAMA_MODEL}[/]")
            return False

        return True

    except ImportError:
        print_error("Ollama package not installed. Run: pip install ollama")
        return False
    except Exception as e:
        print_error(
            f"Cannot connect to Ollama at {OLLAMA_HOST}: {e}\n"
            f"  Make sure Ollama is running: [bold]ollama serve[/]"
        )
        return False


def ai_classify(db: EmailDatabase):
    """
    Use Ollama to classify emails that rules couldn't categorize.

    Args:
        db: EmailDatabase instance.
    """
    print_step(3, 4, "AI Classification (Ollama)...")

    # Check Ollama availability
    if not check_ollama_available():
        print_warning("Skipping AI classification (Ollama not available)")
        return

    import ollama

    client = ollama.Client(host=OLLAMA_HOST)

    unclassified = db.get_unclassified()
    total = len(unclassified)

    if total == 0:
        print_success("All emails already classified!")
        return

    print_info(
        f"{format_count(total)} unclassified emails → "
        f"Using [bold]{OLLAMA_MODEL}[/]"
    )

    classified = 0
    failed = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold magenta]AI Classifying..."),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("AI", total=total)

        # Process in batches
        for i in range(0, total, AI_BATCH_SIZE):
            batch = unclassified[i : i + AI_BATCH_SIZE]
            results = _classify_batch(client, batch)

            if results:
                updates = []
                for result in results:
                    email_id = result.get("id")
                    category = result.get("category", "Uncategorized")
                    action = result.get("action", "keep")
                    confidence = result.get("confidence", 0.5)

                    # Safety: low confidence → review, not delete
                    if action == "delete" and confidence < AI_CONFIDENCE_THRESHOLD:
                        action = "review"

                    updates.append({
                        "id": email_id,
                        "category": category,
                        "source": "ai",
                        "action": action,
                    })
                    classified += 1

                db.batch_update_classification(updates)
            else:
                # Mark batch as review if AI fails
                for email_row in batch:
                    db.update_classification(
                        email_row["id"], "Uncategorized", "ai_failed", "review"
                    )
                failed += len(batch)

            progress.update(task, advance=len(batch))

    print_success(
        f"AI classified {format_count(classified)} emails"
    )
    if failed > 0:
        print_warning(
            f"{format_count(failed)} emails couldn't be classified "
            f"(marked for review)"
        )


def _classify_batch(client, emails: list) -> Optional[list[dict]]:
    """
    Send a batch of emails to Ollama for classification.

    Args:
        client: Ollama client instance.
        emails: List of email SQLite Row objects.

    Returns:
        List of classification result dicts, or None on failure.
    """
    # Build the prompt with email details
    email_descriptions = []
    for email_row in emails:
        desc = (
            f"ID: {email_row['id']}\n"
            f"From: {email_row['sender']} <{email_row['sender_email']}>\n"
            f"Subject: {email_row['subject']}\n"
            f"Snippet: {email_row['snippet'][:150]}\n"
            f"Has Attachments: {email_row['has_attachments']}\n"
            f"Attachment Types: {email_row['attachment_types'] or 'none'}"
        )
        email_descriptions.append(desc)

    user_prompt = (
        "Classify the following emails. "
        "Return ONLY valid JSON with the results array.\n\n"
        + "\n---\n".join(email_descriptions)
    )

    try:
        response = client.chat(
            model=OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            options={
                "temperature": 0.1,  # Low temperature for consistent classification
                "num_predict": 1024,
            },
        )

        content = response.message.content.strip()

        # Try to parse JSON from response
        # Handle cases where model wraps in ```json ... ```
        if "```" in content:
            json_start = content.find("{")
            json_end = content.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                content = content[json_start:json_end]

        parsed = json.loads(content)

        if "results" in parsed:
            return parsed["results"]
        elif isinstance(parsed, list):
            return parsed
        else:
            return [parsed]

    except json.JSONDecodeError:
        # Try to extract individual JSON objects
        try:
            # Sometimes models return one result per line
            results = []
            for line in content.split("\n"):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        results.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            return results if results else None
        except Exception:
            return None

    except Exception as e:
        print_warning(f"AI classification error: {e}")
        return None
