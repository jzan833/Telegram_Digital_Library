"""Safe domain errors raised while classifying Telegram messages."""


class ContentIngestionError(ValueError):
    """Base error for content that cannot be saved."""


class ProtectedContentError(ContentIngestionError):
    """Telegram marked the message as protected from saving or forwarding."""


class UnsupportedContentError(ContentIngestionError):
    """The message does not contain a supported Telegram content type."""


class MissingOwnerError(ContentIngestionError):
    """The update did not contain a Telegram user to own the library item."""


class TelegramDeliveryError(RuntimeError):
    """Telegram rejected or could not complete a resend request."""


class StaleInteractionError(RuntimeError):
    """A user action refers to an expired or no-longer-available UI state."""
