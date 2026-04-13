---
name: fp:triage
description: "Interactive triage — review scan findings one by one, approve for fixing, skip, or modify priority. Use after /fp:monitor to selectively choose which bugs to fix."
argument-hint: "[blank for latest scan results, or 'all' for full queue]"
allowed-tools: Bash, Read, Glob, Grep, mcp__atlassian__getJiraIssue
user_invocable: true
---

# Interactive Triage

Review scan findings one by one. Approve, skip, or modify each.

## References

- `references/triage-criteria.md` — decision framework for FIX IT vs SKIP

## When to Use

- After `/fp:monitor` returns a list of bugs — to selectively choose which to fix
- When the autonomous scanner queued bugs and you want to review before fixing
- To re-prioritize the fix queue

## Protocol

### Phase 1: Load Findings

Read `.claude/fixpilot/scan-results.json` for the latest scan results.
If analysis agents already ran, also read `.claude/fixpilot/issues/<KEY>/triage.json` for each.

### Phase 2: Present Each Bug

For each bug, show:

```
╔══════════════════════════════════════════════════════
║ [1/5] SM-3827 — Blogs showing as social posts
║ Priority: Minor | Status: To Do | Confidence: 0.72
║ Repo: social-posts | Category: logic_error
║ Hypothesis: Type filter missing in post listing query
╠──────────────────────────────────────────────────────
║ [F]ix  [S]kip  [D]etails  [R]eprioritize
╚══════════════════════════════════════════════════════
```

### Phase 3: Handle User Choice

| Choice | Action |
|--------|--------|
| **Fix** | Queue for bug-fixer, proceed to next bug |
| **Skip** | Record skip reason, remove from queue |
| **Details** | Show full RCA, evidence, hypotheses. Then re-ask. |
| **Reprioritize** | Move to top/bottom of queue, or change priority |

### Phase 4: Execute Queue

After all bugs reviewed, show summary:
```
Approved: 3 bugs (SM-3827, SM-3831, SM-3830)
Skipped: 1 bug (SM-3832 — account suspended, not code)
Queue order: SM-3831 (Major) → SM-3827 (Minor) → SM-3830 (Minor)

Proceed to fix all 3? [Y/n]
```

If yes → spawn bug-fixer for each, sequentially, no stopping.
