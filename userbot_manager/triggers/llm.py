"""LLM-based trigger/responder seam (STUB).

These are the hooks for *semantic* matching and generation — e.g. "is this post
about a football match?" and "write a unique prediction in this persona's voice".
They are registered so config can reference ``type: llm`` / ``type: llm_match``,
but the actual model call is left for you to wire up (Claude/OpenAI/local).

Fill in ``_classify`` / ``_generate`` below. The shape mirrors
FootballPredictionResponder in builtin.py: receive the event + account, return
a bool (trigger) or a list[Action] (responder), varied per account.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .base import Action, Responder, Trigger, register_responder, register_trigger


@register_trigger("llm_match")
class LLMTrigger(Trigger):
    """Semantic match. E.g. prompt: 'Does this message announce a football match?'"""

    def __init__(self, prompt: str, model: str = "claude-opus-4-8"):
        self.prompt = prompt
        self.model = model

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "LLMTrigger":
        return cls(prompt=params["prompt"], model=params.get("model", "claude-opus-4-8"))

    async def matches(self, event) -> bool:
        raise NotImplementedError(
            "LLMTrigger is a stub — wire up your model in triggers/llm.py:_classify "
            "(e.g. call the Anthropic API with self.prompt and event.raw_text)."
        )


@register_responder("llm")
class LLMResponder(Responder):
    """Generate per-account text via an LLM. Vary the prompt with account.persona
    so each account produces a distinct answer."""

    def __init__(self, prompt: str, model: str = "claude-opus-4-8"):
        self.prompt = prompt
        self.model = model

    @classmethod
    def from_config(cls, params: Dict[str, Any]) -> "LLMResponder":
        return cls(prompt=params["prompt"], model=params.get("model", "claude-opus-4-8"))

    async def respond(self, event, account) -> List[Action]:
        raise NotImplementedError(
            "LLMResponder is a stub — wire up your model in triggers/llm.py:_generate. "
            "Build the prompt from self.prompt + account.persona + event.raw_text, "
            "call the model, and return [Action(kind='reply', text=generated)]."
        )
