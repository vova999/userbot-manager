"""Dedup store so a single post isn't answered twice by one account."""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Tuple


class SeenStore:
    """Bounded LRU set of (account, chat_id, message_id) keys."""

    def __init__(self, maxsize: int = 10_000):
        self._maxsize = maxsize
        self._seen: "OrderedDict[Tuple[str, Any, Any], None]" = OrderedDict()

    def already(self, account_name: str, chat_id: Any, message_id: Any) -> bool:
        """Return True if this key was seen before; record it and return False otherwise."""
        key = (account_name, chat_id, message_id)
        if key in self._seen:
            self._seen.move_to_end(key)
            return True
        self._seen[key] = None
        if len(self._seen) > self._maxsize:
            self._seen.popitem(last=False)
        return False
