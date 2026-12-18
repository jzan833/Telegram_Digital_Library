"""Shared validation and safe error policies for application boundaries."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError


class DatabaseApplicationError(RuntimeError):
    """Base class for safe database failures exposed to application code."""


class DatabaseConfigurationError(DatabaseApplicationError):
    """Raised when database configuration is invalid."""


class DatabaseConflictError(DatabaseApplicationError):
    """Raised when a database constraint rejects a requested change."""


class DatabaseUnavailableError(DatabaseApplicationError):
    """Raised when the database cannot complete an operation."""


class DatabaseOperationError(DatabaseApplicationError):
    """Raised for a database failure without exposing driver details."""


class RecordNotFoundError(DatabaseApplicationError):
    """Raised when an owner-scoped record does not exist."""


class TransactionRequiredError(DatabaseApplicationError):
    """Raised when a multi-table operation is called outside a transaction."""


class OwnershipViolationError(DatabaseApplicationError):
    """Raised when a repository owner differs from the bound session owner."""


class ProtectedCategoryError(DatabaseApplicationError):
    """Raised when a system category such as Inbox cannot be changed."""


MAX_SEARCH_QUERY_LENGTH = 200


def require_owner_telegram_user_id(owner_telegram_user_id: int) -> int:
    """Validate and return the authenticated Telegram user ID."""
    if isinstance(owner_telegram_user_id, bool) or not isinstance(owner_telegram_user_id, int):
        raise ValueError("owner Telegram user ID must be an integer")
    if owner_telegram_user_id <= 0:
        raise ValueError("owner Telegram user ID must be positive")
    return owner_telegram_user_id


def require_uuid(value: UUID | str, field_name: str = "ID") -> UUID:
    """Convert an identifier to UUID without allowing arbitrary SQL input."""
    if isinstance(value, UUID):
        return value
    try:
        return UUID(value)
    except (AttributeError, ValueError) as error:
        raise ValueError(f"{field_name} must be a valid UUID") from error


def require_pagination(limit: int, offset: int) -> tuple[int, int]:
    """Validate bounded pagination values used by owner-scoped list queries."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must not be negative")
    return limit, offset


def require_search_query(query: str) -> str:
    """Normalize a bounded search query before database access."""
    normalized = query.strip()
    if not normalized:
        raise ValueError("search query must not be empty")
    if len(normalized) > MAX_SEARCH_QUERY_LENGTH:
        raise ValueError("search query is too long")
    return normalized


def translate_database_error(error: SQLAlchemyError) -> DatabaseApplicationError:
    """Map driver/SQLAlchemy failures to messages safe for application callers."""
    if isinstance(error, IntegrityError):
        return DatabaseConflictError("The database rejected this operation.")
    if isinstance(error, DBAPIError):
        return DatabaseUnavailableError("The database is temporarily unavailable.")
    return DatabaseOperationError("The database operation could not be completed.")
