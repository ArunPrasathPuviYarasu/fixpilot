# Changelog

## [0.1.0] - 2026-04-10

### Added
- Initial release of fixpilot Claude Code plugin
- 4 skills: `/bug-configure`, `/bug-monitor`, `/bug-rca`, `/bug-fix`
- 2 agents: `bug-scanner` (autonomous board scanner), `bug-fixer` (chief architect protocol)
- 13 Python stdlib-only scripts (zero pip dependencies)
- Issue tracker adapters: Jira (Cloud API v3), Linear (GraphQL), GitHub Issues (gh CLI)
- Git host adapters: GitHub (gh CLI), GitLab (glab CLI)
- Notification adapters: Slack (Block Kit), Microsoft Teams (Adaptive Cards), Google Chat (Cards v1)
- Log source adapters: GCP Cloud Logging, Datadog, AWS CloudWatch
- Repo knowledge builder: profiles tech stack, coding rules, generated files, test patterns
- Deep issue analyzer: follows GCP log links, screenshots, Confluence pages, GitHub PRs, linked issues
- Repo auto-detection from bug context: file paths, names, labels, tech stack matching
- Org discovery: auto-discover repos from GitHub/GitLab org
- Remote scanning: search code in remote repos via GitHub API
- Workspace bootstrapper: new user setup from org URL
- Safety guardrails: 5 levels (config, pre-flight, post-fix, agent, recovery)
- Compound learning engine: records outcomes, analyzes patterns, suggests improvements
- 4-scan triage protocol: To Do + stuck In Progress + recently Done + mislabeled
- 10-step bug-fixer protocol with 7-point architect checklist and 9-point self-review
- Dual IDE support: Claude Code + Cursor manifests
- 67 unit tests

### Proven
- Tested on 3 live Jira boards (LIS, SM, MRNA)
- 3 draft PRs shipped across 3 repos (social-posts, ai-assistants-config, platform-integrations)
- Found incomplete "Done" fix (MRNA-2289) that spot-check detected
- Google Chat notifications tested (4 event types)

### Architecture decisions
- MCP OAuth primary, API token fallback (zero config for new users)
- Board-centric monitoring (not repo-centric)
- Only 2 valid SKIP reasons: external outage, business decision
- "Infrastructure" and "data fix" are NOT valid skips — always dig into the code
- Never modify generated files — find the source
- Fix at source repo, not symptom repo
