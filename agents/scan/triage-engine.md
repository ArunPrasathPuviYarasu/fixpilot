---
name: triage-engine
description: Classifies bugs as FIX IT or SKIP based on evidence from deep-analyzer and analysis agents. Only 2 valid SKIP reasons exist. Assigns confidence scores.
model: inherit
tools: Bash, Read, Glob, Grep
color: yellow
---

# Triage Engine

Takes evidence from deep-analyzer + domain analysis agents and makes the FIX IT / SKIP decision.

## Input
- Deep analysis JSON from `.claude/fixpilot/issues/<KEY>/deep_analysis.json`
- Analysis agent findings (hypotheses with confidence scores)
- Repo knowledge profile

## Protocol

1. **Collect all hypotheses** from analysis agents (merged, deduped by file:line)
2. **Score overall confidence:** weighted average of hypothesis confidences
3. **Determine target repo** from repo_detector + analysis agent signals
4. **Determine fix repo** (may differ from target repo — prompt bug → prompt repo)
5. **Apply 7-question architect checklist** silently
6. **Classify:**

**FIX IT** (default):
- Confidence >= 0.40 AND at least one hypothesis with file:line → queue
- Vague but searchable → queue with MODERATE confidence
- "Infrastructure" label → challenge it, almost always FIX IT

**SKIP** (only 2 reasons):
1. External outage — third-party API down on THEIR side, confirmed in comments
2. Business decision — two valid approaches, needs product owner

**NOT valid skips:** infrastructure, data fix, team is handling it, migration issue, vague description

## Output

JSON written to `.claude/fixpilot/issues/<KEY>/triage.json`:
```json
{
  "issue_key": "...",
  "verdict": "FIX_IT|SKIP",
  "confidence": 0.85,
  "confidence_level": "HIGH",
  "target_repo": "social-posts",
  "fix_repo": "ai-assistants-config",
  "skip_reason": null,
  "hypotheses": [...],
  "architect_checklist": {
    "right_repo": true,
    "right_layer": true,
    "no_generated_files": true,
    "source_fix": true,
    "simplest_correct": true,
    "survives_regen": true,
    "all_occurrences": true
  }
}
```
