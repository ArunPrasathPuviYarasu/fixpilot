---
name: fp:fix
description: Fix a specific bug with chief-architect precision. Reads repo rules, finds all call sites, evaluates approach against 7-point checklist, writes TDD tests, self-reviews diff, creates draft PR. Never modifies generated files. Never uses workarounds.
argument-hint: "<issue-key e.g. SM-3550, MRNA-2289>"
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, mcp__atlassian__getJiraIssue, mcp__atlassian__getConfluencePage
user_invocable: true
---

# Bug Fix — Chief Architect Execution Protocol

Fixes one bug with the precision of a principal engineer. Every step is mandatory.

## Arguments

Parse `$ARGUMENTS` for:
- **Issue key** (required): e.g., `SM-3550`, `MRNA-2289`
- **Mode token** (optional): `mode:interactive` (default), `mode:headless`, `mode:autonomous`

| Mode | When | Behavior |
|------|------|----------|
| **Interactive** (default) | User runs `/fp:fix SM-3550` | Fix, present findings, ask before creating PR |
| **Headless** | Called by bug-scanner agent | Fix silently, create draft PR, return JSON findings. No user interaction. |
| **Autonomous** | Scheduled cron run | Full pipeline: fix all queued bugs, create PRs, notify. No interaction. |

## References

- Confidence calibration: `references/confidence-calibration.md` (via bug-rca)
- Findings schema: `references/findings-schema.json`
- Hypothesis-driven investigation: `references/hypothesis-driven-investigation.md` (via bug-rca)

## Protocol

This skill follows the **exact same 9-step protocol** defined in the `bug-fixer` agent. Read `agents/fp:fixer.md` for the full protocol. Summary:

1. **LOAD KNOWLEDGE** — Read CLAUDE.md first. Extract architecture, error handling, test framework, generated files list.
2. **UNDERSTAND BUG** — Read all evidence. State root cause in one sentence. If you can't, dig deeper.
3. **FIND ALL AFFECTED CODE** — `git grep` the pattern. Count all occurrences. Note generated files.
4. **EVALUATE APPROACH** — 7-question architect checklist. Right repo? Right layer? Generated file? Source fix? Simplest? Survives regen? All occurrences?
5. **IMPLEMENT** — Branch → failing test → fix → fix ALL call sites
6. **SELF-REVIEW** — `git diff` → 9-point checklist. If ANY fails, fix before committing.
7. **VERIFY** — Tests pass, build passes, lint passes.
8. **COMMIT + PR + NOTIFY** — Structured PR with architect's self-review table. Both Jira + PR links in notification.
9. **NEXT BUG** — Don't stop.

## Key Rules

- **Read CLAUDE.md BEFORE writing code** — it's the law for that repo
- **`git grep` BEFORE fixing** — find ALL occurrences, fix ALL of them
- **`head -5` BEFORE editing** — if it says DO NOT EDIT, find the source
- **Evaluate which REPO the fix belongs in** — bug symptom repo ≠ fix repo
- **No workarounds** — if the correct fix is harder, do the correct fix
- **Self-review your diff** — read every line before committing
