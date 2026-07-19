from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from loguru import logger
from pydantic import BaseModel, Field
from rich.console import Console
from rich.prompt import Confirm

from ynamazon.amazon_transactions import (
    AmazonConfig,
    AmazonTransactionRetriever,
    locate_amazon_transaction_by_amount,
)
from ynamazon.exceptions import YnabSetupError
from ynamazon.settings import settings
from ynamazon.ynab_memo import process_memo
from ynamazon.ynab_transactions import default_configuration as ynab_configuration
from ynamazon.ynab_transactions import (
    get_ynab_transactions,
    markdown_formatted_link,
    markdown_formatted_title,
    update_ynab_transaction,
)

try:
    from ynamazon.ynab_memo import process_memo
except ImportError:
    pass

if TYPE_CHECKING:
    from ynab.configuration import Configuration


# Sentinel distinguishing "never configured" from "configured with no file" (None).
_UNCONFIGURED = object()
_configured_log_file: object = _UNCONFIGURED


def configure_logging(log_file: str | None = None) -> None:
    """Configures loguru sinks.

    stderr logging is loguru's default behavior and needs no setup. This adds
    an optional file sink on top of it, controlled by `settings.log_file`
    (env `YNA_LOG_FILE`). Idempotent: calling it again with the same
    effective file path is a no-op, so it's safe to call at the top of
    `process_transactions()` on every run.

    Args:
        log_file: Path to a log file. Falls back to `settings.log_file` if not given.
    """
    global _configured_log_file
    effective_log_file = settings.log_file if log_file is None else log_file
    if effective_log_file == _configured_log_file:
        return
    if effective_log_file:
        logger.add(effective_log_file, level="DEBUG", rotation="10 MB", retention=5, enqueue=True)
    _configured_log_file = effective_log_file


class MultiLineText(BaseModel):
    """A class to handle multi-line text."""

    lines: list[str] = Field(default_factory=list)

    @override
    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return "\n".join(self.lines)

    def append(self, line: str) -> None:
        """Appends a line to the text."""
        self.lines.append(line)


@dataclass
class ProcessSummary:
    """Counters describing the outcome of a `process_transactions()` run.

    Used both for the end-of-run log summary and to make behavior
    programmatically verifiable in tests.
    """

    matched: int = 0
    updated: int = 0
    skipped_no_match: int = 0
    skipped_date: int = 0

    def log_summary(self) -> None:
        """Logs the standard end-of-run summary line."""
        logger.info(
            f"matched={self.matched} updated={self.updated} "
            f"skipped_no_match={self.skipped_no_match} skipped_date={self.skipped_date}"
        )


