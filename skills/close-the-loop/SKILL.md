---
name: close-the-loop
description: Follow a merged change all the way to production and confirm it works there - is the commit in a built artifact, is it deployed to the services that need it, is its feature flag on, and is the rollout healthy - through per-company adapters kept outside every repo. Use after merging a PR that someone has to ship, when asked "is my change deployed / live / out yet", when turning on a flag or monitoring a rollout, or when setting up adapters for a new company or repo.
---

# Close the loop

A merge isn't the end of a change. Someone still has to build it, deploy
it, turn it on and watch it. This skill walks that loop, asking each
question in the cheapest reliable way, through adapters: small scripts
that know how one company builds, deploys, flags and monitors.

Adapters hold company details (hostnames, dashboard IDs, internal tools),
so they never go in a repo, this one included. They live in
`~/.config/close-the-loop/` (or `$CLOSE_THE_LOOP_HOME`), and
`registry.toml` there maps a repo's origin to an adapter folder:

```toml
[[adapter]]
match = "github.com/acme/*"   # glob on host/owner/repo; first match wins
use = "acme"                  # folder beside registry.toml
```

Run everything through `scripts/ctl` in this skill's folder. It finds the
adapter for the repo you're in, refuses writes without `--yes`, and cuts
long output.

```bash
CTL=~/.claude/skills/close-the-loop/scripts/ctl   # or wherever this skill is installed
$CTL which      # which adapter serves this repo
$CTL doctor     # what each verb can do; read the <verb>.md notes it lists
```

If `which` finds no adapter, offer to write one with the user (see
Writing adapters). Don't improvise the loop from scratch each time.

## The loop

Work out first which steps this change needs. A docs change may stop at
merge; a change behind a flag isn't done until the flag is on and the
rollout looks healthy. Then, for commit `<sha>` (the merge commit):

1. **Build.** `$CTL build has <sha>` says whether an artifact contains it. If not, `$CTL build how` says how,
   and `$CTL build trigger <sha>` starts one if the adapter can (a write:
   ask first).
2. **Deploy.** `$CTL deploys contains <sha> --service <the services that run the code>` says which of them run it.
   Scope it to the services the change touches; the whole fleet's answer
   is noise. To wait, run `$CTL wait deploys contains <sha> --service ...`
   in a background shell: it polls quietly and prints only the final
   answer.
3. **Flag.** `$CTL flags get <key>` reads its current value. Changing it is a write or a human
   step. Say what the change does and where (global or per service), and
   who it affects, and let the user decide.
4. **Watch.** `$CTL rollout create <template> k=v ...` once per rollout
   (a write: ask first), then `$CTL rollout check <template> ...` for the
   one-line summary while it rolls out. Give the user the link the
   adapter prints.
5. **Close out.** Record where things landed wherever the work is
   tracked (a board card, the PR, the ticket), with links.

Read `<verb>.md` before using a verb for the first time in a session. The
notes say what the source can't see, such as deploys made outside the
deploy tool, or a flag that's one global key. Mention those limits when
you report an answer.

## Rules

- **Exit codes mean what `reference/contract.md` says:** 0 yes, 1 not
  yet, 2 bad call, 3 unknown, 4 human step, 5 delegate. Report a 3
  as unknown. Never turn it into a yes or a no.
- **Writes need the user's yes in this conversation.** Pass `--yes` only
  after asking about that specific write. Approval for one write doesn't
  extend to the next one.
- **Human steps (4) go to the user verbatim**, with any link the adapter
  printed. On a board, put them on the card as an ask.
- **Delegation (5)** prints `delegate mcp <tool> <args.json>`. Call that
  tool with the file's JSON, and interpret the result using the line after
  it.
- **Stay cheap.** Trust the adapter's summary line and don't re-fetch the
  raw source to double-check it unless the answer looks wrong. Use
  `--all` only when the user needs the full list. Wait with `ctl wait` in
  the background, never with a polling loop in the conversation.

## Writing adapters

When a repo has no adapter, or a verb is missing, interview the user and
write it with them. Ask:

- **build:** what artifact ships (image, package, bundle), how its version
  maps to a commit, and how a build starts (on merge, a label, a manual
  dispatch).
- **deploys:** where the deployed version of each service is recorded, and
  what bypasses that record. Is there a ground-truth check, like the
  running image tag?
- **flags:** where flags live, whether they're global or per
  service/tenant/percentage, and how a person changes one.
- **rollout:** which dashboards or notebooks already watch this kind of
  change, and which few signals mean "roll back".

Then write the adapter folder under `~/.config/close-the-loop/<name>/`:
one executable per verb that answers `describe`, plus `<verb>.md` notes.
Add the registry entry, and finish with `$CTL doctor`.
`reference/contract.md` is the full contract. `examples/acme/` is a
complete adapter for an invented company, to copy from.

Test each read subcommand against a commit you know the answer for (one
deployed last week, one merged an hour ago) before relying on it.
