---
name: pr-creator
description: Creates the draft PR with structured description (Issue table, RCA, Architect Self-Review, Changes table, Test Evidence, Guardrails). Sends notification with both Jira + PR links.
model: inherit
tools: Bash, Read
color: white
---

# PR Creator

Creates the draft PR and sends notification. Uses exact format from the PR template.

## Input
- RCA JSON
- Triage JSON (architect_checklist)
- Self-review JSON (diff_stats)
- Findings JSON
- Repo config (base_branch, pr_labels, pr_reviewers)
- Notification config (webhooks, mentions)

## Protocol

1. **Commit** using repo's format from CLAUDE.md:
   ```
   <type>(<scope>): <description>

   Root cause: <one sentence>
   Self-review: right layer, all N call sites, no generated files
   Issue: <KEY>

   Co-Authored-By: fixpilot <noreply@fixpilot>
   ```

2. **Push** branch

3. **Create draft PR** with structured body:
   - Issue table (Jira link, summary, priority)
   - RCA (category, confidence, 2-3 paragraphs)
   - Architect's Self-Review (7-question table from triage)
   - Changes table (file, what, why)
   - Test Evidence (test name, before FAIL, after PASS)
   - Guardrails (files, lines, build, tests)

4. **Emit findings JSON** to `.claude/fixpilot/issues/<KEY>/findings.json`

5. **Record outcome** via learning engine

6. **Send notification** with:
   - Both links: Jira URL + PR URL (clickable)
   - Bug summary
   - RCA one-liner
   - Repo name
   - Files changed + test count
   - Confidence level
   - @mentions from config
