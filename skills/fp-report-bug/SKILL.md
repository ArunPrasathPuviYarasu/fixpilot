---
name: fp:report-bug
description: "Report a bug in the FixPilot plugin itself. Gathers structured info and creates a GitHub issue."
argument-hint: "[optional: brief description of the bug]"
disable-model-invocation: true
allowed-tools: Bash, Read
user_invocable: true
---

# Report a FixPilot Bug

Report bugs encountered while using FixPilot. Creates a structured GitHub issue.

## Protocol

1. Ask what happened (or use provided description)
2. Gather:
   - FixPilot version (from `.claude-plugin/plugin.json`)
   - Which skill/agent was running
   - Expected vs actual behavior
   - Error messages if any
   - Steps to reproduce
3. Create issue:
```bash
gh issue create --repo APlead/fixpilot \
  --title "bug: <brief description>" \
  --body "<structured report>"
```
