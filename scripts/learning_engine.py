#!/usr/bin/env python3
"""
Learning engine for fixpilot.

Tracks every fix attempt — what worked, what failed, what was reworked.
Uses this history to compound improvements: better triage, better approach
selection, better code quality over time.

Storage: .claude/fixpilot/learning/

Usage:
    python3 scripts/learning_engine.py record-fix <KEY> <outcome> [--details JSON]
    python3 scripts/learning_engine.py record-review <KEY> <verdict> [--feedback TEXT]
    python3 scripts/learning_engine.py analyze
    python3 scripts/learning_engine.py suggest <KEY>
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

LEARNING_DIR = Path(".claude/fixpilot/learning")
FIXES_FILE = LEARNING_DIR / "fixes.json"
PATTERNS_FILE = LEARNING_DIR / "patterns.json"
IMPROVEMENTS_FILE = LEARNING_DIR / "improvements.md"


def _ensure_dir():
    LEARNING_DIR.mkdir(parents=True, exist_ok=True)


def _load_json(path: Path) -> list:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, IOError):
            pass
    return []


def _save_json(path: Path, data):
    _ensure_dir()
    path.write_text(json.dumps(data, indent=2, default=str))


# ── Record Outcomes ───────────────────────────────────────────

def record_fix(issue_key: str, outcome: str, details: dict = None):
    """Record a fix attempt outcome.

    outcome: "merged" | "reworked" | "rejected" | "failed"
    details: {repo, files_changed, lines_changed, approach, rework_reason,
              confidence (HIGH/MODERATE/LOW), call_sites_found, call_sites_fixed, ...}
    """
    fixes = _load_json(FIXES_FILE)
    entry = {
        "issue_key": issue_key,
        "outcome": outcome,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "details": details or {},
    }
    fixes.append(entry)
    _save_json(FIXES_FILE, fixes)


def record_review(issue_key: str, verdict: str, feedback: str = ""):
    """Record human review feedback on a PR.

    verdict: "approved" | "changes_requested" | "commented"
    feedback: reviewer's comment — what was wrong, what was good
    """
    fixes = _load_json(FIXES_FILE)
    # Find the most recent fix for this issue and annotate it
    for fix in reversed(fixes):
        if fix["issue_key"] == issue_key:
            if "reviews" not in fix:
                fix["reviews"] = []
            fix["reviews"].append({
                "verdict": verdict,
                "feedback": feedback,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            break
    _save_json(FIXES_FILE, fixes)


# ── Pattern Analysis ──────────────────────────────────────────

def analyze():
    """Analyze all fix history and extract improvement patterns."""
    fixes = _load_json(FIXES_FILE)
    if not fixes:
        print("No fix history yet.")
        return {}

    total = len(fixes)
    outcomes = {}
    rework_reasons = {}
    repo_stats = {}
    approach_stats = {}

    for fix in fixes:
        # Count outcomes
        outcome = fix.get("outcome", "unknown")
        outcomes[outcome] = outcomes.get(outcome, 0) + 1

        # Count rework reasons
        details = fix.get("details", {})
        if outcome == "reworked" and details.get("rework_reason"):
            reason = details["rework_reason"]
            rework_reasons[reason] = rework_reasons.get(reason, 0) + 1

        # Count per-repo success rate
        repo = details.get("repo", "unknown")
        if repo not in repo_stats:
            repo_stats[repo] = {"total": 0, "merged": 0, "reworked": 0, "failed": 0}
        repo_stats[repo]["total"] += 1
        repo_stats[repo][outcome] = repo_stats[repo].get(outcome, 0) + 1

        # Track approach effectiveness
        approach = details.get("approach", "unknown")
        if approach not in approach_stats:
            approach_stats[approach] = {"total": 0, "merged": 0, "reworked": 0}
        approach_stats[approach]["total"] += 1
        approach_stats[approach][outcome] = approach_stats[approach].get(outcome, 0) + 1

    # Extract review feedback patterns
    feedback_themes = []
    for fix in fixes:
        for review in fix.get("reviews", []):
            if review.get("verdict") == "changes_requested" and review.get("feedback"):
                feedback_themes.append(review["feedback"])

    patterns = {
        "total_fixes": total,
        "outcomes": outcomes,
        "merge_rate": outcomes.get("merged", 0) / total if total > 0 else 0,
        "rework_rate": outcomes.get("reworked", 0) / total if total > 0 else 0,
        "top_rework_reasons": sorted(rework_reasons.items(), key=lambda x: x[1], reverse=True)[:5],
        "repo_stats": repo_stats,
        "approach_stats": approach_stats,
        "review_feedback": feedback_themes[-10:],  # last 10
    }

    _save_json(PATTERNS_FILE, patterns)

    # Generate improvement recommendations
    improvements = _generate_improvements(patterns)
    _ensure_dir()
    IMPROVEMENTS_FILE.write_text(improvements)

    return patterns


def _generate_improvements(patterns: dict) -> str:
    """Generate actionable improvement recommendations from patterns."""
    lines = [
        "# FixPilot — Improvement Report",
        f"\nGenerated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"\n## Stats",
        f"- Total fixes attempted: {patterns['total_fixes']}",
        f"- Merge rate: {patterns['merge_rate']:.0%}",
        f"- Rework rate: {patterns['rework_rate']:.0%}",
    ]

    # Rework reasons → rules to prevent them
    if patterns.get("top_rework_reasons"):
        lines.append("\n## Top Rework Reasons → Prevention Rules")
        for reason, count in patterns["top_rework_reasons"]:
            prevention = _reason_to_prevention(reason)
            lines.append(f"\n### {reason} ({count}x)")
            lines.append(f"**Prevention:** {prevention}")

    # Repo-specific insights
    if patterns.get("repo_stats"):
        lines.append("\n## Per-Repo Performance")
        for repo, stats in patterns["repo_stats"].items():
            rate = stats.get("merged", 0) / stats["total"] if stats["total"] > 0 else 0
            lines.append(f"- **{repo}**: {rate:.0%} merge rate ({stats['total']} fixes)")

    # Review feedback themes
    if patterns.get("review_feedback"):
        lines.append("\n## Recent Review Feedback")
        for fb in patterns["review_feedback"]:
            lines.append(f"- {fb[:200]}")

    return "\n".join(lines)


def _reason_to_prevention(reason: str) -> str:
    """Map a rework reason to a prevention rule."""
    rules = {
        "missed_call_sites": "ALWAYS run `git grep` before fixing. Count ALL occurrences. Fix ALL of them.",
        "wrong_layer": "ALWAYS read CLAUDE.md architecture section before coding. Match the layer.",
        "modified_generated_file": "ALWAYS check `head -5 <file>` for DO NOT EDIT. Find the source.",
        "workaround": "ALWAYS evaluate which repo the fix belongs in. Fix at source, not downstream.",
        "missing_tests": "ALWAYS write failing test BEFORE implementing fix.",
        "wrong_repo": "ALWAYS ask: where is the SOURCE of the bug? Symptom repo ≠ fix repo.",
        "incomplete_fix": "ALWAYS `git grep` the pattern AND check deep_analysis for all affected areas.",
        "wrong_error_handling": "ALWAYS read repo's error pattern from CLAUDE.md before writing error code.",
        "lazy_triage": "NEVER skip as 'infrastructure' or 'data fix' without reading the code. Redis OOM from bad TTL IS code. Missing roles from early-exit IS code.",
        "only_checked_todo": "ALWAYS scan ALL statuses: To Do + stuck In Progress (>2 weeks) + recently Done (spot-check). Never conclude 'clean' after reading 2 bugs.",
        "skipped_in_progress": "In Progress >2 weeks = potentially stuck. Read comments, find the blocker, fix it if it's code.",
    }
    # Fuzzy match
    reason_lower = reason.lower()
    for key, rule in rules.items():
        if key.replace("_", " ") in reason_lower or key in reason_lower:
            return rule
    return f"Review the fix approach for '{reason}' — add a specific prevention check."


# ── Suggest Improvements for Current Fix ──────────────────────

def suggest(issue_key: str) -> list:
    """Based on past mistakes, suggest what to watch out for on this fix."""
    patterns = _load_json(PATTERNS_FILE)
    if not patterns:
        return ["No learning data yet — proceed with standard protocol."]

    suggestions = []

    # If high rework rate, emphasize self-review
    rework_rate = patterns.get("rework_rate", 0)
    if rework_rate > 0.3:
        suggestions.append(f"High rework rate ({rework_rate:.0%}) — triple-check self-review before committing.")

    # Add prevention rules for top rework reasons
    for reason, count in patterns.get("top_rework_reasons", []):
        prevention = _reason_to_prevention(reason)
        suggestions.append(f"Past issue ({count}x): {reason} → {prevention}")

    # Check repo-specific performance
    # Load issue data to see which repo
    issue_dir = Path(f".claude/fixpilot/issues/{issue_key}")
    repo_detection = issue_dir / "repo_detection.json"
    if repo_detection.exists():
        detection = json.loads(repo_detection.read_text())
        repo = detection.get("repo_name", "")
        repo_stats = patterns.get("repo_stats", {}).get(repo, {})
        if repo_stats:
            merge_rate = repo_stats.get("merged", 0) / repo_stats.get("total", 1)
            if merge_rate < 0.5:
                suggestions.append(f"Low merge rate in {repo} ({merge_rate:.0%}) — extra careful with this repo's conventions.")

    if not suggestions:
        suggestions.append("No specific warnings — proceed with standard protocol.")

    return suggestions


# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 scripts/learning_engine.py record-fix <KEY> <outcome> [--details JSON]")
        print("  python3 scripts/learning_engine.py record-review <KEY> <verdict> [--feedback TEXT]")
        print("  python3 scripts/learning_engine.py analyze")
        print("  python3 scripts/learning_engine.py suggest <KEY>")
        sys.exit(1)

    command = sys.argv[1]

    if command == "record-fix":
        key = sys.argv[2]
        outcome = sys.argv[3]
        details = {}
        if "--details" in sys.argv:
            details = json.loads(sys.argv[sys.argv.index("--details") + 1])
        record_fix(key, outcome, details)
        print(f"Recorded: {key} → {outcome}")

    elif command == "record-review":
        key = sys.argv[2]
        verdict = sys.argv[3]
        feedback = ""
        if "--feedback" in sys.argv:
            feedback = sys.argv[sys.argv.index("--feedback") + 1]
        record_review(key, verdict, feedback)
        print(f"Recorded review: {key} → {verdict}")

    elif command == "analyze":
        patterns = analyze()
        if patterns:
            print(f"Analysis complete:")
            print(f"  Total fixes: {patterns['total_fixes']}")
            print(f"  Merge rate: {patterns['merge_rate']:.0%}")
            print(f"  Rework rate: {patterns['rework_rate']:.0%}")
            if patterns.get("top_rework_reasons"):
                print(f"  Top rework reasons:")
                for reason, count in patterns["top_rework_reasons"]:
                    print(f"    - {reason}: {count}x")
            print(f"\nFull report: {IMPROVEMENTS_FILE}")

    elif command == "suggest":
        key = sys.argv[2]
        suggestions = suggest(key)
        print(f"Suggestions for {key}:")
        for s in suggestions:
            print(f"  - {s}")

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
