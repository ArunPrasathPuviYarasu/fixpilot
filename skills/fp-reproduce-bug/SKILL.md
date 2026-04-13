---
name: fp:reproduce-bug
description: "Systematically reproduce and investigate a bug from a Jira/GitHub issue. Hypothesis-driven: forms theories before touching code, writes failing tests to confirm each. Use when you have a bug key and want to reproduce it locally."
argument-hint: "<issue-key e.g. SM-3550, MRNA-2289, or GitHub issue URL>"
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, mcp__atlassian__getJiraIssue, mcp__atlassian__getConfluencePage
user_invocable: true
---

# Reproduce Bug

Framework-agnostic, hypothesis-driven bug reproduction. Works across Go, Python, TypeScript, Java, Ruby — any language, any project.

## References

- `references/reproduction-protocol.md` — 6-phase reproduction workflow
- `skills/fp-rca/references/confidence-calibration.md` — confidence scoring
- `skills/fp-rca/references/hypothesis-driven-investigation.md` — hypothesis framework

## Arguments

Parse `$ARGUMENTS` for:
- **Issue key** (required): Jira key (`SM-3550`), GitHub URL, or issue number
- **Mode token** (optional): `mode:interactive` (default) or `mode:headless`

## Protocol

### Phase 1: Gather Evidence

1. Fetch full issue via MCP or REST API
2. Run deep analyzer — follow all links (GCP logs, screenshots, Confluence, PRs)
3. Read all comments — previous triage notes often contain clues
4. Detect target repo via repo_detector
5. Read repo's CLAUDE.md — know the test framework, architecture, error patterns

### Phase 2: Form Hypotheses

Based on evidence, form 2-3 hypotheses. Each has:
- **What** might be wrong
- **Where** in the codebase (file, function, line range from grep)
- **Why** this would produce the reported symptom
- **Confidence** score (0.0-1.0)
- **How to test** — what test would prove/disprove this hypothesis

### Phase 3: Reproduce via Failing Test

For the highest-confidence hypothesis:
1. Navigate to the target repo
2. Find the relevant test file (or create one next to the affected code)
3. Write a test that reproduces the exact bug scenario
4. Run it — it should **FAIL** if the hypothesis is correct
5. If it **PASSES** — hypothesis is wrong. Move to next hypothesis.

### Phase 4: Confirm or Pivot

- Test FAILS → hypothesis confirmed. Root cause identified.
- Test PASSES → hypothesis wrong. Return to Phase 2 with new evidence.
- All hypotheses exhausted → expand search (different files, different repos, production logs).

### Phase 5: Document

Write RCA report to `.claude/fixpilot/issues/<KEY>/rca.md`:
```markdown
## Reproduction: <KEY>

**Bug:** <one sentence>
**Reproduced:** YES / NO
**Confidence:** <score>
**Test:** `<test_name>` in `<test_file>` — FAILS with current code

### Hypotheses Tested
1. [CONFIRMED] <hypothesis> — confidence 0.85
2. [REJECTED] <hypothesis> — test passed, not the cause

### Root Cause
<file:line> — <what the code does wrong>

### Suggested Fix
<1-3 sentences>
```

### Phase 6: Next Step

- If mode:interactive → present findings, ask "Run `/fp:fix <KEY>` to implement the fix?"
- If mode:headless → return JSON findings, proceed to fix pipeline automatically
