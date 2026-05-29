"""Trigger + responder plugin system."""
from __future__ import annotations

from .base import (
    Action,
    Responder,
    Rule,
    Trigger,
    RESPONDER_REGISTRY,
    TRIGGER_REGISTRY,
    build_rules,
)

# Import for side effects: registering builtin/stub triggers and responders.
from . import builtin  # noqa: F401
from . import llm  # noqa: F401

__all__ = [
    "Action",
    "Responder",
    "Rule",
    "Trigger",
    "RESPONDER_REGISTRY",
    "TRIGGER_REGISTRY",
    "build_rules",
]
