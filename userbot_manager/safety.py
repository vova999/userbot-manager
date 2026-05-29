"""Anti-ban safety layer. Every outbound action funnels through SafetyGateway.

Responsibilities (and why each matters for an automated userbot):
  * human-like randomized delay before sending (avoid instant-reply bot signal)
  * stagger across accounts (index * stagger_seconds) so N bots don't reply at once
  * per-chat cooldown (don't spam the same chat)
  * per-account hourly send cap (token-bucket-ish sliding window)
  * optional "typing..." action for realism
  * content-variation guard: skip a send if an identical text was just posted to
    the same chat by another account (nudges responders toward variety)
  * FloodWait handling is delegated to Telethon (flood_sleep_threshold).

No handler should call event.reply() directly — always go through here.
"""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, List, Optional

from .triggers.base import Action


class SharedSafetyState:
    """State shared across all accounts (for cross-account content dedup)."""

    def __init__(self, recent_per_chat: int = 20):
        self._recent_per_chat = recent_per_chat
        self._recent_texts: Dict[Any, Deque[str]] = defaultdict(
            lambda: deque(maxlen=recent_per_chat)
        )

    def text_recently_posted(self, chat_id: Any, text: str) -> bool:
        return text in self._recent_texts[chat_id]

    def record_text(self, chat_id: Any, text: str) -> None:
        self._recent_texts[chat_id].append(text)


class SafetyGateway:
    def __init__(self, account, defaults, shared: SharedSafetyState, clock=time.monotonic):
        self.account = account
        self.d = defaults
        self.shared = shared
        self._clock = clock
        self._last_send_per_chat: Dict[Any, float] = {}
        self._send_times: Deque[float] = deque()  # monotonic timestamps, last hour

    # -- guards ------------------------------------------------------------- #
    def _cooldown_ok(self, chat_id: Any) -> bool:
        last = self._last_send_per_chat.get(chat_id)
        if last is None:
            return True
        return (self._clock() - last) >= self.d.chat_cooldown

    def _rate_limit_ok(self) -> bool:
        cutoff = self._clock() - 3600.0
        while self._send_times and self._send_times[0] < cutoff:
            self._send_times.popleft()
        return len(self._send_times) < self.d.max_sends_per_hour

    def _human_delay_seconds(self, rng) -> float:
        base = rng.uniform(self.d.min_reply_delay, self.d.max_reply_delay)
        return base + self.account.index * self.d.stagger_seconds

    @staticmethod
    def _typing_seconds(text: str) -> float:
        # ~ human typing speed, clamped to a sane range
        return max(1.0, min(8.0, len(text or "") / 25.0))

    # -- main entry --------------------------------------------------------- #
    async def perform(
        self,
        event,
        actions: List[Action],
        rule_name: str,
        dry_run: bool = False,
        rng=None,
    ) -> None:
        import random

        log = self.account.log
        rng = rng or random.Random(f"{self.account.name}:{event.chat_id}:{event.id}")
        chat_id = event.chat_id

        if dry_run:
            for a in actions:
                log.info("[dry-run] rule=%s would %s: %r", rule_name, a.kind, a.text)
            return

        if not self._cooldown_ok(chat_id):
            log.info("rule=%s skipped: chat %s on cooldown", rule_name, chat_id)
            return
        if not self._rate_limit_ok():
            log.info("rule=%s skipped: hourly send cap reached", rule_name)
            return

        delay = self._human_delay_seconds(rng)
        log.info("rule=%s matched in chat %s; waiting %.1fs before reply", rule_name, chat_id, delay)
        await asyncio.sleep(delay)

        for a in actions:
            await self._dispatch(event, a, rule_name)

    async def _dispatch(self, event, action: Action, rule_name: str) -> None:
        log = self.account.log
        client = self.account.client
        chat_id = event.chat_id

        if action.text and action.kind in ("reply", "respond"):
            if self.shared.text_recently_posted(chat_id, action.text):
                log.info(
                    "rule=%s skipped send: identical text already posted to chat %s "
                    "(vary your responder output)", rule_name, chat_id,
                )
                return
            if self.d.use_typing_action:
                try:
                    async with client.action(chat_id, "typing"):
                        await asyncio.sleep(self._typing_seconds(action.text))
                except Exception:  # typing is best-effort; never block the send
                    pass

        try:
            await self._send(event, action)
        except Exception as exc:  # FloodWait>threshold etc. bubble here
            log.warning("rule=%s send failed (%s): %s", rule_name, action.kind, exc)
            return

        self._mark_sent(chat_id, action)
        log.info("rule=%s sent %s to chat %s", rule_name, action.kind, chat_id)

    async def _send(self, event, action: Action):
        client = self.account.client
        if action.kind == "reply":
            return await event.reply(action.text, file=action.file)
        if action.kind == "respond":
            return await event.respond(action.text, file=action.file)
        if action.kind == "forward":
            target = action.to_chat
            return await client.forward_messages(target, event.message)
        if action.kind == "notify":
            target = action.to_chat
            return await client.send_message(target, action.text or "")
        raise ValueError(f"unknown action kind: {action.kind!r}")

    def _mark_sent(self, chat_id: Any, action: Action) -> None:
        now = self._clock()
        self._last_send_per_chat[chat_id] = now
        self._send_times.append(now)
        if action.text:
            self.shared.record_text(chat_id, action.text)
