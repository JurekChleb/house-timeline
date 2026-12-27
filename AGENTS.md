# AGENTS.md

Canonical, model-neutral instructions for every coding agent working in this repository
(Claude Code, Codex/ChatGPT, future agents). `CLAUDE.md` is a one-line adapter that loads
this file — do not put project knowledge there, and do not create model-specific copies.

## Project overview

Home Assistant custom integration (HACS), domain `house_timeline`: one timeline of the day,
past facts and forecast, served to a bundled Lovelace card. `PLAN.md` holds the verified
facts about HA core, the target architecture, the decisions (section 7) and the stages.

## Working rules

Baseline — identical in every repository, so that this file works on its own where the
shared skills are not installed (cloud sessions, a fresh machine):

- Explain the intended change and wait for confirmation before changing application
  behaviour, public interfaces, data formats or schemas, dependencies, infrastructure or
  deployment configuration, unless the user's request already covers that change — a fix or
  feature the user asked for is covered. If the task can be read in ways that lead to
  materially different changes, ask before changing code; otherwise state the assumption and
  proceed.
- No approval is needed for steps that change no tracked file and touch no production system:
  reading code, docs and git history; running the offline tests, linters and type checks;
  creating a local branch; writing scratch files in `/tmp`; showing a plan or a proposed
  diff in the reply. Do these without asking.
- Never push, merge, deploy, restart a service or run anything against production systems
  or data unless the user asked for it in the same conversation.
- Never read, print, copy or commit `.env` files, credentials, tokens or other secrets
  unless the user asked for that specific operation.
- Changes already present in the working tree when you start (modified, staged or
  untracked) are not yours: do not edit, revert, stash, stage or commit them. If the task
  needs such a file, stop and ask.
- End every task with the report described in *Final report*.

General coding behaviour beyond this is not restated here. It lives in two shared skills
(source of truth: `~/.agents/skills/`). Where they are installed, load them before writing,
changing or reviewing code — `python-baseline` only for Python code:

* `karpathy-guidelines` — how to behave while coding: state assumptions, keep it minimal,
  make surgical changes, define verifiable success criteria.
* `python-baseline` — the Python rules: toolchain, ruff, typing, test discipline, error
  handling, secrets, definition of done.

This file records only what is specific to THIS repository, and overrides the shared
skills wherever they disagree.

## Safety and approvals

- The repository is meant to be public. The owner's HA configuration, entity names, database
  copies and tokens never go into code, tests, fixtures or docs. Local copies live in
  `local/`, which is git-ignored.
- Never connect to, restart or install anything on the owner's real Home Assistant without
  approval in the same conversation.

## Toolchain

- `uv`, Python 3.14. The minimum HA version is in `hacs.json`; the HA version used by tests
  follows the pinned `pytest-homeassistant-custom-component` release.
- Ruff `line-length = 88`, a deliberate deviation from the `python-baseline` 100: it is what
  Home Assistant itself uses.

## Verification

```bash
uv run ruff check .
uv run pytest -q
```

## Project rules and invariants

- An event whose conditions cannot be evaluated is `conditional`, never `planned`. An unknown
  trigger or condition type counts as unpredictable.
- The websocket API works without admin rights, so it never returns action data, templates,
  variables, raw configuration or user names.
- The `house_timeline_skipped` event is stored by the recorder and readable by anything that
  reads the recorder, so its data follows the same rule: what kind of condition stopped a run
  and which entities it names, never the condition itself.
- Access to HA internals (`hass.data`, recorder tables) stays in `sources.py` and
  `history.py`. The recorder is read-only for us, and so is the configuration HA holds:
  HA's validators rename keys in the dict they are given, so they get a copy of
  `raw_config`.
- A planned on-interval whose end is not known stays open (`end` empty). Never guess an end,
  and never show an uncertain state as certain.
- `forecast.py` never touches `hass`. It computes occurrences with the functions HA itself
  uses; `tests/test_forecast_matches_ha.py` compares the result with a real HA run.
- `tests/test_ha_contract.py` checks HA core, not our code. A failure there means an
  assumption in `PLAN.md` no longer holds: update the plan, do not relax the test.
- Datetimes are timezone-aware. Step through occurrences in UTC; stepping in local time
  repeats the same hour forever on the autumn clock change.

## Documentation

- User-visible texts go to `translations/pl.json` and `translations/en.json` together.
- A change of scope or of a verified fact updates `PLAN.md` in the same commit.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (`JurekChleb/house-timeline`), managed with the `gh` CLI.
See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles, each mapped to an identically-named label.
See `docs/agents/triage-labels.md`.

### Domain docs

Single-context repo. `CONTEXT.md` and `docs/adr/` do not exist yet and that is fine — the
skills create them lazily when a term or a decision actually gets resolved, and skip them
silently until then. Do not create a second ADR location. See `docs/agents/domain.md`.

## Final report

End every task with:

1. **Changed files** — each one, and why.
2. **Verification** — each command from *Verification* with its result, and explicitly
   what was *not* run and why.
3. **Status** — the furthest step actually reached: `changed` (working tree only) /
   `tested` (verification passed) / `committed` (hash and branch) / `pushed` (branch, PR) /
   `deployed` (only if you verified it running). "Tested" is not "deployed".
4. **Documentation** — what was updated, or why nothing was needed.
5. **Risks and open questions** — including foreign uncommitted changes you left alone.
