from typing import override

from pydantic import EmailStr, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .exceptions import MissingOpenAIAPIKey


class SecretApiKey(SecretStr):
    """Secret API key."""

    @override
    def _display(self) -> str:
        """Masked secret API key."""
        if self._secret_value is None:  # pyright: ignore[reportUnnecessaryComparison]
            return "****empty****"
        return self._secret_value[:4] + "****" + self._secret_value[-4:]


class SecretBudgetId(SecretStr):
    """Secret Budget ID."""

    @override
    def _display(self) -> str:
        """Masked secret Budget ID."""
        if self._secret_value is None:  # pyright: ignore[reportUnnecessaryComparison]
            return "****empty****"
        return self._secret_value[:4] + "****" + self._secret_value[-4:]


class Settings(BaseSettings):
    """Settings configuration for project."""

    model_config: SettingsConfigDict = SettingsConfigDict(  # pyright: ignore[reportIncompatibleVariableOverride]
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )

    ynab_api_key: SecretApiKey
    ynab_budget_id: SecretBudgetId
    amazon_user: EmailStr
    amazon_password: SecretStr
    openai_api_key: SecretApiKey | None = None

    #: Kept for backward compatibility with existing .env files. No longer used
    #: for selection or completion; superseded by `ynab_payee_name` and the
    #: flag-based marker (`yna_processed_flag_color`).
    ynab_payee_name_to_be_processed: str = "Amazon - Needs Memo"
    ynab_payee_name_processing_completed: str = "Amazon"

    #: Name of the YNAB payee to select for Amazon transaction memo matching.
    #: A transaction is selectable iff its payee name equals this value AND
    #: its flag_color is null.
    ynab_payee_name: str = "Amazon"

    #: Flag color set on a YNAB transaction's flag_color field once its memo
    #: has been written. This is the sole "processed" marker; unlike the old
    #: payee-flip mechanism, the payee itself is never changed.
    yna_processed_flag_color: str = "green"

    ynab_use_markdown: bool = False
    use_ai_summarization: bool = False
    suppress_partial_order_warning: bool = False

    #: Maximum number of days a YNAB transaction date and an Amazon transaction
    #: date may differ by and still be considered a match.
    match_date_tolerance_days: int = 3

    #: Skip all interactive `Confirm.ask` prompts (non-interactive/cron mode).
    assume_yes: bool = Field(default=False, validation_alias="YNA_ASSUME_YES")

    #: Run the full pipeline and report planned changes, but write nothing to YNAB.
    dry_run: bool = Field(default=False, validation_alias="YNA_DRY_RUN")

    #: Optional path to also log to a file, in addition to stderr.
    log_file: str | None = Field(default=None, validation_alias="YNA_LOG_FILE")

    @model_validator(mode="after")
    def validate_settings(self) -> "Settings":
        """Validate that OpenAI API key is present when AI summarization is enabled."""
        if self.use_ai_summarization and self.openai_api_key is None:
            raise MissingOpenAIAPIKey("OpenAI API key is required when AI summarization is enabled")
        return self


settings = Settings()  # pyright: ignore[reportCallIssue]
