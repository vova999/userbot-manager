# userbot-manager

Run **multiple Telegram user accounts** concurrently, each listening for
configurable (including semantic) triggers in channels and replying with
**per-account varied** output, behind an anti-ban safety layer.

Built on [Telethon](https://github.com/LonamiWebs/Telethon) (v1 line), installed
as a dependency.

> ⚠️ **Read this first.** Automating *user* accounts to post into channels can
> violate Telegram's Terms of Service and get accounts banned. Use only on
> channels you own or are authorized to operate in. Start with `dry_run: true`,
> one account, and conservative rate limits.

## How it works

- Each account is a separate Telegram account with its own session (required —
  two clients can't share one session). All run in a single asyncio loop.
- A channel post fans out to every account that is a member: each account's
  handler fires independently, and its **Responder** produces a different reply
  (seeded by the account's `persona` + index) so the answers look organic.
- **Triggers** decide what fires (keyword / regex / custom func / combinators,
  plus an LLM seam). **Responders** decide what to send.
- Every send goes through `SafetyGateway`: human-like delay, cross-account
  staggering, per-chat cooldown, hourly send cap, typing action, and a guard
  against two accounts posting identical text.

## Install

```bash
git clone https://github.com/vova999/userbot-manager.git
cd userbot-manager
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # installs Telethon, PyYAML, python-dotenv
# or: pip install -e .                  # installs the `userbot-manager` console script too
```

> This project targets the Telethon **v1** line (layer 225). `pip` installs the
> latest v1 from PyPI. If you need the newest layer specifically, install from
> source instead: `pip install "git+https://codeberg.org/Lonami/Telethon.git@v1"`.

Then configure:

```bash
cp userbot_manager/.env.example         userbot_manager/.env        # add api_id/api_hash
cp userbot_manager/config.example.yaml  userbot_manager/config.yaml
```

Get `api_id` / `api_hash` from <https://my.telegram.org> → API development
tools. Put them in `.env`; reference them by name in `config.yaml`.

## First-run login (per account)

```bash
python -m userbot_manager.login --account alice    # prompts for code (+2FA)
python -m userbot_manager.login --account bob
# optional portable session string for .env:
python -m userbot_manager.login --account alice --print-string
```

## Dry-run / simulate (no network — do this first)

```bash
python -m userbot_manager.simulate \
  --text "Tonight: Arsenal vs Chelsea, kick off 20:00"
```

Prints which rules match and what **each account** would reply — verifying the
trigger fires and that outputs are distinct, without touching Telegram.

## Run

```bash
python -m userbot_manager                 # uses userbot_manager/config.yaml
python -m userbot_manager -c other.yaml
```

`Ctrl+C` (SIGINT) or SIGTERM shuts down all clients cleanly.

## Adding your own logic

- **Custom matching:** point a `func` trigger at `your_module:predicate`
  (`predicate(event) -> bool`, sync or async). Or compose with `any_of`/`all_of`.
- **Custom reply logic:** point a `callable` responder at
  `your_module:make_reply` (`make_reply(event, account) -> str | list[Action]`).
- **Semantic / LLM triggers & replies:** see `userbot_manager/triggers/llm.py` —
  `LLMTrigger` and `LLMResponder` are registered stubs; fill in the model call
  and switch the rule to `type: llm_match` / `type: llm`. Vary the prompt by
  `account.persona` so each account answers differently.

## Tests

```bash
pip install pytest
python -m pytest userbot_manager/tests -q
```

## Layout

| File | Purpose |
|------|---------|
| `userbot_manager/config.py` | Load YAML + `.env` (secrets by env-var name) |
| `userbot_manager/triggers/base.py` | `Trigger`/`Responder`/`Action`/`Rule` + registries |
| `userbot_manager/triggers/builtin.py` | regex/keyword/func triggers, football example responder |
| `userbot_manager/triggers/llm.py` | LLM trigger/responder seam (stub) |
| `userbot_manager/safety.py` | `SafetyGateway` — all sends route through here |
| `userbot_manager/dedup.py` | don't answer the same post twice |
| `userbot_manager/account.py` | one `TelegramClient` + persona + safety |
| `userbot_manager/manager.py` | build, register handlers, run, graceful shutdown |
| `userbot_manager/login.py` | first-run interactive auth |
| `userbot_manager/simulate.py` | offline dry-run of the pipeline |

## License

MIT
