# FixPilot — Agent Catalog

## Architecture

```
Orchestrators (thin — spawn step agents)
├── bug-scanner    → board-scanner → deep-analyzer → analysis agents (parallel) → triage-engine
└── bug-fixer      → rca-investigator → tdd-test-writer → code-implementer → self-reviewer → local-verifier → pr-creator

Step Agents (one concern each)
├── scan/
│   ├── board-scanner        Fetches bugs from issue tracker (4-query protocol)
│   ├── deep-analyzer        Follows all links, extracts all evidence
│   └── triage-engine        Classifies FIX IT / SKIP with confidence scores
├── analysis/               (spawned in parallel)
│   ├── go-bug-analyst       Go-specific: nil checks, error handling, Temporal, VStore
│   ├── python-bug-analyst   Python-specific: None handling, Flask, exceptions
│   ├── frontend-bug-analyst TypeScript/Angular: rendering, data loading, state
│   └── security-analyst     ALWAYS runs: credentials, injection, auth bypass
├── fix/
│   ├── rca-investigator     Hypothesis-driven root cause analysis
│   ├── tdd-test-writer      Writes failing test BEFORE fix
│   ├── code-implementer     Implements minimal fix, all call sites
│   ├── self-reviewer        9-point diff review, silent fix loop
│   ├── local-verifier       Run tests, build, lint, integration, smoke test — GATE before PR
│   └── pr-creator           Structured PR + notification (only after verifier passes)
└── learn/
    ├── outcome-recorder     Auto-checks PR statuses, records outcomes
    └── pattern-analyzer     Extracts improvement patterns, generates suggestions
```

## Orchestration Flow

```
Hourly cron fires
  │
  ├─ outcome-recorder     ← check previous PR statuses, record outcomes
  ├─ pattern-analyzer     ← analyze patterns, generate suggestions
  │
  ├─ board-scanner        ← 4 JQL queries (To Do + stuck + Done + open)
  │
  ├─ For each bug:
  │   ├─ deep-analyzer    ← follow all links, extract evidence
  │   ├─ PARALLEL:
  │   │   ├─ go/python/frontend-bug-analyst (based on repo language)
  │   │   └─ security-analyst (always)
  │   ├─ triage-engine    ← merge findings, classify FIX IT / SKIP
  │   │
  │   └─ If FIX IT:
  │       ├─ rca-investigator   ← hypothesis-driven RCA
  │       ├─ tdd-test-writer    ← failing test
  │       ├─ code-implementer   ← minimal fix, all call sites
  │       ├─ self-reviewer      ← 9-point checklist loop
  │       ├─ local-verifier     ← GATE: new test + full suite + build + lint + integration
  │       │   └─ If NEEDS_REWORK → back to code-implementer
  │       └─ pr-creator         ← draft PR + notify (only after READY_FOR_PR)
  │
  └─ scan-complete notification (summary of all bugs processed)
```

## Agent Count: 17

| Category | Count | Agents |
|----------|-------|--------|
| Orchestrators | 2 | bug-scanner, bug-fixer |
| Scan | 3 | board-scanner, deep-analyzer, triage-engine |
| Analysis | 4 | go-bug-analyst, python-bug-analyst, frontend-bug-analyst, security-analyst |
| Fix | 6 | rca-investigator, tdd-test-writer, code-implementer, self-reviewer, **local-verifier**, pr-creator |
| Learn | 2 | outcome-recorder, pattern-analyzer |

## Confidence Calibration

All agents that produce findings use numeric confidence scores:

| Level | Threshold | Boosters | Reducers |
|-------|-----------|----------|----------|
| HIGH | 0.80+ | Stack trace +0.15, GCP logs +0.10, screenshot +0.10, failing test +0.15 | |
| MODERATE | 0.60-0.79 | Code search narrows scope +0.10, comments with triage +0.05 | No error message -0.15, intermittent -0.10 |
| LOW | <0.60 | | Multiple causes -0.10, no repro steps -0.10 |

## Agent Selection Matrix

| Repo language | Analysis agents spawned |
|---------------|------------------------|
| Go | go-bug-analyst + security-analyst |
| Python | python-bug-analyst + security-analyst |
| TypeScript | frontend-bug-analyst + security-analyst |
| Java/Ruby/Other | security-analyst only |

| Bug characteristic | Orchestrator behavior |
|-------------------|----------------------|
| To Do + clear trace | HIGH confidence → fast path through all fix agents |
| To Do + vague | MODERATE → deep-analyzer + analysis agents add evidence |
| In Progress >2 weeks | Investigate → deep-analyzer reads comments for blocker |
| Done recently | Spot-check → deep-analyzer + triage-engine verify fix completeness |
| "Infrastructure" label | triage-engine challenges → almost always FIX IT |

## Output Contracts

Every agent that produces findings returns JSON matching its schema. This enables:
- **Parallel execution** — agents don't need each other's output format to run simultaneously
- **Merge/dedup** — triage-engine merges findings by file:line
- **Learning** — outcome-recorder parses structured data for pattern analysis
- **PR generation** — pr-creator assembles structured PR from all agent outputs
