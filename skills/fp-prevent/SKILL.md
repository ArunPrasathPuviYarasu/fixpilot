---
name: fp:prevent
description: "After fixing a bug, analyze how to prevent similar bugs from recurring. Suggests linter rules, test patterns, code review checks, or architectural guardrails. Documents prevention in docs/solutions/."
argument-hint: "<issue-key>"
allowed-tools: Bash, Read, Write, Glob, Grep
user_invocable: true
---

# Prevent Recurrence

After fixing a bug, analyze the root cause pattern and recommend prevention measures so the SAME class of bug never happens again.

## Protocol

### Phase 1: Classify the Bug Pattern

Read the RCA and fix from `.claude/fixpilot/issues/<KEY>/`.

| Pattern | Example | Prevention |
|---------|---------|-----------|
| Missing nil check | `user.Address.City` without nil check | Linter rule: `nilcheck` |
| Credential exposure | access_token in API response | Shared sanitization utility + linter rule |
| Generated file edited | Modified mcp.go (DO NOT EDIT) | Pre-commit hook that blocks edits to generated files |
| Wrong timezone | Local time sent as UTC | API contract: always require timezone field |
| os.Exit on non-fatal | Subscription failure crashes service | Code review checklist: "Is os.Exit justified here?" |
| Missing call sites | Fixed 1 of 5 occurrences | Linter/grep check in CI for the pattern |

### Phase 2: Recommend Prevention

For each applicable prevention:

**Linter rule:**
```yaml
# Add to .golangci.yml or equivalent
linters:
  enable:
    - nilcheck  # Catches missing nil checks before dereference
```

**Pre-commit hook:**
```bash
# Block edits to generated files
git diff --cached --name-only | while read f; do
  head -5 "$f" | grep -q "DO NOT EDIT" && echo "ERROR: $f is generated" && exit 1
done
```

**Test pattern:**
```go
// Add this test pattern to the repo's test conventions
func TestFunction_WhenInputIsNil_ShouldReturnError(t *testing.T) {
    result, err := Function(nil)
    assert.Error(t, err)
    assert.Nil(t, result)
}
```

**Code review checklist item:**
Add to `.claude/rules/` or `CLAUDE.md`:
```
- [ ] os.Exit only used for genuinely fatal startup failures, not optional features
```

### Phase 3: Document in Solution Doc

Write to `docs/solutions/<KEY>-<slug>.md` with YAML frontmatter including `prevention` field.

### Phase 4: Apply If Possible

If the prevention is a linter rule or test pattern, create a follow-up PR that adds it to the repo.
