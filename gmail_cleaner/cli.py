"""CLI interface — argument parsing and command orchestration."""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from gmail_cleaner import __version__, __app_name__
from gmail_cleaner.config import DEFAULT_RULES_PATH
from gmail_cleaner.ui import (
    console,
    print_banner,
    print_success,
    print_error,
    print_info,
    print_warning,
    print_section,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="gmail-cleaner",
        description=f"{__app_name__} v{__version__} — Smart email cleanup with AI classification",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                       Full workflow (scan -> classify -> preview -> clean)
  %(prog)s scan                  Only scan and index emails
  %(prog)s scan --max-emails 50  Scan first 50 emails (for testing)
  %(prog)s classify              Classify with rules only
  %(prog)s classify --ai         Classify with rules + Ollama AI
  %(prog)s preview               Show inbox summary
  %(prog)s preview --senders     Show top senders
  %(prog)s clean                 Preview + confirm + move to trash
  %(prog)s clean --dry-run       Show what would be deleted (no changes)
  %(prog)s clean --permanent     Permanently delete (irreversible!)
  %(prog)s reset                 Clear database and start fresh
        """,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"{__app_name__} v{__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # ── scan ──
    scan_parser = subparsers.add_parser(
        "scan", help="Scan Gmail inbox and index email metadata"
    )
    scan_parser.add_argument(
        "--max-emails",
        type=int,
        default=None,
        help="Maximum number of emails to scan (default: all)",
    )

    # ── classify ──
    classify_parser = subparsers.add_parser(
        "classify", help="Classify emails using rules (and optionally AI)"
    )
    classify_parser.add_argument(
        "--ai",
        action="store_true",
        help="Enable AI classification with Ollama for uncertain emails",
    )
    classify_parser.add_argument(
        "--rules",
        type=Path,
        default=None,
        help=f"Path to custom rules JSON file (default: {DEFAULT_RULES_PATH})",
    )

    # ── preview ──
    preview_parser = subparsers.add_parser(
        "preview", help="Show inbox summary and classification results"
    )
    preview_parser.add_argument(
        "--senders",
        action="store_true",
        help="Also show top senders table",
    )

    # ── clean ──
    clean_parser = subparsers.add_parser(
        "clean", help="Preview and delete classified emails"
    )
    clean_parser.add_argument(
        "--permanent",
        action="store_true",
        help="Permanently delete instead of moving to trash (IRREVERSIBLE)",
    )
    clean_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without making changes",
    )

    # ── reset ──
    subparsers.add_parser(
        "reset", help="Clear all data and start fresh"
    )

    return parser


def main():
    """Main entry point for the CLI."""
    # Load .env file
    load_dotenv()

    parser = build_parser()
    args = parser.parse_args()

    print_banner()

    try:
        if args.command == "scan":
            _cmd_scan(args)
        elif args.command == "classify":
            _cmd_classify(args)
        elif args.command == "preview":
            _cmd_preview(args)
        elif args.command == "clean":
            _cmd_clean(args)
        elif args.command == "reset":
            _cmd_reset()
        elif args.command is None:
            # Full workflow: scan → classify → preview → clean
            _cmd_full(args)
        else:
            parser.print_help()

    except FileNotFoundError as e:
        print_error(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n\n  [dim]Interrupted. Progress saved — run again to resume.[/]\n")
        sys.exit(0)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        console.print_exception()
        sys.exit(1)


def _cmd_scan(args):
    """Handle the 'scan' command."""
    from gmail_cleaner.auth import authenticate
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.scanner import scan_inbox

    print_section("Gmail Inbox Scan", "🔍")

    service = authenticate()
    db = EmailDatabase()
    scan_inbox(service, db, max_emails=args.max_emails)


def _cmd_classify(args):
    """Handle the 'classify' command."""
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.rules import RuleEngine
    from gmail_cleaner.ai_classifier import ai_classify

    print_section("Email Classification", "🏷️")

    db = EmailDatabase()
    total = db.get_total_count()

    if total == 0:
        print_warning("No emails in database. Run [bold]scan[/] first.")
        return

    print_info(f"{total:,} emails in database")

    # Rule-based classification
    rules_path = args.rules if args.rules else None
    engine = RuleEngine(rules_path=rules_path)
    engine.classify_all(db)

    # AI classification (optional)
    if args.ai:
        ai_classify(db)

    # Show quick stats
    stats = db.get_stats()
    print_info(
        f"Results: "
        f"[red]{stats['delete_count']:,} delete[/] | "
        f"[green]{stats['keep_count']:,} keep[/] | "
        f"[yellow]{stats['review_count']:,} review[/]"
    )


def _cmd_preview(args):
    """Handle the 'preview' command."""
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.preview import show_summary, show_top_senders

    print_section("Inbox Summary", "📊")

    db = EmailDatabase()
    show_summary(db)

    if args.senders:
        show_top_senders(db)


def _cmd_clean(args):
    """Handle the 'clean' command."""
    from gmail_cleaner.auth import authenticate
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.preview import show_summary, show_delete_confirmation
    from gmail_cleaner.deleter import delete_emails

    print_section("Email Cleanup", "🧹")

    db = EmailDatabase()
    stats = db.get_stats()

    if stats["total"] == 0:
        print_warning("No emails in database. Run [bold]scan[/] first.")
        return

    if stats["delete_count"] == 0:
        print_info("No emails marked for deletion. Run [bold]classify[/] first.")
        return

    # Show summary
    show_summary(db)

    # Dry run just shows the summary
    if args.dry_run:
        print_info(
            f"[bold yellow]DRY RUN:[/] Would delete "
            f"[bold]{stats['delete_count']:,}[/] emails. "
            f"No changes made."
        )
        return

    # Ask for confirmation
    if not show_delete_confirmation(db):
        print_info("Cancelled. No emails were modified.")
        return

    # Authenticate and delete
    service = authenticate()
    delete_emails(service, db, permanent=args.permanent, dry_run=False)


def _cmd_reset():
    """Handle the 'reset' command."""
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.ui import confirm_action

    if not confirm_action("This will clear ALL scan data and classifications. Continue?"):
        print_info("Cancelled.")
        return

    db = EmailDatabase()
    db.reset()
    print_success("Database cleared. Run [bold]scan[/] to start fresh.")


def _cmd_full(args):
    """
    Full workflow: scan → classify → preview → (optional) clean.

    This is the default when no subcommand is given.
    """
    from gmail_cleaner.auth import authenticate
    from gmail_cleaner.database import EmailDatabase
    from gmail_cleaner.scanner import scan_inbox
    from gmail_cleaner.rules import RuleEngine
    from gmail_cleaner.preview import show_summary, show_delete_confirmation
    from gmail_cleaner.deleter import delete_emails

    print_section("Full Cleanup Workflow", "🚀")

    # Step 1: Authenticate
    service = authenticate()
    db = EmailDatabase()

    # Step 2: Scan
    scan_inbox(service, db)

    # Step 3: Classify (rules only in full workflow)
    engine = RuleEngine()
    engine.classify_all(db)

    # Step 4: Preview
    show_summary(db)

    # Step 5: Ask if user wants to clean
    stats = db.get_stats()
    if stats["delete_count"] > 0:
        if show_delete_confirmation(db):
            delete_emails(service, db, permanent=False)
        else:
            print_info("No emails were modified.")
            print_info(
                "You can review and clean later with: "
                "[bold]gmail-cleaner clean[/]"
            )
    else:
        print_info("No emails marked for deletion.")


if __name__ == "__main__":
    main()
