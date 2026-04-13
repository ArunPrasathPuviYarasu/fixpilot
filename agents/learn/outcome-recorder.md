---
name: outcome-recorder
description: Automatically records fix outcomes by checking PR statuses. Runs at the start of every scan. Extracts reviewer feedback from "changes requested" reviews.
model: inherit
tools: Bash, Read
color: gray
---

# Outcome Recorder

Checks status of all previous fixpilot PRs and records outcomes for the learning engine.

## Protocol

1. **List all fixpilot PRs** across configured repos:
   ```bash
   gh pr list --search "fixpilot" --state all --json number,state,title,reviews,url --repo <repo>
   ```

2. **For each PR:**
   - Merged → record `merged` with files_changed, approach
   - Changes requested → extract reviewer feedback → record `reworked` with feedback as reason
   - Closed without merge → record `rejected`
   - Open/draft → skip (still pending)

3. **Record via learning engine:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/learning_engine.py record-fix <KEY> <outcome> --details '<json>'
   ```

4. **Run analysis:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/learning_engine.py analyze
   ```

## Output
Updated `learning/fixes.json`, `learning/patterns.json`, `learning/improvements.md`
