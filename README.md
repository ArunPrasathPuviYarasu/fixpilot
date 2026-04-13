# FixPilot

> Claude Code plugin that monitors your issue tracker for bugs, analyzes root causes, writes tests, implements fixes, and creates PRs — fully autonomous, never auto-merges.

**Works with:** Jira · Linear · GitHub Issues | GitHub · GitLab | Slack · Teams · Google Chat

---

## What It Does

```
 ┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────┐     ┌────────────┐
 │  Jira/Linear │────▶│  Detect Repo │────▶│  Analyze RCA │────▶│  TDD Fix │────▶│  Draft PR  │
 │  Scan Bugs   │     │  from Bug    │     │  Code + Logs │     │  + Tests │     │  + Notify  │
 └─────────────┘     └──────────────┘     └──────────────┘     └──────────┘     └────────────┘
```

1. **Scans** your issue tracker for "To Do" bugs (daily cron or on-demand)
2. **Detects** which repo the bug belongs to — from file paths, stack traces, labels, and code search
3. **Analyzes** root cause using issue context, production logs (GCP/Datadog/CloudWatch), and codebase search
4. **Writes a failing test** that reproduces the bug (TDD — test fails before fix, passes after)
5. **Implements** the minimal fix — fewest lines changed, no refactoring, no scope creep
6. **Creates a draft PR** with full RCA, test evidence, and guardrail report
7. **Notifies** your team via Slack, Teams, or Google Chat
8. **Never auto-merges** — every fix requires human approval

---

## Proven End-to-End

This plugin has been tested on a live Jira board:

```
Jira Scan (SM board)     → 50 To Do bugs found
Triage (SM-3550)         → access_token leak in profileImageUrl — automatable
Repo Detect              → social-posts (Go, gRPC, Temporal, 109 test files)
RCA                      → mapToProtobufService passes URL without stripping token
TDD                      → 6 tests written, all pass
Fix                      → stripAccessToken() — 2 files, 80 lines changed
PR                       → Draft PR #953 with full RCA in body
```

---

## Quick Start

### 1. Install

```bash
# In Claude Code
/install-plugin https://github.com/fixpilot/fixpilot
```

### 2. Connect Your Issue Tracker

**Option A — MCP OAuth (recommended, zero tokens):**
```bash
/mcp
# → Connect Atlassian (or Linear)
# Done. No API tokens needed.
```

**Option B — API Token (for CI/headless):**
```bash
export ATLASSIAN_EMAIL="you@company.com"
export ATLASSIAN_API_TOKEN="your-token"
# Generate at: https://id.atlassian.com/manage-profile/security/api-tokens
```

### 3. Configure

```bash
/bug-configure
```

The interactive wizard will:
- Auto-detect your Atlassian cloud ID (if MCP connected)
- List your Jira projects — pick one or many
- Discover repos from your GitHub/GitLab org
- Check which repos are cloned locally vs need remote scanning
- Build a knowledge base of each repo's tech stack, tests, and structure
- Set up notifications and safety guardrails
- Write `fixpilot.yaml` to your repo root

### 4. Scan for Bugs

```bash
/bug-monitor
```

### 5. Analyze a Specific Bug

```bash
/bug-rca SM-3550
```

### 6. Fix a Bug

```bash
/bug-fix SM-3550
```

---

## Skills

| Skill | Purpose | Example |
|-------|---------|---------|
| `/bug-configure` | Interactive setup — issue tracker, repos, notifications, guardrails | `/bug-configure` |
| `/bug-monitor` | Scan board for To Do bugs, triage each as automatable/needs-human/too-risky | `/bug-monitor` |
| `/bug-rca <KEY>` | Root cause analysis — search code, pull logs, identify fix | `/bug-rca SM-3550` |
| `/bug-fix <KEY>` | Full fix pipeline — branch → TDD → fix → tests → draft PR → notify | `/bug-fix SM-3550` |

## Agents

| Agent | Purpose |
|-------|---------|
| `bug-scanner` | Autonomous daily scanner — scans board, triages bugs, queues automatable ones |
| `bug-fixer` | Autonomous fixer — implements fix for one bug end-to-end |

---

## How It Finds and Fixes Bugs

### Step 1: Extract Clues from Bug Report
- Error messages, exception types, HTTP status codes
- Stack traces — file paths, line numbers, function names
- Reproduction steps, affected accounts, environment

