# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

@AGENTS.md

## Overview

**fixpilot** is a Claude Code plugin that autonomously monitors issue trackers for bugs, analyzes root causes, writes tests, implements fixes, and creates draft PRs. It acts as a chief software architect — reading CLAUDE.md from target repos, following all coding rules, finding all call sites, and never modifying generated files.

## Prerequisites

**Required:** Python 3.8+, Git, `gh` CLI (GitHub) or `glab` CLI (GitLab)
**Recommended:** Docker + Docker Compose (enables full local verification with service dependencies)
**Optional:** `gcloud` CLI (GCP logs), `aws` CLI (CloudWatch)

## Build & Test

```bash
# Run all unit tests (Python stdlib only — no pip dependencies)
python3 -m unittest scripts.test_config_loader scripts.test_repo_detector scripts.test_guardrails -v

# Compile-check all scripts
for f in scripts/*.py; do python3 -m py_compile "$f"; done

# Validate config
python3 scripts/config_loader.py validate

# Run a scan
python3 scripts/issue_tracker.py scan
```

## Architecture

```
skills/          — User-invocable skills (/bug-configure, /bug-monitor, /bug-rca, /bug-fix)
agents/          — Autonomous agents (bug-scanner, bug-fixer)
scripts/         — Python stdlib-only scripts (zero pip deps)
templates/       — Example config
.claude-plugin/  — Claude Code manifest
.cursor-plugin/  — Cursor IDE manifest
```

### Key Principles

1. **Skills are bridges** — they orchestrate tools and scripts, not duplicate logic
2. **Scripts are stdlib-only** — no pip install, no external dependencies
3. **Agents follow strict protocol** — 10-step execution, no shortcuts
4. **MCP-first auth** — OAuth via /mcp, API tokens as fallback
5. **Never modify generated files** — find the source (proto, sdkgen template, prompt)
6. **Fix at source, not downstream** — prompt bug → fix prompt repo, not backend
7. **All call sites** — `git grep` before every fix, fix ALL occurrences
8. **Self-review before commit** — read own diff, 9-point checklist
9. **Compound learning** — every fix outcome is recorded, every scan learns from past mistakes

### Script Responsibilities

| Script | Purpose |
|--------|---------|
| `config_loader.py` | YAML parser + validator (custom, no PyYAML) |
| `issue_tracker.py` | Jira/Linear/GitHub Issues scan + fetch |
| `repo_detector.py` | Match bug context to repos |
| `repo_knowledge.py` | Profile repos: tech stack, coding rules, generated files |
| `deep_analyzer.py` | Follow all links: GCP logs, screenshots, Confluence, PRs |
| `guardrails.py` | Pre-flight + post-fix safety checks |
| `notifier.py` | Slack/Teams/Google Chat webhooks |
| `learning_engine.py` | Record outcomes, analyze patterns, suggest improvements |
| `org_discovery.py` | Discover repos from GitHub/GitLab org |
| `remote_scanner.py` | Search code in remote repos via API |
| `workspace_bootstrap.py` | New user setup: discover → clone → build knowledge |
| `git_host.py` | GitHub/GitLab PR creation |
| `log_fetcher.py` | GCP Logging/Datadog/CloudWatch adapters |

## Coding Standards for This Repo

- **Python 3.8+ stdlib only** — no third-party imports in scripts
- **No pip dependencies** — the plugin must work on any machine with Python
- **Tests use unittest** — `scripts/test_*.py`, run with `python3 -m unittest`
- **YAML parser is custom** — `config_loader.py` has its own parser, not PyYAML
- **Commits** — Conventional Commits: `fix(scanner): ...`, `feat(notifier): ...`
- **No emojis** in code, commits, or PR descriptions

## Testing Requirements

- Every new script function must have unit tests
- Bug fixes to the plugin itself must include a regression test
- All 67+ tests must pass before committing
- Test files live in `scripts/test_*.py`