# TODO: reduce complexity of this function
def process_transactions(  # noqa: C901
    amazon_config: AmazonConfig | None = None,
    ynab_config: "Configuration | None" = None,
    budget_id: str | None = None,
    force_refresh_amazon: bool = False,
    assume_yes: bool | None = None,
    dry_run: bool | None = None,
) -> ProcessSummary:
    """Match YNAB transactions to Amazon Transactions and optionally update YNAB Memos.

    Args:
        amazon_config: Amazon session configuration.
        ynab_config: YNAB API configuration.
        budget_id: YNAB budget ID.
        force_refresh_amazon: Bypass the Amazon transaction cache.
        assume_yes: Skip all interactive prompts. Falls back to
            `settings.assume_yes` (env `YNA_ASSUME_YES`) if not given.
        dry_run: Run the full pipeline but write nothing to YNAB. Falls back to
            `settings.dry_run` (env `YNA_DRY_RUN`) if not given.

    Returns:
        ProcessSummary: Counters describing what happened during the run.
    """
    configure_logging()

    amazon_config = amazon_config or AmazonConfig()
    ynab_config = ynab_config or ynab_configuration
    budget_id = budget_id or settings.ynab_budget_id.get_secret_value()
    assume_yes = settings.assume_yes if assume_yes is None else assume_yes
    dry_run = settings.dry_run if dry_run is None else dry_run
    tolerance_days = settings.match_date_tolerance_days

    console = Console()
    summary = ProcessSummary()

    try:
        ynab_trans, _amazon_payee = get_ynab_transactions(
            configuration=ynab_config, budget_id=budget_id
        )
    except YnabSetupError:
        console.print("[bold red]No matching Transactions found in YNAB. Exiting.[/]")
        summary.log_summary()
        return summary

    console.print("[cyan]Starting search for Amazon transactions...[/]")
    amazon_trans = AmazonTransactionRetriever(
        amazon_config=amazon_config, force_refresh_amazon=force_refresh_amazon
    ).get_amazon_transactions()

    console.print(f"[green]{len(amazon_trans)} Amazon transactions retrieved successfully.[/]")

    console.print("[cyan]Starting to look for matching transactions...[/]")
    for ynab_tran in ynab_trans:
        console.print(
            f"[cyan]Looking for an Amazon Transaction that matches this YNAB transaction:[/] {ynab_tran.var_date} ${ynab_tran.amount / -1000:.2f}"
        )
        # because YNAB uses "milliunits" for amounts, we need to convert to dollars
        logger.debug(f"YNAB transaction amount [dollars]: {ynab_tran.amount_decimal}")
        amazon_tran_index = locate_amazon_transaction_by_amount(
            amazon_trans=amazon_trans, amount=ynab_tran.amount_decimal
        )
        if amazon_tran_index is None:
            console.print("[bold yellow]**** Could not find a matching Amazon Transaction![/]")
            summary.skipped_no_match += 1
            continue

        amazon_tran = amazon_trans[amazon_tran_index]
        console.print(
            f"[green]Matching Amazon Transaction:[/] {amazon_tran.completed_date} ${amazon_tran.transaction_total:.2f}"
        )

        date_delta_days = abs((amazon_tran.completed_date - ynab_tran.var_date).days)
        if date_delta_days > tolerance_days:
            console.print(
                f"[yellow]**** The dates don't match! YNAB: {ynab_tran.var_date} Amazon: {amazon_tran.completed_date} "
                f"(off by {date_delta_days} days, tolerance is {tolerance_days} days)[/]"
            )
            if assume_yes:
                logger.warning(
                    "Skipping transaction: date mismatch beyond tolerance "
                    f"(YNAB {ynab_tran.var_date} vs Amazon {amazon_tran.completed_date}, "
                    f"{date_delta_days}d > {tolerance_days}d tolerance); ynab_transaction_id={ynab_tran.id}"
                )
                summary.skipped_date += 1
                continue

            continue_match = Confirm.ask(
                "[bold red]Continue matching this transaction anyway?[/]",
                console=console,
            )
            if not continue_match:
                console.print("[yellow]Skipping this transaction...[/]")
                summary.skipped_date += 1
                continue
            else:
                _ = amazon_trans.pop(amazon_tran_index)
                console.log("Removing matched transaction from search")

        summary.matched += 1

        # Defensive rule for non-interactive runs only: never overwrite an existing
        # memo without a human in the loop. Interactive mode keeps the original
        # behavior of prompting the user via the memo-update Confirm.ask below.
        if assume_yes and ynab_tran.memo:
            logger.warning(
                "Skipping transaction: YNAB transaction already has a memo "
                f"(never overwriting an existing memo); ynab_transaction_id={ynab_tran.id}"
            )
            console.print(
                "[yellow]**** YNAB transaction already has a memo. Skipping to avoid overwriting it.[/]"
            )
            continue

        memo = MultiLineText()
        if amazon_tran.transaction_total != amazon_tran.order_total:
            memo.append(
                f"-This transaction doesn't represent the entire order. The order total is ${amazon_tran.order_total:.2f}-"
            )
        if len(amazon_tran.items) > 1:
            memo.append("**Items**")
            for i, item in enumerate(amazon_tran.items, start=1):
                memo.append(f"{i}. {markdown_formatted_title(item.title, item.link)}")
        elif len(amazon_tran.items) == 1:
            item = amazon_tran.items[0]
            memo.append(f"- {markdown_formatted_title(item.title, item.link)}")

        memo.append(
            markdown_formatted_link(f"\nOrder #{amazon_tran.order_number}", amazon_tran.order_link)
        )

        console.print("[bold u green]Memo:[/]")
        console.print(str(memo))

        # Only use the AI processing if OpenAI is installed
        if "process_memo" in globals():
            memo = process_memo(str(memo))

        console.print("[bold u green]Processed Memo:[/]")
        console.print(memo)

        if assume_yes:
            update_transaction = True
        else:
            update_transaction = Confirm.ask(
                "[bold cyan]Update YNAB transaction memo?[/]", console=console
            )
        if not update_transaction:
            console.print("[yellow]Skipping YNAB transaction update...[/]\n\n")
            console.print("[cyan i]Memo Preview[/]:")
            console.print(str(memo))
            continue

        summary.updated += 1

        if dry_run:
            console.print(
                "[cyan]Dry run: would update YNAB transaction memo and set "
                f"flag_color={settings.yna_processed_flag_color} (no write performed).[/]"
            )
            console.print(str(memo))
        else:
            console.print("[green]Updating YNAB transaction memo...[/]")
            update_ynab_transaction(
                transaction=ynab_tran,
                memo=memo,
            )
        console.print("\n\n")

    summary.log_summary()
    return summary


if __name__ == "__main__":
    process_transactions()
