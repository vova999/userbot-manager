"""Built-in triggers and responders, constructable from YAML config.

Triggers
  - regex:    matches a regular expression against the message text
  - keyword:  matches if any/all of the listed keywords appear
  - func:     matches via a dotted-path callable ``module:function``
Combinators (``any_of`` / ``all_of``) compose sub-triggers.

Responders
  - static:   pick one of N preset variants, deterministically per account
  - callable: delegate to a dotted-path ``module:function(event, account)``
  - football_prediction: worked example — a different scoreline/tone per account
"""
from __future__ import annotations

import importlib
import inspect
import random
import re
from typing import Any, Callable, Dict, List, Optional

from .base import (
    Action,
    Responder,
    Trigger,
    register_responder,
    register_trigger,
)


def _resolve_dotted(path: str) -> Callable:
    """Resolve ``package.module:function`` (or ``package.module.function``)."""
    if ":" in path:
        module_name, attr = path.split(":", 1)
    else:
        module_name, attr = path.rsplit(".", 1)
    module = importlib.import_module(module_name)
    return getattr(module, attr)


async def _maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


# --------------------------------------------------------------------------- #
# Triggers
# --------------------------------------------------------------------------- #
@register_trigger("regex")
class RegexTrigger(Trigger):
    def __init__(self, pattern: str, ignore_case: bool = True):
        flags = re.IGNORECASE if ignore_case else 0
        self._re = re.compile(pattern, flags)

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "RegexTrigger":
        return cls(pattern=params["pattern"], ignore_case=params.get("ignore_case", True))

    async def matches(self, event) -> bool:
        return bool(self._re.search(event.raw_text or ""))


@register_trigger("keyword")
class KeywordTrigger(Trigger):
    def __init__(self, any: Optional[List[str]] = None, all: Optional[List[str]] = None):
        self._any = [w.lower() for w in (any or [])]
        self._all = [w.lower() for w in (all or [])]
        if not self._any and not self._all:
            raise ValueError("keyword trigger needs 'any' and/or 'all'.")

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "KeywordTrigger":
        return cls(any=params.get("any"), all=params.get("all"))

    async def matches(self, event) -> bool:
        text = (event.raw_text or "").lower()
        if self._all and not all(w in text for w in self._all):
            return False
        if self._any and not any(w in text for w in self._any):
            return False
        return True


@register_trigger("func")
class FuncTrigger(Trigger):
    """Escape hatch: arbitrary ``fn(event) -> bool`` (sync or async)."""

    def __init__(self, path: str):
        self._fn = _resolve_dotted(path)

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "FuncTrigger":
        return cls(path=params["path"])

    async def matches(self, event) -> bool:
        return bool(await _maybe_await(self._fn(event)))


@register_trigger("any_of")
class AnyOf(Trigger):
    def __init__(self, triggers: List[Trigger]):
        self._triggers = triggers

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "AnyOf":
        from .base import _build_trigger
        return cls([_build_trigger(t) for t in params["triggers"]])

    async def matches(self, event) -> bool:
        for t in self._triggers:
            if await t.matches(event):
                return True
        return False


@register_trigger("all_of")
class AllOf(Trigger):
    def __init__(self, triggers: List[Trigger]):
        self._triggers = triggers

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "AllOf":
        from .base import _build_trigger
        return cls([_build_trigger(t) for t in params["triggers"]])

    async def matches(self, event) -> bool:
        for t in self._triggers:
            if not await t.matches(event):
                return False
        return True


# --------------------------------------------------------------------------- #
# Responders
# --------------------------------------------------------------------------- #
def _account_rng(account, salt: str = "") -> random.Random:
    """Deterministic per-account RNG: stable for one account, distinct across accounts."""
    return random.Random(f"{account.name}:{account.persona}:{account.index}:{salt}")


@register_responder("static")
class StaticResponder(Responder):
    """Reply with one of N variants, chosen deterministically by account index."""

    def __init__(self, variants: List[str]):
        if not variants:
            raise ValueError("static responder needs a non-empty 'variants' list.")
        self._variants = variants

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "StaticResponder":
        return cls(variants=params["variants"])

    async def respond(self, event, account) -> List[Action]:
        text = self._variants[account.index % len(self._variants)]
        return [Action(kind="reply", text=text)]


@register_responder("callable")
class CallableResponder(Responder):
    """Delegate to ``fn(event, account) -> str | list[Action]`` (sync or async)."""

    def __init__(self, path: str):
        self._fn = _resolve_dotted(path)

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "CallableResponder":
        return cls(path=params["path"])

    async def respond(self, event, account) -> List[Action]:
        result = await _maybe_await(self._fn(event, account))
        if isinstance(result, str):
            return [Action(kind="reply", text=result)]
        if isinstance(result, Action):
            return [result]
        return list(result)


@register_responder("football_prediction")
class FootballPredictionResponder(Responder):
    """Worked example. Parses team names from the post and produces a prediction
    whose scoreline + tone vary per account (seeded by persona/index), so every
    bot answers differently and organically.

    This is intentionally rule-based (no external API). To use an LLM instead,
    see triggers/llm.py and switch the rule's responder type to 'llm'.
    """

    # "Team A vs Team B" / "Team A - Team B" / "Team A x Team B"
    _VS = re.compile(
        r"([A-Z][\w .&'-]{1,30}?)\s*(?:vs\.?|v\.?|x|[-–—])\s*([A-Z][\w .&'-]{1,30})",
        re.IGNORECASE,
    )

    _TONES = {
        "aggressive": ["Lock it in 🔒", "No doubt about it", "Easy money 💰", "Calling it now"],
        "cautious": ["Could go either way, but", "Leaning towards", "Risky, yet", "My gut says"],
        "default": ["I think", "Prediction:", "My call:", "Going with"],
    }

    def __init__(self, max_goals: int = 4):
        self._max_goals = max_goals

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "FootballPredictionResponder":
        return cls(max_goals=params.get("max_goals", 4))

    def _teams(self, text: str):
        m = self._VS.search(text or "")
        if not m:
            return None, None
        return m.group(1).strip(), m.group(2).strip()

    async def respond(self, event, account) -> List[Action]:
        rng = _account_rng(account, salt="football")
        home, away = self._teams(event.raw_text or "")
        tones = self._TONES.get(account.persona, self._TONES["default"])
        tone = rng.choice(tones)

        h, a = rng.randint(0, self._max_goals), rng.randint(0, self._max_goals)
        if home and away:
            scoreline = f"{home} {h}-{a} {away}"
        else:
            scoreline = f"{h}-{a}"

        return [Action(kind="reply", text=f"{tone}: {scoreline} ⚽")]
