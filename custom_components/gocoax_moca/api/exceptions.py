"""Exceptions of the GoCoax client."""

from __future__ import annotations


class GoCoaxError(Exception):
    """Base class for all errors of this client."""


class GoCoaxAuthError(GoCoaxError):
    """Basic auth was rejected (HTTP 401)."""


class GoCoaxCsrfError(GoCoaxError):
    """The CSRF token is missing, or still rejected after a refresh."""
