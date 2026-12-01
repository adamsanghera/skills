---
name: gh-comments
description: Query and respond to GitHub PR review comments (inline review comments, issue-level comments, and review threads, including bot comments like BugBot) via the `gh` CLI, in Adam's commenting style. Use when asked to check, read, address, reply to, or resolve comments or feedback on a GitHub pull request.
---

# GitHub PR Comments Skill

Query and respond to PR review comments using GitHub's API via the `gh` CLI.

## Fetching Comments

GitHub has **three** comment APIs for PRs. You usually need at least two of
them to get the full picture:

| API | What it returns | Typical posters |
|-----|----------------|-----------------|
| `pulls/{pr}/comments` | Review comments (inline on diff lines) | BugBot, human reviewers |
| `issues/{pr}/comments` | Issue-level comments (not attached to code) | Vercel, other bots |
| GraphQL `reviewThreads` | Threaded review conversations | Human reviewers |

**IMPORTANT**: BugBot posts via `pulls/{pr}/comments` (the review comments
REST endpoint), NOT via GraphQL review threads. If you only query
`reviewThreads` via GraphQL, you will miss BugBot comments entirely.

### Get ALL comments on a PR (recommended default)

Always fetch both REST endpoints to avoid missing comments:

```bash
# Review comments (inline on diff — BugBot, human reviewers)
gh api repos/{owner}/{repo}/pulls/{pr_number}/comments

# Issue-level comments (bot previews, general discussion)
gh api repos/{owner}/{repo}/issues/{pr_number}/comments
```

### Review comments (inline on diff lines)

```bash
gh api repos/{owner}/{repo}/pulls/{pr_number}/comments
```

Returns an array of review comment objects:
```json
[
  {
    "id": 123456789,
    "body": "comment text",
    "user": { "login": "username" },
    "path": "path/to/file.ts",
    "line": 42,
    "created_at": "2025-01-15T...",
    "in_reply_to_id": null  // null if top-level, otherwise parent comment id
  }
]
```

### Get a user's recent PR review comments (across repos)

```bash
gh api graphql -f query='
{
  search(query: "is:pr reviewed-by:{username} repo:{owner}/{repo}", type: ISSUE, first: 50) {
    nodes {
      ... on PullRequest {
        number
        title
        reviewThreads(first: 100) {
          nodes {
            comments(first: 10) {
              nodes {
                author { login }
                body
              }
            }
          }
        }
      }
    }
  }
}'
```

### Get comments from user's recent PRs (simpler approach)

```bash
# Fetch recent PRs by the user
gh pr list --author {username} --limit 20 --json number,title

# Then fetch comments for each PR
gh api repos/{owner}/{repo}/pulls/{pr_number}/comments | jq '[.[] | select(.user.login == "{username}")]'
```

## Responding to Comments

### Reply to an existing comment thread

```bash
gh api repos/{owner}/{repo}/pulls/{pr_number}/comments/{comment_id}/replies \
  -X POST \
  -f body="your reply text"
```

The `comment_id` should be the ID of the comment you're replying to.

### Create a new review comment (not a reply)

```bash
gh api repos/{owner}/{repo}/pulls/{pr_number}/comments \
  -X POST \
  -f body="comment text" \
  -f path="path/to/file.ts" \
  -f commit_id="{sha}" \
  -F line:=42
```

## Useful jq Filters

```bash
# Filter to comments by a specific user
jq '[.[] | select(.user.login == "username")]'

# Get just comment bodies
jq '.[].body'

# Get top-level comments only (not replies)
jq '[.[] | select(.in_reply_to_id == null)]'

# Get comment id and body pairs
jq '.[] | {id, body}'
```

## Related Files

- `examples.md` - Adam's PR commenting style guide with example comments
