---
name: fp:setup
description: Set up fixpilot for your organization. Collects issue tracker credentials, git host info, discovers repos, and configures notifications. Run this first.
allowed-tools: Bash, Read, Write, Glob, mcp__atlassian__getAccessibleAtlassianResources, mcp__atlassian__searchJiraIssuesUsingJql, mcp__atlassian__getVisibleJiraProjects
user_invocable: true
---

# Bug Configure — New User Setup

Interactive wizard that configures fixpilot. Works for both:
- **Existing developers** — repos already cloned, just need config
- **Brand new users** — fresh machine, nothing cloned, need full bootstrap

Auth strategies (in priority order):
1. **MCP OAuth** (primary) — zero manual creds, `/mcp` → Atlassian
2. **API tokens** (fallback) — env var names in config
3. **CLI auth** (git) — `gh`/`glab` CLI handles auth

## Step 0: Detect Environment

Before asking questions, detect what the user already has:

```bash
# Check if gh CLI is authenticated
gh auth status 2>&1

# Check if we're inside a git repo / workspace
git rev-parse --show-toplevel 2>&1

# Check if any repos exist nearby
ls -d */ 2>/dev/null | head -20
```

**If inside a workspace with repos:** Skip to Step 1 (existing developer flow).
**If empty directory or home dir:** This is a new user — run full bootstrap flow (Step 1B).

## Step 1A: Existing Config Check

Look for `fixpilot.yaml` in repo root, workspace root, or `~/.config/`.
If found, ask: modify existing or start fresh?

## Step 1B: New User Bootstrap

If no workspace exists, ask:

1. **"What's your GitHub org or GitLab group URL?"**
   - Accept: `vendasta`, `https://github.com/vendasta`, `github.com/vendasta`
   - Extract the org name

2. **"Where should I set up your workspace?"**
   - Default: `~/code/<org-name>` or current directory
   - Create directory if needed

3. **"What's your main Jira project key?"** (e.g., `LIS`, `SM`)

Then run the full bootstrap:
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/workspace_bootstrap.py setup <org> <workspace_dir> --project <PROJ>
```

This will:
- Discover all repos in the org
- Map repos to the Jira project (by name, description, keywords)
- Show matched repos and ask user to confirm
- Clone the confirmed repos
- Mark unmatched repos as `scan_mode: remote`

Present results:
```
Workspace Bootstrap Complete:
  Org: acme-corp
  Jira Project: PROJ
  Workspace: ~/code/acme-corp

  CLONED (matched to PROJ):
    backend (Go, gRPC) — repo name contains 'proj'
    frontend (TypeScript, Angular) — description mentions project
    auth-service (Go) — known mapping

  REMOTE (will scan via API):
    billing, analytics, infra, ...

  FAILED:
    (none)
```

## Step 2: Issue Tracker Setup

Ask: "Which issue tracker do you use?" (Jira / Linear / GitHub Issues)

### Jira (MCP-first)

**Try MCP first:**
1. Call `mcp__atlassian__getAccessibleAtlassianResources` to check if Atlassian MCP is connected
2. If connected → save the `cloudId` and site name. No credentials needed.
3. Call `mcp__atlassian__getVisibleJiraProjects` to list available projects
4. Ask user to select their project
5. Ask for JQL filter or offer default: `project = <PROJECT> AND type = Bug AND status = "To Do"`

**Fallback to API token (if MCP not available):**
1. Tell user: "Atlassian MCP not connected. You can either:
   a. Run `/mcp` → connect Atlassian (recommended)
   b. Provide API token credentials"
2. If they choose API token:
   - Ask for Atlassian domain (e.g., `mycompany` for mycompany.atlassian.net)
   - Ask for env var name holding email (default: `ATLASSIAN_EMAIL`)
   - Ask for env var name holding API token (default: `ATLASSIAN_API_TOKEN`)
   - Explain: "Generate token at https://id.atlassian.com/manage-profile/security/api-tokens"

### Linear
- Ask for team key
- Ask for env var name holding API token (default: `LINEAR_API_KEY`)
- Explain: "Generate token at https://linear.app/settings/api"

### GitHub Issues
- Ask for repo (owner/repo)
- Labels to filter (default: `["bug"]`)
- Verify: `gh auth status`

## Step 3: Git Host Setup

Auto-detect from any local git remote:
```bash
git remote get-url origin 2>/dev/null
```

If GitHub → verify `gh auth status`
If GitLab → verify `glab auth status`

Ask:
- Base branch (default: `main`)
- PR label prefix (default: `fixpilot`)
- Reviewers to auto-assign (optional)

## Step 4: Organization & Repo Discovery

Ask: "What's your GitHub org or GitLab group?" Then auto-discover repos:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/org_discovery.py discover-github <org>
```

