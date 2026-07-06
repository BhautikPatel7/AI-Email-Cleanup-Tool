"""Rich console helpers, themes, and shared UI utilities."""

from rich.console import Console
from rich.theme import Theme
from rich.panel import Panel
from rich.text import Text

# ──────────────────────────────────────────────
# Custom Theme
# ──────────────────────────────────────────────
CUSTOM_THEME = Theme({
    "info": "dim cyan",
    "success": "bold green",
    "warning": "bold yellow",
    "error": "bold red",
    "highlight": "bold magenta",
    "muted": "dim grey62",
    "header": "bold bright_white on grey23",
    "delete_cat": "bold red",
    "keep_cat": "bold green",
    "review_cat": "bold yellow",
})

console = Console(theme=CUSTOM_THEME)


# ──────────────────────────────────────────────
# Banner
# ──────────────────────────────────────────────
BANNER = """[bold bright_white]
   ██████╗ ███╗   ███╗ █████╗ ██╗██╗      
  ██╔════╝ ████╗ ████║██╔══██╗██║██║      
  ██║  ███╗██╔████╔██║███████║██║██║      
  ██║   ██║██║╚██╔╝██║██╔══██║██║██║      
  ╚██████╔╝██║ ╚═╝ ██║██║  ██║██║███████╗ 
   ╚═════╝ ╚═╝     ╚═╝╚═╝  ╚═╝╚═╝╚══════╝[/]
  [bold cyan]AI Cleaner[/] [dim]v1.0.0[/]
"""


def print_banner():
    """Print the application banner."""
    console.print(BANNER)
    console.print(
        "[dim]Smart email classification & safe cleanup[/]\n",
        justify="center",
    )


def print_success(message: str):
    """Print a success message."""
    console.print(f"  [success]✓[/] {message}")


def print_error(message: str):
    """Print an error message."""
    console.print(f"  [error]✗[/] {message}")


def print_warning(message: str):
    """Print a warning message."""
    console.print(f"  [warning]⚠[/] {message}")


def print_info(message: str):
    """Print an info message."""
    console.print(f"  [info]ℹ[/] {message}")


def print_step(step: int, total: int, message: str):
    """Print a numbered step indicator."""
    console.print(f"\n  [bold cyan]({step}/{total})[/] {message}")


def print_section(title: str, icon: str = "📋"):
    """Print a section header."""
    console.print(f"\n{icon}  [bold bright_white]{title}[/]")
    console.print(f"  [dim]{'─' * 50}[/]")


def confirm_action(message: str, default: bool = False) -> bool:
    """Rich-styled Y/N confirmation prompt."""
    suffix = "[Y/n]" if default else "[y/N]"
    console.print(f"\n  [bold yellow]?[/] {message} {suffix} ", end="")
    try:
        response = input().strip().lower()
    except (KeyboardInterrupt, EOFError):
        console.print("\n")
        return False

    if not response:
        return default
    return response in ("y", "yes")


def format_size(size_bytes: int) -> str:
    """Convert bytes to human-readable size string."""
    if size_bytes < 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def format_count(count: int) -> str:
    """Format a number with comma separators."""
    return f"{count:,}"


def make_panel(content: str, title: str, border_style: str = "cyan") -> Panel:
    """Create a styled Rich panel."""
    return Panel(
        content,
        title=f"[bold]{title}[/]",
        border_style=border_style,
        padding=(1, 2),
    )
