# Reproduction Protocol

## The 3 Rules of Bug Reproduction

1. **Reproduce BEFORE fixing.** Never write a fix without a failing test that proves the bug exists.
2. **Hypothesis first, code second.** Form a theory about what's wrong before searching code. This focuses the investigation.
3. **One hypothesis at a time.** Test the most likely cause first. Don't shotgun-debug by changing multiple things.

## Evidence Quality Ladder

| Quality | Source | Confidence boost |
|---------|--------|-----------------|
| **Best** | Failing test that reproduces the bug | +0.20 |
| **Strong** | Stack trace with file:line | +0.15 |
| **Good** | GCP log entries matching the error | +0.10 |
| **Okay** | Screenshot showing the error | +0.10 |
| **Weak** | "Sometimes happens" with no repro steps | -0.10 |
| **None** | "It's broken" with no details | -0.20 |

## Language-Specific Reproduction Patterns

### Go
```go
func TestBugName_WhenCondition_ShouldBehavior(t *testing.T) {
    // Arrange — set up the exact scenario from the bug report
    // Act — trigger the code path
    // Assert — verify the bug occurs (this should FAIL currently)
    assert.Equal(t, expected, actual)
}
```

### Python
```python
def test_bug_name_when_condition():
    # Arrange
    # Act
    # Assert — this should FAIL currently
    assert result == expected
```

### TypeScript
```typescript
it('should [expected behavior] when [condition]', () => {
    // Arrange
    // Act
    // Assert — this should FAIL currently
    expect(result).toEqual(expected);
});
```

## When You Can't Reproduce

If after 3 hypotheses you still can't reproduce:
1. Check if the bug is environment-specific (prod-only config, specific data)
2. Check if the bug is timing-dependent (race condition, timeout)
3. Check if the bug was already fixed by a recent commit (git log)
4. Add logging/tracing and ask for a re-occurrence
