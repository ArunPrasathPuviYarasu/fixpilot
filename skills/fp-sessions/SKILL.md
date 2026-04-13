---
name: fp:sessions
description: "View FixPilot session history — what was scanned, fixed, skipped, and learned across all runs. Includes per-team stats, merge rates, and improvement trends."
argument-hint: "[blank for all history, or 'last' for most recent run, or 'stats' for summary]"
allowed-tools: Bash, Read, Glob
user_invocable: true
---

# Session History

View what FixPilot has done across all runs.

## Protocol

### Mode: stats (default)

```
╔══════════════════════════════════════════════════════
║ FixPilot — Session Stats
╠══════════════════════════════════════════════════════
║ Total scans: 5
║ Total bugs processed: 12
║ PRs created: 4
║ PRs merged: 3
║ PRs reworked: 2
║ Merge rate: 60% → 100% (improving)
║
║ Per-Team:
║   Pandavas (LIS): 2 bugs, 1 PR, 100% merge
║   Social Marketing (SM): 5 bugs, 2 PRs, 50% merge
║   Marina (MRNA): 3 bugs, 1 PR, 100% merge
║
║ Top prevention rules:
║   1. ALWAYS git grep (triggered 3x)
║   2. NEVER modify generated files (triggered 2x)
║   3. Fix at source repo (triggered 2x)
║
║ Learning: 3 solution docs, 6 outcomes recorded
╚══════════════════════════════════════════════════════
```

### Mode: last

Show the most recent scan run — bugs found, triage results, PRs created.

### Mode: full

Show complete history from `.claude/fixpilot/learning/fixes.json` with all outcomes, rework reasons, and reviewer feedback.

## Data Sources

- `.claude/fixpilot/learning/fixes.json` — all fix outcomes
- `.claude/fixpilot/learning/patterns.json` — analyzed patterns
- `.claude/fixpilot/learning/improvements.md` — improvement report
- `.claude/fixpilot/processed.json` — all processed bug keys
- `docs/solutions/*.md` — documented solutions
