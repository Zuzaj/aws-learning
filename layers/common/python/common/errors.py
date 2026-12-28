"""Errors the handlers raise on purpose. @handle_errors maps each one to an HTTP status."""


class ValidationError(ValueError):
    """The client sent something invalid -> 400."""


class NotFoundError(Exception):
    """The product does not exist -> 404."""


class ConflictError(Exception):
    """The request clashes with the current state (duplicate id, stale version) -> 409."""