### Step 2: Detect Target Repo
The plugin analyzes the bug context and matches it to a repo in your workspace:
- **File path matching** — `internal/api/server.go:145` → found in `backend/`
- **Repo name/slug matching** — "social-posts" mentioned in description
- **Tech stack matching** — Go stack trace → Go repos, Angular error → frontend repo
- **Label matching** — Jira label "frontend" → frontend repo

### Step 3: Pull Production Logs (optional)
If `log_sources` configured, queries GCP Logging / Datadog / CloudWatch for matching errors within the lookback window.

### Step 4: Search the Codebase
- Grep for error message strings → find where errors are raised
- Grep for function names from stack traces → find call sites
- Read surrounding code → understand logic and edge cases
- Trace call chain from error site to entry point

### Step 5: Write Failing Test (TDD)
Before implementing a fix, writes a test that reproduces the bug:
- Test **fails** with current code (proves we understand the bug)
- Test **passes** after fix (proves the fix works)
- Test stays as a regression guard in the PR

### Step 6: Implement Minimal Fix
- Fewest lines changed possible
- No refactoring, no feature additions
- Stays within guardrail limits (max files, max lines)
- Never modifies excluded paths (vendor/, migrations/, .env)

### Step 7: Create Draft PR
PR body includes:
- Full RCA report (what happened, why, affected code)
- TDD evidence (test failed → fix → test passed)
- Guardrail report (files changed, lines changed, build/test/lint status)
- Link to Jira issue

---

## Configuration

### Auth Strategy

```yaml
auth:
  strategy: mcp              # MCP OAuth — zero tokens (recommended)
  mcp:
    atlassian_cloud_id: "auto-detected"

# OR

auth:
  strategy: api_token         # Direct REST API — for CI/headless
  api_token:
    env_email: ATLASSIAN_EMAIL
    env_token: ATLASSIAN_API_TOKEN
```

### Issue Tracker

```yaml
issue_tracker:
  type: jira                  # jira | linear | github_issues
  jira:
    project: PROJ             # single key or list: [PROJ, TEAM2, SM]
    # jql_filter: ""          # optional: custom JQL overrides default
```

### Workspace & Repos

```yaml
workspace:
  path: /home/user/code
  repos:
    - name: backend
      path: backend
      scan_mode: local        # cloned locally — fast filesystem search
      git_remote: https://github.com/org/backend.git
      base_branch: main
      test_command: "go test -mod=vendor ./..."
      build_command: "go build -mod=vendor ./..."
    - name: auth-service
      scan_mode: remote       # NOT cloned — scans via GitHub API
      git_remote: https://github.com/org/auth-service.git
      test_command: "go test ./..."
```

### Notifications

Each entry = one webhook → one channel. Add multiple for different channels/events.

```yaml
notifications:
  # PRs and scan results → #bug-fixes
  - type: slack
    webhook_env: SLACK_WEBHOOK_URL
    channel: "#bug-fixes"
    on_events: [pr_created, fix_failed, scan_complete]
    mention: ["@alice", "@bob"]           # @mention on each notification

  # Failures only → #alerts (separate webhook)
  - type: slack
    webhook_env: SLACK_ALERTS_WEBHOOK_URL
    channel: "#alerts"
    on_events: [fix_failed]
    mention: ["@oncall"]

  # Microsoft Teams
  - type: teams
    webhook_env: TEAMS_WEBHOOK_URL
    channel: "Bug Fixes"
    on_events: [pr_created]
    mention: ["alice@company.com"]

  # Google Chat
  - type: google_chat
    webhook_env: GOOGLE_CHAT_WEBHOOK_URL
    channel: "Bug Fixes"
    on_events: [pr_created, scan_complete]
    mention: ["alice@company.com"]
```

**Events:**
| Event | When |
|-------|------|
| `pr_created` | Draft PR created with fix |
| `fix_failed` | Fix attempt failed, needs human |
| `scan_complete` | Daily scan finished, summary of bugs found |

---

### Webhook Setup Guide

#### Slack

