"""Phase 3: Rich terminal preview — beautiful inbox summary and delete confirmation."""

from gmail_cleaner.database import EmailDatabase
from gmail_cleaner.ui import (
    console,
    print_section,
    print_info,
    print_step,
    format_count,
    format_size,
)
from gmail_cleaner.config import CATEGORY_COLORS, ACTIONS

from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.text import Text


def show_summary(db: EmailDatabase):
    """
    Display a comprehensive inbox summary with Rich tables.

    Shows delete candidates, keep categories, and review items
    with counts and sizes.
    """
    stats = db.get_stats()
    summary = db.get_summary()

    if stats["total"] == 0:
        print_info("No emails in database. Run [bold]scan[/] first.")
        return

    # ── Header Panel ──
    header_text = (
        f"[bold bright_white]📊 Gmail Inbox Summary[/]\n\n"
        f"[dim]Total Emails:[/]  [bold]{format_count(stats['total'])}[/]\n"
        f"[dim]Total Size:[/]    [bold]{format_size(stats['total_size'])}[/]\n"
        f"[dim]Unique Senders:[/] [bold]{format_count(stats['unique_senders'])}[/]\n"
        f"[dim]Classified:[/]    [bold]{format_count(stats['classified'])}[/] "
        f"[dim]({stats['classified'] * 100 // max(stats['total'], 1)}%)[/]"
    )

    console.print()
    console.print(
        Panel(
            header_text,
            border_style="bright_cyan",
            padding=(1, 3),
        )
    )

    # ── Separate into delete / keep / review ──
    delete_items = [s for s in summary if s["action"] == "delete"]
    keep_items = [s for s in summary if s["action"] == "keep"]
    review_items = [s for s in summary if s["action"] not in ("delete", "keep")]

    # ── Delete Candidates Table ──
    if delete_items:
        console.print()
        delete_table = Table(
            title="🗑️  [bold red]Delete Candidates[/]",
            border_style="red",
            show_lines=False,
            padding=(0, 1),
            title_justify="left",
        )
        delete_table.add_column("Category", style="bold", min_width=28)
        delete_table.add_column("Count", justify="right", style="bold red")
        delete_table.add_column("Size", justify="right", style="dim")

        total_delete = 0
        total_delete_size = 0

        for item in sorted(delete_items, key=lambda x: x["count"], reverse=True):
            cat = item["category"]
            color = CATEGORY_COLORS.get(cat, "white")
            delete_table.add_row(
                f"[{color}]{cat}[/]",
                format_count(item["count"]),
                format_size(item["total_size"]),
            )
            total_delete += item["count"]
            total_delete_size += item["total_size"]

        delete_table.add_section()
        delete_table.add_row(
            "[bold bright_white]TOTAL[/]",
            f"[bold bright_red]{format_count(total_delete)}[/]",
            f"[bold]{format_size(total_delete_size)}[/]",
        )

        console.print(delete_table)

    # ── Keep Table ──
    if keep_items:
        console.print()
        keep_table = Table(
            title="✅  [bold green]Keep (Protected)[/]",
            border_style="green",
            show_lines=False,
            padding=(0, 1),
            title_justify="left",
        )
        keep_table.add_column("Category", style="bold", min_width=28)
        keep_table.add_column("Count", justify="right", style="bold green")
        keep_table.add_column("Size", justify="right", style="dim")

        total_keep = 0
        total_keep_size = 0

        for item in sorted(keep_items, key=lambda x: x["count"], reverse=True):
            cat = item["category"]
            color = CATEGORY_COLORS.get(cat, "green")
            keep_table.add_row(
                f"[{color}]{cat}[/]  ✅",
                format_count(item["count"]),
                format_size(item["total_size"]),
            )
            total_keep += item["count"]
            total_keep_size += item["total_size"]

        keep_table.add_section()
        keep_table.add_row(
            "[bold bright_white]TOTAL[/]",
            f"[bold bright_green]{format_count(total_keep)}[/]",
            f"[bold]{format_size(total_keep_size)}[/]",
        )

        console.print(keep_table)

    # ── Review Table ──
    if review_items:
        console.print()
        review_table = Table(
            title="⚠️  [bold yellow]Needs Review[/]",
            border_style="yellow",
            show_lines=False,
            padding=(0, 1),
            title_justify="left",
        )
        review_table.add_column("Category", style="bold", min_width=28)
        review_table.add_column("Count", justify="right", style="bold yellow")
        review_table.add_column("Size", justify="right", style="dim")

        total_review = 0
        for item in sorted(review_items, key=lambda x: x["count"], reverse=True):
            cat = item["category"]
            review_table.add_row(
                f"[yellow]{cat}[/]",
                format_count(item["count"]),
                format_size(item["total_size"]),
            )
            total_review += item["count"]

        review_table.add_section()
        review_table.add_row(
            "[bold bright_white]TOTAL[/]",
            f"[bold bright_yellow]{format_count(total_review)}[/]",
            "",
        )

        console.print(review_table)

    console.print()


def show_delete_confirmation(db: EmailDatabase) -> bool:
    """
    Show detailed delete confirmation with sample emails.

    Returns:
        True if user confirms deletion, False otherwise.
    """
    summary = db.get_summary()
    delete_items = [s for s in summary if s["action"] == "delete"]

    if not delete_items:
        print_info("No emails marked for deletion.")
        return False

    total_delete = sum(item["count"] for item in delete_items)
    total_size = sum(item["total_size"] for item in delete_items)

    console.print()

    # Confirmation panel
    lines = ["[bold bright_white]The following emails will be moved to Trash:[/]\n"]

    for item in sorted(delete_items, key=lambda x: x["count"], reverse=True):
        lines.append(
            f"  [red]✓[/] [bold]{format_count(item['count'])}[/] {item['category']}"
        )

    lines.append(f"\n[dim]{'─' * 45}[/]")
    lines.append(
        f"\n  [bold]Total:[/] [bold bright_red]{format_count(total_delete)}[/] emails "
        f"([bold]{format_size(total_size)}[/])"
    )
    lines.append(
        "\n  [dim]Emails moved to Trash can be recovered for 30 days.[/]"
    )

    console.print(
        Panel(
            "\n".join(lines),
            title="[bold red]⚠️  Deletion Preview[/]",
            border_style="red",
            padding=(1, 2),
        )
    )

    # Ask for confirmation
    console.print(
        "\n  [bold yellow]?[/] Proceed with deletion? [y/N] ",
        end="",
    )
    try:
        response = input().strip().lower()
    except (KeyboardInterrupt, EOFError):
        console.print()
        return False

    return response in ("y", "yes")


def show_top_senders(db: EmailDatabase, limit: int = 15):
    """Show top email senders table."""
    senders = db.get_top_senders(limit)

    if not senders:
        return

    console.print()
    table = Table(
        title="📬  [bold]Top Senders[/]",
        border_style="cyan",
        show_lines=False,
        padding=(0, 1),
        title_justify="left",
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("Sender", style="bold", min_width=30)
    table.add_column("Email", style="dim", min_width=30)
    table.add_column("Count", justify="right", style="bold cyan")

    for i, sender in enumerate(senders, 1):
        table.add_row(
            str(i),
            sender["sender"] or "Unknown",
            sender["sender_email"],
            format_count(sender["count"]),
        )

    console.print(table)
    console.print()
