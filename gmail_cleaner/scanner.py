"""Phase 1: Gmail inbox scanner — fetches email metadata and stores in SQLite."""

import time
import email.utils
from datetime import datetime, timezone
from typing import Optional

from googleapiclient.errors import HttpError

from gmail_cleaner.config import (
    GMAIL_USER,
    GMAIL_MAX_RESULTS_PER_PAGE,
    GMAIL_FETCH_BATCH_SIZE,
    API_DELAY_SECONDS,
    BATCH_DELAY_SECONDS,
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
    format_size,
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


def scan_inbox(
    service,
    db: EmailDatabase,
    max_emails: Optional[int] = None,
    label_ids: Optional[list[str]] = None,
):
    """
    Scan Gmail inbox and store email metadata in the database.

    Args:
        service: Authenticated Gmail API service.
        db: EmailDatabase instance.
        max_emails: Maximum number of emails to scan (None = all).
        label_ids: Gmail label IDs to filter by (default: all mail).
    """
    print_step(1, 4, "Scanning inbox...")

    # ── Check for resume state ──
    resume_token = db.get_scan_state("next_page_token")
    scanned_so_far = int(db.get_scan_state("scanned_count") or "0")

    if resume_token:
        print_info(
            f"Resuming scan from where you left off "
            f"({format_count(scanned_so_far)} emails already scanned)"
        )

    # ── Get total message count for progress bar ──
    try:
        profile = service.users().getProfile(userId=GMAIL_USER).execute()
        total_estimate = profile.get("messagesTotal", 0)
        if max_emails:
            total_estimate = min(total_estimate, max_emails)
    except HttpError:
        total_estimate = 0

    # ── Fetch message IDs with pagination ──
    all_message_ids = []
    page_token = resume_token

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]Listing messages..."),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Listing", total=total_estimate or None)
        progress.update(task, completed=scanned_so_far)

        while True:
            try:
                kwargs = {
                    "userId": GMAIL_USER,
                    "maxResults": GMAIL_MAX_RESULTS_PER_PAGE,
                }
                if page_token:
                    kwargs["pageToken"] = page_token
                if label_ids:
                    kwargs["labelIds"] = label_ids

                response = service.users().messages().list(**kwargs).execute()

            except HttpError as e:
                if e.resp.status == 429:
                    print_warning("Rate limited, waiting 10 seconds...")
                    time.sleep(10)
                    continue
                raise

            messages = response.get("messages", [])
            if not messages:
                break

            all_message_ids.extend(msg["id"] for msg in messages)
            progress.update(task, completed=scanned_so_far + len(all_message_ids))

            # Check limit
            if max_emails and len(all_message_ids) + scanned_so_far >= max_emails:
                all_message_ids = all_message_ids[
                    : max_emails - scanned_so_far
                ]
                break

            page_token = response.get("nextPageToken")
            if not page_token:
                break

            # Save resume state after each page
            db.save_scan_state("next_page_token", page_token)
            db.save_scan_state(
                "scanned_count", str(scanned_so_far + len(all_message_ids))
            )

            time.sleep(API_DELAY_SECONDS)

    total_to_fetch = len(all_message_ids)
    print_info(f"Found {format_count(total_to_fetch)} new messages to scan")

    if total_to_fetch == 0:
        print_success("No new messages to scan!")
        return

    # ── Fetch metadata for each message ──
    fetched = 0
    batch_buffer = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]Fetching metadata..."),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TextColumn("[dim]{task.fields[speed]}[/]"),
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(
            "Fetching",
            total=total_to_fetch,
            speed="",
        )

        for i in range(0, total_to_fetch, GMAIL_FETCH_BATCH_SIZE):
            batch_ids = all_message_ids[i : i + GMAIL_FETCH_BATCH_SIZE]
            batch_start = time.time()

            for msg_id in batch_ids:
                try:
                    msg = (
                        service.users()
                        .messages()
                        .get(
                            userId=GMAIL_USER,
                            id=msg_id,
                            format="metadata",
                            metadataHeaders=[
                                "From",
                                "Subject",
                                "Date",
                                "Content-Type",
                            ],
                        )
                        .execute()
                    )
                    parsed = _parse_message(msg)
                    if parsed:
                        batch_buffer.append(parsed)
                    fetched += 1

                except HttpError as e:
                    if e.resp.status == 429:
                        print_warning("Rate limited, waiting 10 seconds...")
                        time.sleep(10)
                        # Retry this message
                        try:
                            msg = (
                                service.users()
                                .messages()
                                .get(
                                    userId=GMAIL_USER,
                                    id=msg_id,
                                    format="metadata",
                                    metadataHeaders=[
                                        "From",
                                        "Subject",
                                        "Date",
                                        "Content-Type",
                                    ],
                                )
                                .execute()
                            )
                            parsed = _parse_message(msg)
                            if parsed:
                                batch_buffer.append(parsed)
                            fetched += 1
                        except Exception:
                            fetched += 1  # skip but count
                    elif e.resp.status == 404:
                        # Message was deleted between list and get
                        fetched += 1
                    else:
                        print_error(f"Error fetching {msg_id}: {e}")
                        fetched += 1

                except Exception as e:
                    print_error(f"Unexpected error for {msg_id}: {e}")
                    fetched += 1

                time.sleep(API_DELAY_SECONDS)

            # Insert batch into database
            if batch_buffer:
                db.insert_emails(batch_buffer)
                batch_buffer.clear()

            batch_elapsed = time.time() - batch_start
            speed = f"{len(batch_ids) / max(batch_elapsed, 0.1):.0f} emails/s"
            progress.update(task, completed=fetched, speed=speed)

            # Save resume progress
            db.save_scan_state(
                "scanned_count", str(scanned_so_far + fetched)
            )

            time.sleep(BATCH_DELAY_SECONDS)

    # Insert any remaining
    if batch_buffer:
        db.insert_emails(batch_buffer)

    # Mark scan as complete
    db.save_scan_state("scan_complete", "true")
    db.save_scan_state("next_page_token", "")

    total_in_db = db.get_total_count()
    print_success(
        f"Scan complete! {format_count(total_in_db)} emails indexed"
    )


