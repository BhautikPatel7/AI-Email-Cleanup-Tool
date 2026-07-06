"""Phase 4: Safe batch deletion — move to trash or permanently delete."""

import time
from datetime import datetime, timezone

from googleapiclient.errors import HttpError

from gmail_cleaner.config import (
    GMAIL_USER,
    GMAIL_BATCH_DELETE_LIMIT,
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


def delete_emails(
    service,
    db: EmailDatabase,
    permanent: bool = False,
    dry_run: bool = False,
):
    """
    Delete emails marked for deletion.

    Args:
        service: Authenticated Gmail API service.
        db: EmailDatabase instance.
        permanent: If True, permanently delete. If False, move to trash.
        dry_run: If True, only show what would be deleted.
    """
    mode = "permanent" if permanent else "trash"
    message_ids = db.get_delete_candidate_ids()
    total = len(message_ids)

    if total == 0:
        print_info("No emails marked for deletion.")
        return

    print_step(4, 4, f"{'[DRY RUN] ' if dry_run else ''}Deleting emails...")

    if dry_run:
        print_info(
            f"[bold yellow]DRY RUN:[/] Would {mode} "
            f"[bold]{format_count(total)}[/] emails"
        )
        print_info("No emails were modified. Remove --dry-run to proceed.")
        return

    if permanent:
        console.print(
            "\n  [bold red]⚠️  WARNING: Permanent deletion is IRREVERSIBLE![/]\n"
            "  [dim]Emails will be permanently removed and cannot be recovered.[/]\n"
        )
        console.print("  [bold yellow]?[/] Type 'PERMANENTLY DELETE' to confirm: ", end="")
        try:
            response = input().strip()
        except (KeyboardInterrupt, EOFError):
            console.print()
            print_info("Cancelled.")
            return
        if response != "PERMANENTLY DELETE":
            print_info("Cancelled.")
            return

    deleted = 0
    failed = 0

    with Progress(
        SpinnerColumn(),
        TextColumn(
            f"[bold {'red' if permanent else 'yellow'}]"
            f"{'Permanently deleting' if permanent else 'Moving to trash'}..."
            f"[/]"
        ),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Deleting", total=total)

        # Process in batches of GMAIL_BATCH_DELETE_LIMIT
        for i in range(0, total, GMAIL_BATCH_DELETE_LIMIT):
            batch = message_ids[i : i + GMAIL_BATCH_DELETE_LIMIT]

            try:
                if permanent:
                    # Permanent deletion — IRREVERSIBLE
                    service.users().messages().batchDelete(
                        userId=GMAIL_USER,
                        body={"ids": batch},
                    ).execute()
                else:
                    # Move to Trash — recoverable for 30 days
                    service.users().messages().batchModify(
                        userId=GMAIL_USER,
                        body={
                            "ids": batch,
                            "addLabelIds": ["TRASH"],
                            "removeLabelIds": ["INBOX"],
                        },
                    ).execute()

                deleted += len(batch)

                # Log the deletion
                db.log_deletion(batch, "batch", mode)

            except HttpError as e:
                if e.resp.status == 429:
                    print_warning(
                        "Rate limited, waiting 30 seconds..."
                    )
                    time.sleep(30)
                    # Retry the batch
                    try:
                        if permanent:
                            service.users().messages().batchDelete(
                                userId=GMAIL_USER,
                                body={"ids": batch},
                            ).execute()
                        else:
                            service.users().messages().batchModify(
                                userId=GMAIL_USER,
                                body={
                                    "ids": batch,
                                    "addLabelIds": ["TRASH"],
                                    "removeLabelIds": ["INBOX"],
                                },
                            ).execute()
                        deleted += len(batch)
                        db.log_deletion(batch, "batch", mode)
                    except Exception as retry_err:
                        print_error(f"Retry failed: {retry_err}")
                        failed += len(batch)
                else:
                    print_error(f"Batch delete error: {e}")
                    failed += len(batch)

            except Exception as e:
                print_error(f"Unexpected error: {e}")
                failed += len(batch)

            progress.update(task, completed=deleted + failed)
            time.sleep(BATCH_DELAY_SECONDS)

    # ── Final Summary ──
    console.print()
    if permanent:
        print_success(
            f"[bold]{format_count(deleted)}[/] emails permanently deleted"
        )
    else:
        print_success(
            f"[bold]{format_count(deleted)}[/] emails moved to Trash"
        )
        print_info(
            "[dim]You have 30 days to recover them from Gmail Trash.[/]"
        )

    if failed > 0:
        print_warning(f"{format_count(failed)} emails failed to delete")
