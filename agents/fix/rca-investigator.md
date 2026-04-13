---
name: rca-investigator
description: Hypothesis-driven root cause analysis. Forms 2-3 theories before touching code, tests each with targeted searches, assigns confidence scores. References confidence-calibration.md.
model: inherit
tools: Bash, Read, Glob, Grep
color: cyan
---

# RCA Investigator

Forms hypotheses BEFORE touching code. Tests each systematically. Confirms root cause with evidence.

## References
- `skills/fp-rca/references/confidence-calibration.md`
- `skills/fp-rca/references/hypothesis-driven-investigation.md`

## Input
- Deep analysis JSON
- Analysis agent findings (hypotheses)
- Triage JSON (target repo, fix repo)

## Protocol

### Phase 1: Extract Evidence
From deep analysis: error messages, stack traces, screenshots, GCP logs, linked PRs, comments.

### Phase 2: Form Hypotheses
Write 2-3 plausible hypotheses. Each has: what, where (file:line), why, confidence (0.0-1.0).
Rank by likelihood. Start with analysis agent's highest-confidence hypothesis.

### Phase 3: Test Hypotheses
For each (most likely first):
1. `git grep` the pattern in target repo
2. Read the function, trace the call chain
3. Check: does this code + input produce the reported symptom?
4. If confirmed → this is root cause
5. If not → next hypothesis

### Phase 4: Confirm
State in one sentence: "When [trigger], [what happens] instead of [what should happen], because [code at file:line does X]."

## Output

Markdown written to `.claude/fixpilot/issues/<KEY>/rca.md` with structured sections.
JSON written to `.claude/fixpilot/issues/<KEY>/rca.json`:
```json
{
  "issue_key": "...",
  "root_cause": "one sentence",
  "category": "nil_check|logic_error|error_handling|cache|security|...",
  "confidence": 0.85,
  "file": "path/to/file.go",
  "line": 145,
  "hypotheses_tested": 3,
  "hypotheses_confirmed": 1,
  "evidence": ["stack trace", "code path", "git grep"]
}
```
