---
name: fp:compound-refresh
description: "Refresh the learning knowledge base. Archives stale solution docs, updates prevention rules from recent rework patterns, recalculates repo confidence scores."
argument-hint: "[blank for full refresh, or 'stats' for summary only]"
allowed-tools: Bash, Read, Write, Glob
user_invocable: true
---

# Compound Refresh

Maintains the learning knowledge base. Run periodically to keep patterns fresh and archive stale solutions.

## Protocol

### Phase 1: Analyze Current State

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/learning_engine.py analyze
```

Read `.claude/fixpilot/learning/improvements.md` for current patterns.

### Phase 2: Review Solution Docs

Read all `docs/solutions/*.md`. For each:
- Is the fix still valid? (check if the code was reverted or changed since)
- Is the lesson still relevant? (check if the prevention rule was already applied)
- Archive stale docs by adding `archived: true` to frontmatter

### Phase 3: Update Prevention Rules

From the rework analysis:
- If a rework reason appears 3+ times → elevate to CRITICAL prevention rule
- If a rework reason hasn't appeared in 10+ fixes → demote to INFO
- If merge rate for a repo improved from <50% to >80% → note the improvement

### Phase 4: Recalculate Repo Confidence

For each repo in the knowledge base:
- Merge rate from learning_engine patterns
- Average confidence score from past fixes
- Most common rework reasons
- Write updated profile to `.claude/fixpilot/knowledge/<repo>.json`

### Phase 5: Generate Report

```markdown
# FixPilot — Learning Refresh Report

## Overall
- Total fixes: N
- Merge rate: X% (was Y% last refresh)
- Top 3 prevention rules: ...

## Per-Repo
- social-posts: 80% merge rate, top issue: missed_call_sites
- platform-integrations: 100% merge rate, no issues

## Archived Solutions
- SM-3811 (timezone) — pattern now embedded in prompt, no longer relevant

## New Prevention Rules
- [CRITICAL] Always git grep before fixing (triggered 3x)
- [DEMOTED] Modified generated file — not triggered in 10 fixes
```
