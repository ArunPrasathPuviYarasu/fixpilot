# Approach Evaluation Framework

## Decision Tree

```
Is the bug in AI behavior?
  YES → Fix in prompt repo (ai-assistants-config)
  NO ↓

Is the affected file generated (DO NOT EDIT)?
  YES → Fix in generator config/template (sdkgen, codegen, proto)
  NO ↓

Are there multiple call sites with the same bug?
  YES → Create shared utility, apply to all call sites
  NO → Fix inline at the single location

Is there a simpler correct approach?
  Config change > Prompt change > Utility function > Inline fix > Workaround (never)
```

## Approach Scoring

Each approach is scored against the 7-point architect checklist. Maximum score: 7/7.

Tie-breaking rules:
1. Zero code deploy wins (prompt, config)
2. One function > N inline changes
3. Source repo > consumer repo
4. Less code > more code (if equally correct)