1. Go to [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → **From scratch**
2. Choose your workspace → **Incoming Webhooks** → **Activate**
3. Click **Add New Webhook to Workspace** → select channel (e.g., `#bug-fixes`)
4. Copy the webhook URL:
   ```
   https://hooks.slack.com/services/YOUR/WEBHOOK/URL
   ```
5. Set env var:
   ```bash
   export SLACK_WEBHOOK_URL="your-slack-webhook-url"
   ```

#### Microsoft Teams

1. Open the Teams channel → click `...` → **Connectors** (or **Manage channel** → **Connectors**)
2. Find **Incoming Webhook** → **Configure**
3. Name it `FixPilot` → **Create**
4. Copy the webhook URL:
   ```
   https://outlook.office.com/webhook/XXXXXXXX/IncomingWebhook/YYYYYYYY/ZZZZZZZZ
   ```
5. Set env var:
   ```bash
   export TEAMS_WEBHOOK_URL="https://outlook.office.com/webhook/..."
   ```

> **Note:** Microsoft is migrating to Workflows-based webhooks. If Connectors aren't available, create a **Power Automate flow** with "When a Teams webhook request is received" trigger. The URL format will be `https://prod-XX.westus.logic.azure.com/workflows/...`

#### Google Chat

1. Open Google Chat → go to your Space
2. Click the **space name** at the top → **Apps & integrations**
3. Click **+ Add webhooks**
4. Name: `FixPilot` → **Save**
5. Copy the webhook URL:
   ```
   https://chat.googleapis.com/v1/spaces/XXXXXX/messages?key=AIza...&token=...
   ```
6. Set env var:
   ```bash
   export GOOGLE_CHAT_WEBHOOK_URL="https://chat.googleapis.com/v1/spaces/.../messages?key=...&token=..."
   ```

#### Mention Format by Platform

| Platform | Format in `mention` field | What it renders |
|----------|--------------------------|-----------------|
| Slack | `"@alice"` or Slack user ID `"U024BE7LH"` | `@alice` clickable mention |
| Teams | `"alice@company.com"` | `@Alice` adaptive card mention |
| Google Chat | `"alice@company.com"` | `@Alice` mention in card |

---

### Safety Guardrails

```yaml
guardrails:
  max_files_changed: 10
  max_lines_changed: 500
  require_tests_pass: true
  excluded_paths: [vendor/, node_modules/, migrations/, .env]
  allowed_fix_types: [logic_fix, null_check, error_handling, off_by_one]
  blocked_fix_types: [schema_migration, api_contract_change, auth_change]
```

### Production Logs (optional)

```yaml
log_sources:
  - type: gcp_logging
    project_id: my-gcp-project
    log_filter: "resource.type=k8s_container AND severity>=ERROR"
    lookback_hours: 24
  - type: datadog
    env_api_key: DD_API_KEY
    env_app_key: DD_APP_KEY
```

### Scheduling

```yaml
schedule:
  enabled: true
  cron: "17 9 * * 1-5"       # weekdays at 9:17am
  max_bugs_per_run: 5
```

See [`templates/fixpilot.yaml`](templates/fixpilot.yaml) for the full documented template.

---

## Safety Guardrails (5 Levels)

| Level | What | How |
|-------|------|-----|
| **Config** | Max files/lines, excluded paths, allowed/blocked fix types | `fixpilot.yaml` |
| **Pre-flight** | Clean git tree, correct branch, fix category check | `guardrails.py pre-flight` |
| **Post-fix** | Diff limits, build, test, lint, secret scan | `guardrails.py post-fix` |
| **Agent** | Minimal changes, never auto-merge, revert on any failure | Agent instructions |
| **Recovery** | Any failure → revert all changes, log, notify team | Automatic |

**Core rule: FixPilot NEVER auto-merges. Every fix creates a draft PR for human review.**

---

## Repo Knowledge Base

When you run `/bug-configure`, the plugin builds a knowledge profile for each repo:

```
╔══════════════════════════════════════════════════════
║ social-posts (local)
╠══════════════════════════════════════════════════════
║ Language:      Go
║ Frameworks:    gRPC, Temporal, VStore
║ Test Command:  go test -mod=vendor ./...
║ Build Command: go build -mod=vendor ./...
║ Test Framework:go test (109 test files)
║ Entry Points:  server/main.go
║ Error Patterns:verrors (custom errors), gRPC status errors
║ Config Files:  microservice.yaml, cloudbuild.yaml
║ Contributors:  suganya, aravind
╚══════════════════════════════════════════════════════
```

This knowledge enables:
- **Smarter repo detection** — matches bug context to the right repo
- **Correct build/test commands** — auto-inferred from language and project files
- **Better RCA** — knows where to look for entry points and error handling

---

## Supported Platforms

| Category | Platforms |
|----------|-----------|
| **Issue Trackers** | Jira (Cloud), Linear, GitHub Issues |
| **Git Hosts** | GitHub, GitLab |
| **Notifications** | Slack, Microsoft Teams, Google Chat |
| **Log Sources** | GCP Cloud Logging, Datadog, AWS CloudWatch |
| **Languages** | Go, Python, TypeScript/JavaScript, Java, Ruby |
| **IDE Support** | Claude Code, Cursor (dual manifest) |

---

## Architecture

```
fixpilot/
├── .claude-plugin/plugin.json       # Claude Code plugin manifest
├── .cursor-plugin/plugin.json       # Cursor IDE support
├── skills/
│   ├── bug-configure/SKILL.md       # Setup wizard
│   ├── bug-monitor/SKILL.md         # Board scanner
│   ├── bug-rca/SKILL.md             # Root cause analysis
│   └── bug-fix/SKILL.md             # Fix + PR pipeline
├── agents/
│   ├── bug-scanner.md               # Autonomous daily scanner
│   └── bug-fixer.md                 # Autonomous fixer
├── scripts/                         # Python stdlib only — zero pip deps
│   ├── config_loader.py             # YAML config parser + validator
│   ├── issue_tracker.py             # Jira/Linear/GitHub Issues adapters
│   ├── repo_detector.py             # Auto-detect repo from bug context
│   ├── repo_knowledge.py            # Build repo tech stack profiles
│   ├── org_discovery.py             # Discover repos from GitHub/GitLab org
│   ├── remote_scanner.py            # Search code in remote repos via API
│   ├── git_host.py                  # GitHub/GitLab PR creation
│   ├── notifier.py                  # Slack/Teams/Google Chat webhooks
│   ├── log_fetcher.py               # GCP/Datadog/CloudWatch log search
│   └── guardrails.py                # Pre-flight + post-fix safety checks
├── templates/
│   └── fixpilot.yaml           # Fully documented example config
└── README.md
```

**Zero external dependencies.** All Python scripts use stdlib only (`urllib.request`, `json`, `subprocess`). No `pip install` required.

---

## Requirements

**Required:**
- [Claude Code](https://claude.ai/claude-code) or [Cursor](https://cursor.com) with Claude
- `gh` CLI ([install](https://cli.github.com/)) for GitHub, or `glab` for GitLab
- Python 3.8+
- Git

**Recommended (for full local verification):**
- [Docker](https://docs.docker.com/get-docker/) + Docker Compose — enables local-verifier to spin up service dependencies (Redis, Postgres, Temporal, Pub/Sub emulators) and run integration tests before creating PRs

**Optional:**
- `gcloud` CLI — for GCP Cloud Logging integration
- `aws` CLI — for CloudWatch integration

### Verification Levels by Environment

| What you have | What FixPilot can verify |
|---------------|------------------------|
| Python + Git + gh (minimum) | Unit tests, build, lint, static code trace |
| + Docker | All above + integration tests + local service run |
| + gcloud/aws | All above + production log analysis for deeper RCA |

FixPilot works without Docker — it falls back to unit tests + build + lint + static code trace. But with Docker, it can run the full service locally and verify the fix end-to-end before creating the PR.

---

## FAQ

**Q: Will it auto-merge my PRs?**
No. FixPilot always creates draft PRs for human review. It will never merge without your approval.

**Q: What if it makes a bad fix?**
Guardrails catch most issues (build/test must pass, diff limits enforced). If anything fails, all changes are reverted and you're notified. The draft PR lets you review before merging.

**Q: Does it work with private repos?**
Yes. It uses your existing `gh`/`glab` CLI auth for git operations and MCP OAuth or API tokens for issue trackers.

**Q: Can it monitor multiple Jira projects?**
Yes. Set `project: [PROJ1, PROJ2, PROJ3]` or use a custom JQL filter.

**Q: What types of bugs can it fix?**
Best at: null checks, missing error handling, off-by-one errors, type mismatches, simple logic bugs with clear stack traces. Won't attempt: schema migrations, API contract changes, auth changes, or bugs requiring domain knowledge.

**Q: Does it need my repos cloned locally?**
No. It supports `scan_mode: remote` which searches code via GitHub API and shallow-clones only when needed for fixing.

**Q: How does it know which repo a bug belongs to?**
It analyzes file paths in stack traces, searches for error strings across repos, matches labels and repo names, and uses tech stack patterns (Go stack trace → Go repo).

---

## License

MIT
