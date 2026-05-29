"""Core abstractions: Trigger (matcher), Responder (action producer), Rule.

A ``Rule`` binds a Trigger to a Responder over a set of chats. Triggers and
responders are registered by string name so they can be built from YAML config.
Both ``matches`` and ``respond`` are async so plugins can do network/LLM calls.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Type


@dataclass
class Action:
    """A single intended outbound action. All sends go through SafetyGateway."""

    kind: str = "reply"            # "reply" | "respond" | "forward" | "notify"
    text: Optional[str] = None
    file: Optional[str] = None
    to_chat: Optional[Any] = None  # target for "forward"/"notify"; defaults to event chat


class Trigger(ABC):
    """Decides whether an incoming event should fire a rule."""

    @abstractmethod
    async def matches(self, event) -> bool:  # pragma: no cover - interface
        ...


class Responder(ABC):
    """Produces the actions an account takes when its rule fires.

    Implementations MUST vary their output per account (use ``account.persona``
    and ``account.index``) so multiple accounts don't post identical text.
    """

    @abstractmethod
    async def respond(self, event, account) -> List[Action]:  # pragma: no cover - interface
        ...


@dataclass
class Rule:
    name: str
    trigger: Trigger
    responder: Responder
    chats: List[Any] = field(default_factory=list)
    enabled: bool = True


# Config ``type`` name -> class. Constructed via ``from_config`` classmethods.
TRIGGER_REGISTRY: Dict[str, Type[Trigger]] = {}
RESPONDER_REGISTRY: Dict[str, Type[Responder]] = {}


def register_trigger(name: str) -> Callable[[Type[Trigger]], Type[Trigger]]:
    def deco(cls: Type[Trigger]) -> Type[Trigger]:
        TRIGGER_REGISTRY[name] = cls
        return cls
    return deco


def register_responder(name: str) -> Callable[[Type[Responder]], Type[Responder]]:
    def deco(cls: Type[Responder]) -> Type[Responder]:
        RESPONDER_REGISTRY[name] = cls
        return cls
    return deco


def _build_trigger(spec: Dict[str, Any]) -> Trigger:
    type_name = spec.get("type")
    if type_name not in TRIGGER_REGISTRY:
        raise ValueError(
            f"Unknown trigger type {type_name!r}. "
            f"Known: {sorted(TRIGGER_REGISTRY)}"
        )
    cls = TRIGGER_REGISTRY[type_name]
    params = {k: v for k, v in spec.items() if k != "type"}
    return cls.from_config(params)  # type: ignore[attr-defined]


def _build_responder(spec: Dict[str, Any]) -> Responder:
    type_name = spec.get("type")
    if type_name not in RESPONDER_REGISTRY:
        raise ValueError(
            f"Unknown responder type {type_name!r}. "
            f"Known: {sorted(RESPONDER_REGISTRY)}"
        )
    cls = RESPONDER_REGISTRY[type_name]
    params = {k: v for k, v in spec.items() if k != "type"}
    return cls.from_config(params)  # type: ignore[attr-defined]


def build_rules(rule_configs) -> List[Rule]:
    """Build Rule objects from a list of RuleConfig (see config.py)."""
    rules: List[Rule] = []
    for rc in rule_configs:
        rules.append(
            Rule(
                name=rc.name,
                trigger=_build_trigger(rc.trigger),
                responder=_build_responder(rc.responder),
                chats=rc.chats,
                enabled=rc.enabled,
            )
        )
    return rules
