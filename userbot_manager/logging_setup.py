"""Structured logging setup. Each account logs under ``ubm.<account>``."""
from __future__ import annotations

import logging


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging once with a readable, prefixed format."""
    logging.basicConfig(
        level=getattr(logging, str(level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # Telethon is chatty at INFO; keep it at WARNING unless we're debugging.
    logging.getLogger("telethon").setLevel(logging.WARNING)


def account_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"ubm.{name}")
