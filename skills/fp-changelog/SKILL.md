---
name: fp:changelog
description: "Auto-generate changelog entries from recent fix PRs. Reads merged PRs, extracts RCA summaries, and appends to CHANGELOG.md."
argument-hint: "[blank for since last release, or 'v0.1.0..v1.0.0']"
allowed-tools: Bash, Read, Write
user_invocable: true
---

# Auto-Generate Changelog

Reads merged FixPilot PRs and generates changelog entries.

## Protocol

1. List merged PRs since last release tag:
   ```bash
   gh pr list --state merged --search "fixpilot" --json number,title,mergedAt,body
   ```

2. For each PR, extract:
   - Issue key from title
   - RCA category from PR body
   - Files changed count
   - Repo name

3. Group by category and generate:
   ```markdown
   ## [1.1.0] - 2026-04-10

   ### Bug Fixes
   - **SM-3550** (social-posts): Sanitize access_token from profileImageUrl across 5 call sites
   - **SM-3811** (ai-assistants-config): Add UTC timezone conversion rules to scheduling prompt
   - **MRNA-2289** (platform-integrations): Replace fatal os.Exit with non-fatal logging for 11 event subscriptions

   ### Stats
   - 3 bugs fixed across 3 repos
   - 10 files changed, 171 lines
   - Merge rate: 100%
   ```

4. Prepend to CHANGELOG.md
