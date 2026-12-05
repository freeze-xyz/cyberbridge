"""Validation shared by domain models and adapter boundaries."""

import re

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}", re.ASCII)


def identifier(value: object, name: str) -> None:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be a lowercase identifier of up to 64 characters")


def text(value: object, name: str, limit: int = 240) -> None:
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not value.strip()
        or not value.isprintable()
    ):
        raise ValueError(f"{name} must be nonblank printable text of up to {limit} characters")


def enum_value(value: object, expected: type, name: str) -> None:
    if not isinstance(value, expected):
        raise ValueError(f"{name} must be a {expected.__name__}")


def identifiers(values: object, name: str, limit: int = 50) -> None:
    if not isinstance(values, tuple) or len(values) > limit:
        raise ValueError(f"{name} must be a tuple of up to {limit} identifiers")
    for value in values:
        identifier(value, name)
    if len(values) != len(set(values)):
        raise ValueError(f"{name} must contain unique identifiers")
