# Adapter contract

An adapter is an executable named after its verb (`build`, `deploys`,
`flags`, `rollout`) in an adapter folder under `$CLOSE_THE_LOOP_HOME`, with
an optional `<verb>.md` of notes beside it. Any language works. `ctl` runs
it from the repo's working directory, with these set:

| Variable | Value |
|---|---|
| `CTL_ORIGIN` | the repo's origin, as `host/owner/repo` |
| `CTL_REPO_ROOT` | the repo's top-level directory |
| `CTL_ADAPTER_DIR` | the adapter folder, for templates and helper files |

## `describe`

Every adapter answers `describe` with one line per subcommand:

```
<sub> <kind> <usage>
```

`kind` is one of:

- `read`: looks something up. Safe to run any time.
- `write`: changes something outside this machine (starts a build, creates a
  dashboard, sets a flag). `ctl` refuses it unless the arguments include
  `--yes`, and the agent passes `--yes` only after the user agrees in the
  conversation. Adapters should refuse without `--yes` too.
- `human`: only a person can do it. The subcommand prints the steps.

## Subcommands by verb

Implement the ones the company can support. Names below are the shared
vocabulary; an adapter may add others.

| Verb | Subcommand | Kind | Answers |
|---|---|---|---|
| `build` | `has <sha>` | read | Is there a built artifact containing this commit? |
| `build` | `how` | read | How is a build made? (commands, labels, who) |
| `build` | `trigger <sha>` | write | Start a build containing this commit |
| `deploys` | `contains <sha> [--service S,...] [--env E]` | read | Do the deployed versions contain this commit? |
| `deploys` | `latest <service> [--env E]` | read | What's deployed for one service, when, by whom |
| `flags` | `get <key>` | read | The flag's value, where it lives, its scope |
| `flags` | `set <key> <value>` | write or human | Change it |
| `rollout` | `create <template> [k=v ...]` | write | Make a monitoring artifact (notebook, dashboard) |
| `rollout` | `check <template> [k=v ...]` | read | One compact health summary |

## Exit codes

| Code | Meaning | What the agent does |
|---|---|---|
| 0 | Yes, done, healthy | Move on |
| 1 | No, not yet, unhealthy | Wait (`ctl wait`) or report |
| 2 | Usage error | Fix the call; read `describe` |
| 3 | Unknown: the source failed or can't tell | Say so; don't guess an answer |
| 4 | Human step | Relay the printed steps to the user |
| 5 | Delegate | Make the tool call printed on the first line |

`ctl wait` stops on 0, 2, 4 or 5, and keeps polling on 1 and 3.

## Output

Print for a reader who pays for every line:

- The first line is the answer in one line: `contains 0/522 missing 500 unknown 22`.
- Then at most a few lines of detail, worst first, such as the missing
  services or the failing signal. Put `--all` behind anything longer. `ctl` cuts output at 40
  lines regardless.
- Name the source and what it can't see on one line:
  `source: deploy-tracker (records deploys made through the deploy tool)`.
- Never print raw API responses, secrets, or record contents. Summarise
  counts and names.

## Delegation (exit 5)

Some sources are reachable only through a tool the agent has and a script
doesn't, such as an MCP server holding the credentials. Then the adapter
writes the tool's arguments to a JSON file and prints:

```
delegate mcp <tool-name> <path-to-args.json>
<one line on what the result means, e.g. "no row = the key is unset = off">
```

The agent calls `<tool-name>` with the file's JSON as its arguments and
reads the result itself. Prefer a delegated call that returns a summary
(a server-side script, a `GROUP BY` query) over one that returns rows.
Delegated reads are still reads; delegated writes are still writes, so a
`write` subcommand that delegates still needs `--yes` first.
