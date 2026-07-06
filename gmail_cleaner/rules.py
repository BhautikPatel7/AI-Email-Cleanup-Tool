"""Phase 2a: Rule-based email classification engine."""

import json
import re
from pathlib import Path
from typing import Optional

from gmail_cleaner.config import DEFAULT_RULES_PATH
from gmail_cleaner.database import EmailDatabase
from gmail_cleaner.ui import (
    console,
    print_success,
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
    MofNCompleteColumn,
    SpinnerColumn,
)


class RuleEngine:
    """Rule-based email classifier using pattern matching."""

    def __init__(self, rules_path: Optional[Path] = None):
        self.rules_path = rules_path or DEFAULT_RULES_PATH
        self.delete_rules = []
        self.keep_rules = []
        self._load_rules()

    def _load_rules(self):
        """Load classification rules from JSON file."""
        if not self.rules_path.exists():
            print_warning(f"Rules file not found: {self.rules_path}")
            return

        try:
            with open(self.rules_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.delete_rules = data.get("delete_rules", [])
            self.keep_rules = data.get("keep_rules", [])

            total = len(self.delete_rules) + len(self.keep_rules)
            print_info(
                f"Loaded {total} rules "
                f"({len(self.delete_rules)} delete, {len(self.keep_rules)} keep)"
            )

        except (json.JSONDecodeError, KeyError) as e:
            print_warning(f"Error loading rules: {e}")

    def classify_all(self, db: EmailDatabase):
        """
        Apply rules to all unclassified emails in the database.

        Args:
            db: EmailDatabase instance.
        """
        print_step(2, 4, "Classifying emails (rule-based)...")

        unclassified = db.get_unclassified()
        total = len(unclassified)

        if total == 0:
            print_success("All emails already classified!")
            return

        print_info(f"{format_count(total)} emails to classify")

        classified_count = 0
        updates = []

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold cyan]Classifying..."),
            BarColumn(bar_width=40),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Classifying", total=total)

            for email_row in unclassified:
                result = self.classify_email(email_row)
                if result:
                    category, action = result
                    updates.append({
                        "id": email_row["id"],
                        "category": category,
                        "source": "rule",
                        "action": action,
                    })
                    classified_count += 1

                progress.update(task, advance=1)

                # Batch database writes
                if len(updates) >= 500:
                    db.batch_update_classification(updates)
                    updates.clear()

        # Final batch write
        if updates:
            db.batch_update_classification(updates)

        remaining = total - classified_count
        print_success(
            f"Classified {format_count(classified_count)} emails via rules"
        )
        if remaining > 0:
            print_info(
                f"{format_count(remaining)} emails unclassified "
                f"(use [bold]--ai[/] for AI classification)"
            )

    def classify_email(self, email_row) -> Optional[tuple[str, str]]:
        """
        Apply rules to a single email and return classification.

        Keep rules are checked first (higher priority = safer).
        Then delete rules are checked.

        Args:
            email_row: SQLite Row object with email data.

        Returns:
            Tuple of (category, action) or None if no rule matches.
        """
        sender = (email_row["sender"] or "").lower()
        sender_email = (email_row["sender_email"] or "").lower()
        subject = (email_row["subject"] or "").lower()
        labels = (email_row["labels"] or "").upper()
        attachment_types_str = email_row["attachment_types"] or ""
        attachment_types = [
            t.strip().lower()
            for t in attachment_types_str.split(",")
            if t.strip()
        ]

        # ── Check keep rules first (safety) ──
        best_keep = None
        best_keep_priority = -1

        for rule in self.keep_rules:
            priority = rule.get("priority", 0)
            if priority <= best_keep_priority:
                continue
            if self._matches(
                rule["match"], sender, sender_email, subject, labels,
                attachment_types,
            ):
                best_keep = rule
                best_keep_priority = priority

        # ── Check delete rules ──
        best_delete = None
        best_delete_priority = -1

        for rule in self.delete_rules:
            priority = rule.get("priority", 0)
            if priority <= best_delete_priority:
                continue
            if self._matches(
                rule["match"], sender, sender_email, subject, labels,
                attachment_types,
            ):
                best_delete = rule
                best_delete_priority = priority

        # ── Resolve: keep wins on tie or higher priority ──
        if best_keep and (
            not best_delete or best_keep_priority >= best_delete_priority
        ):
            return (best_keep["category"], "keep")

        if best_delete:
            return (best_delete["category"], "delete")

        return None

    def _matches(
        self,
        match_config: dict,
        sender: str,
        sender_email: str,
        subject: str,
        labels: str,
        attachment_types: list[str],
    ) -> bool:
        """
        Check if an email matches a rule's conditions.

        For rules with multiple match criteria, ALL must match.
        Within a single criteria list (e.g. sender_contains), ANY can match.
        """
        matched_any_criteria = False

        # sender_contains: ANY of the patterns must be in sender or sender_email
        if "sender_contains" in match_config:
            patterns = match_config["sender_contains"]
            if any(p.lower() in sender_email or p.lower() in sender for p in patterns):
                matched_any_criteria = True
            else:
                return False

        # sender_regex: pattern must match sender_email
        if "sender_regex" in match_config:
            pattern = match_config["sender_regex"]
            if re.search(pattern, sender_email) or re.search(pattern, sender):
                matched_any_criteria = True
            else:
                return False

        # subject_contains: ANY of the patterns must be in subject
        if "subject_contains" in match_config:
            patterns = match_config["subject_contains"]
            subject_lower = subject.lower()
            if any(p.lower() in subject_lower for p in patterns):
                matched_any_criteria = True
            else:
                return False

        # subject_regex: pattern must match subject
        if "subject_regex" in match_config:
            pattern = match_config["subject_regex"]
            if re.search(pattern, subject, re.IGNORECASE):
                matched_any_criteria = True
            else:
                return False

        # label_contains: ANY of the labels must be present
        if "label_contains" in match_config:
            required_labels = match_config["label_contains"]
            if any(lbl.upper() in labels for lbl in required_labels):
                matched_any_criteria = True
            else:
                return False

        # attachment_types: ANY of the types must be present
        if "attachment_types" in match_config:
            required_types = match_config["attachment_types"]
            if any(t in attachment_types for t in required_types):
                matched_any_criteria = True
            else:
                return False

        return matched_any_criteria
