---
name: fp:resolve-pr-feedback
description: "Resolve PR review feedback on FixPilot's draft PRs. Evaluates each reviewer comment, fixes valid issues, and pushes updates. Use when a reviewer leaves comments on a FixPilot PR."
argument-hint: "[PR number, PR URL, or blank for current branch's PR]"
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
user_invocable: true
---

# Resolve PR Review Feedback

When a reviewer comments on a FixPilot PR, this skill evaluates each comment and resolves it.

## References

- `references/feedback-resolution-protocol.md` — evaluation criteria and resolution patterns

## Arguments

Parse `$ARGUMENTS`:
- PR number (`953`), PR URL (`https://github.com/org/repo/pull/953`), or blank (detect from current branch)

## Protocol

### Phase 1: Fetch PR and Reviews

```bash
gh pr view <number> --json number,title,body,headRefName,reviews,comments
gh api repos/<owner>/<repo>/pulls/<number>/comments
gh api repos/<owner>/<repo>/pulls/<number>/reviews
```

### Phase 2: Categorize Each Comment

For each reviewer comment, classify:

| Category | Action |
|----------|--------|
| **Valid bug** — reviewer found a real issue in the fix | Fix it immediately |
| **Valid style** — naming, formatting, convention mismatch | Fix it immediately |
| **Valid scope** — missed call site, incomplete fix | Fix it — this is a rework |
| **Question** — reviewer asking for clarification | Add reply with explanation |
| **Nit** — minor suggestion, optional | Fix if trivial, explain if not |
| **Wrong** — reviewer misunderstands the change | Reply with explanation + evidence |

### Phase 3: Fix Valid Issues

For each valid comment:
1. Read the repo's CLAUDE.md (coding rules still apply)
2. Make the fix
3. Run self-reviewer (9-point checklist)
4. Run local-verifier (tests + build + lint)

### Phase 4: Push and Respond

```bash
git add <files>
git commit -m "fix: address PR review feedback

- <comment 1>: <what was fixed>
- <comment 2>: <what was fixed>

Co-Authored-By: fixpilot <noreply@fixpilot>"

git push origin <branch>
```

For each comment, add a reply via `gh`:
```bash
gh api repos/<owner>/<repo>/pulls/<number>/comments/<comment_id>/replies \
  -X POST -f body="Fixed in <commit_sha>. <brief explanation>"
```

### Phase 5: Record Rework in Learning Engine

If any comments were "valid scope" (missed call site, incomplete fix), record as rework:
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/learning_engine.py record-fix <KEY> reworked \
  --details '{"rework_reason": "<reason>", "reviewer_feedback": "<comment>"}'
```

This feeds the compound learning — same mistake won't happen on the next fix.

### Phase 6: Notify

Send notification that PR feedback was resolved:
```
FixPilot — PR Feedback Resolved
PR: #953 (SM-3550)
Comments resolved: 3/3
Commits pushed: 1
```