Present discovered repos and ask which to include. Then check which are cloned locally:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/org_discovery.py check-local <workspace_path>
```

For repos NOT cloned locally, the agent will use **remote scanning** via GitHub API.
For repos cloned locally, the agent will search the local filesystem (faster).

Show the user:
```
Discovered 15 repos from <org>:
  [LOCAL]  backend (Go) — cloned at ./backend
  [LOCAL]  frontend (TypeScript) — cloned at ./frontend
  [REMOTE] auth-service (Go) — will scan via GitHub API
  [REMOTE] billing (Go) — will scan via GitHub API
  ...
Select repos to monitor (comma-separated numbers, or 'all'):
```

## Step 5: Notifications (Optional)

Ask which channels:
- **Slack** → ask for env var name holding webhook URL (default: `SLACK_WEBHOOK_URL`)
- **Teams** → ask for env var name (default: `TEAMS_WEBHOOK_URL`)
- **Google Chat** → ask for env var name (default: `GOOGLE_CHAT_WEBHOOK_URL`)
- **None** — skip

For each, explain how to create the webhook:
- Slack: "Create at https://api.slack.com/messaging/webhooks"
- Teams: "Create at Teams channel > Connectors > Incoming Webhook"
- Google Chat: "Create at Chat space > Manage webhooks"

## Step 6: Guardrails

Present defaults and let user adjust:
- Max files changed: 10
- Max lines changed: 500
- Test command: auto-detected per repo from language
- Excluded paths: `vendor/`, `node_modules/`, `*.lock`, `migrations/`, `.env`
- Allowed fix types: logic_fix, null_check, error_handling, off_by_one, type_mismatch
- Blocked fix types: schema_migration, api_contract_change, dependency_upgrade

## Step 7: Schedule (Optional)

Ask if they want daily automated scanning:
- Cron expression (default: weekdays 9am)
- Max bugs per run (default: 5)

## Step 8: Write Config

Generate `fixpilot.yaml` with all collected info:

```yaml
# Auth strategy
auth:
  strategy: mcp           # mcp | api_token
  # MCP settings (when strategy: mcp)
  mcp:
    atlassian_cloud_id: "<auto-detected>"
  # API token settings (when strategy: api_token)
  # api_token:
  #   env_email: ATLASSIAN_EMAIL
  #   env_token: ATLASSIAN_API_TOKEN

issue_tracker:
  type: jira
  jira:
    project: PROJ
    jql_filter: "project = PROJ AND type = Bug AND status = 'To Do'"

git_host:
  type: github
  org: my-org
  base_branch: main
  pr_labels: [fixpilot]

workspace:
  path: /path/to/workspace
  repos:
    - name: backend
      path: backend
      scan_mode: local          # local | remote
      git_remote: https://github.com/org/backend.git
      test_command: "go test ./..."
    - name: auth-service
      scan_mode: remote         # not cloned locally
      git_remote: https://github.com/org/auth-service.git
      test_command: "go test ./..."
```

Validate:
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/config_loader.py validate
```

## Step 9: Build Repo Knowledge Base

After config is written, automatically analyze all discovered repos to build knowledge profiles:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/repo_knowledge.py analyze-all
```

This builds a knowledge profile for each repo containing:
- **Tech stack** — language, frameworks (Angular, Flask, gRPC, Temporal, etc.)
- **Structure** — directory layout, config files, entry points
- **Test patterns** — test framework, test file count, test command
- **Error patterns** — custom error types, error handling style
- **Build commands** — auto-inferred from language and project files
- **Recent contributors** — who's been active (for reviewer suggestions)

For LOCAL repos: scans filesystem directly (fast, complete)
For REMOTE repos: uses GitHub API to inspect structure (no clone needed)

The knowledge base is stored at `.claude/fixpilot/knowledge/` and is used by:
- **Repo detector** — matches bug context to the right repo
- **RCA analysis** — knows where to look for error handling, entry points
- **Bug fixer** — uses correct test/build commands per repo

Present the summary to the user:
```
Repo Knowledge Base built:

| Repo             | Language   | Frameworks          | Test Files | Mode   |
|------------------|------------|---------------------|------------|--------|
| backend          | Go         | gRPC, Temporal      | 199        | LOCAL  |
| frontend         | TypeScript | Angular, NX         | 1456       | LOCAL  |
| auth-service     | Go         | gRPC                | 45         | REMOTE |
```

## Step 10: Test Connection

Run a quick scan to verify everything works:
- Issue tracker: fetch 1 bug
- Git host: verify auth
- Notifications: send test message (if configured)

Print summary:
```
✓ Issue tracker: Jira (project PROJ) — connected via MCP OAuth
✓ Git host: GitHub (org my-org) — gh auth OK
✓ Repos: 5 local, 3 remote — knowledge base built
✓ Notifications: Slack — webhook OK
✓ Config written to fixpilot.yaml

You're ready! Run /fp:monitor to scan for bugs.
```