def _parse_message(msg: dict) -> Optional[dict]:
    """
    Parse a Gmail API message response into a flat dictionary for database storage.

    Args:
        msg: Raw Gmail API message response (format=metadata).

    Returns:
        Parsed email dictionary or None if parsing fails.
    """
    try:
        msg_id = msg["id"]
        thread_id = msg.get("threadId", "")
        size_bytes = int(msg.get("sizeEstimate", 0))
        labels = msg.get("labelIds", [])
        snippet = msg.get("snippet", "")

        # Extract headers
        headers = {}
        payload = msg.get("payload", {})
        for header in payload.get("headers", []):
            name = header.get("name", "").lower()
            value = header.get("value", "")
            headers[name] = value

        # Parse sender
        from_header = headers.get("from", "")
        sender, sender_email = _parse_sender(from_header)

        # Parse subject
        subject = headers.get("subject", "(no subject)")

        # Parse date
        date_header = headers.get("date", "")
        date_str = _parse_date(date_header)

        # Detect attachments
        has_attachments, attachment_types = _detect_attachments(payload)

        now = datetime.now(timezone.utc).isoformat()

        return {
            "id": msg_id,
            "thread_id": thread_id,
            "sender": sender,
            "sender_email": sender_email,
            "subject": subject,
            "snippet": snippet,
            "date": date_str,
            "labels": ",".join(labels),
            "has_attachments": has_attachments,
            "attachment_types": ",".join(attachment_types),
            "size_bytes": size_bytes,
            "scanned_at": now,
        }

    except Exception:
        return None


def _parse_sender(from_header: str) -> tuple[str, str]:
    """
    Parse the From header into display name and email address.

    Args:
        from_header: Raw From header value.

    Returns:
        Tuple of (display_name, email_address).
    """
    if not from_header:
        return ("Unknown", "unknown@unknown.com")

    try:
        name, addr = email.utils.parseaddr(from_header)
        if not addr:
            addr = from_header.strip()
        if not name:
            name = addr.split("@")[0] if "@" in addr else addr
        return (name.strip(), addr.strip().lower())
    except Exception:
        return (from_header.strip(), from_header.strip().lower())


def _parse_date(date_header: str) -> str:
    """Parse email date header into ISO format string."""
    if not date_header:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(date_header)
        return parsed.isoformat()
    except Exception:
        return date_header


def _detect_attachments(payload: dict) -> tuple[bool, list[str]]:
    """
    Detect if message has attachments and their file types.

    Args:
        payload: Gmail API message payload.

    Returns:
        Tuple of (has_attachments, list_of_extensions).
    """
    attachment_types = []

    parts = payload.get("parts", [])
    if not parts:
        # Single-part message, check the body
        filename = payload.get("filename", "")
        if filename:
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            if ext:
                attachment_types.append(ext)

    for part in parts:
        filename = part.get("filename", "")
        if filename:
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            if ext:
                attachment_types.append(ext)

        # Recurse into nested parts (multipart messages)
        sub_parts = part.get("parts", [])
        for sub_part in sub_parts:
            filename = sub_part.get("filename", "")
            if filename:
                ext = (
                    filename.rsplit(".", 1)[-1].lower()
                    if "." in filename
                    else ""
                )
                if ext:
                    attachment_types.append(ext)

    has_attachments = len(attachment_types) > 0
    return (has_attachments, list(set(attachment_types)))
