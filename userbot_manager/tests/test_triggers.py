"""Tests for triggers + responders (no network)."""
from __future__ import annotations

import asyncio

import pytest

from userbot_manager.config import RuleConfig
from userbot_manager.triggers import build_rules
from userbot_manager.triggers.builtin import (
    FootballPredictionResponder,
    KeywordTrigger,
    RegexTrigger,
)


class FakeEvent:
    def __init__(self, text):
        self.raw_text = text
        self.text = text
        self.chat_id = "c1"
        self.id = 1


class FakeAccount:
    def __init__(self, name, persona, index):
        self.name = name
        self.persona = persona
        self.index = index


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# -- triggers --------------------------------------------------------------- #
def test_keyword_any_matches():
    t = KeywordTrigger(any=["match", "vs"])
    assert run(t.matches(FakeEvent("Big match tonight"))) is True
    assert run(t.matches(FakeEvent("nothing here"))) is False


def test_keyword_all_requires_all():
    t = KeywordTrigger(all=["match", "tonight"])
    assert run(t.matches(FakeEvent("match tonight"))) is True
    assert run(t.matches(FakeEvent("match tomorrow"))) is False


def test_regex_case_insensitive():
    t = RegexTrigger(pattern=r"\bvs\b")
    assert run(t.matches(FakeEvent("Arsenal VS Chelsea"))) is True
    assert run(t.matches(FakeEvent("nope"))) is False


# -- responders: per-account variation -------------------------------------- #
def test_football_predictions_differ_per_account():
    r = FootballPredictionResponder()
    event = FakeEvent("Tonight: Arsenal vs Chelsea kick off 20:00")
    accounts = [
        FakeAccount("alice", "aggressive", 0),
        FakeAccount("bob", "cautious", 1),
        FakeAccount("carol", "default", 2),
    ]
    texts = [run(r.respond(event, a))[0].text for a in accounts]
    assert all("Arsenal" in t and "Chelsea" in t for t in texts)
    assert len(set(texts)) == len(texts), f"expected distinct predictions, got {texts}"


def test_football_prediction_is_deterministic_per_account():
    r = FootballPredictionResponder()
    event = FakeEvent("Liverpool vs Everton match")
    acct = FakeAccount("alice", "aggressive", 0)
    first = run(r.respond(event, acct))[0].text
    second = run(r.respond(event, acct))[0].text
    assert first == second  # stable for the same account


# -- config-driven build ---------------------------------------------------- #
def test_build_rules_from_config():
    rcs = [
        RuleConfig(
            name="football",
            trigger={"type": "keyword", "any": ["match", "vs"]},
            responder={"type": "football_prediction"},
            chats=["@x"],
        )
    ]
    rules = build_rules(rcs)
    assert len(rules) == 1
    assert run(rules[0].trigger.matches(FakeEvent("a match"))) is True
