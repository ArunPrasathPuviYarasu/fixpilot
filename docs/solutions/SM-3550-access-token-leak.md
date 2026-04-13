---
issue_key: SM-3550
problem_type: security
category: credential_exposure
repo: social-posts
confidence: 0.85
resolution: utility_function
files_changed: 7
rework_count: 1
rework_reasons: [missed_call_sites, wrong_layer]
---

# SM-3550: access_token leaked in profileImageUrl

## Problem
Social platform APIs (Facebook Graph) include `access_token` in profile image URLs. The social-posts service passed these tokens through to 5 API response call sites, exposing credentials to every client.

## Root Cause
`mapToProtobufService()` in `internal/api/adapters/social_service.go:59` set `ProfileImageUrl` directly from the CS SDK without sanitization.

## Fix
Created `util.SanitizeProfileImageURL()` as a shared utility in `internal/util/sanitize_url.go`. Applied to all 5 call sites:
1. `adapters/social_service.go` — mapToProtobufService
2. `adapters/social_service.go` — BlogConnectionToSocialService
3. `converters/facebook_mention.go`
4. `posts/post.go` — ToProto
5. `multilocationposts/service/list.go`

## Lessons Learned
1. **Always `git grep` before fixing** — first attempt only fixed 1 of 5 call sites
2. **Security sanitization belongs in utility, not adapter** — first attempt put logic in wrong architectural layer
3. **Check BlogConnectionToSocialService too** — it also sets ProfileImageUrl from external data
