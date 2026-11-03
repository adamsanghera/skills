# Example: a documentation plan at layout lock

This is a worked example for Phase 1, Step 2 (iterate with the user). It is a
plan that went through three rounds of review, about 30 comment threads, and
was then locked. Read it
before drafting a layout, to see the level of detail a lockable plan reaches,
and use the lessons below as a checklist for each review round.

The plan has more sections than `templates/documentation-plan.md`. The extra
sections are where most review rounds spent their time: what exists today,
the end-state workflow the tree feeds, open decisions with a leaning and an
owner, and how the investigation runs.

## What the review rounds changed

Each lesson names the change it came from, so the reasoning carries to other
layouts.

1. **Organize the grounded layer the way the source data is organized.** The
   first draft had one 0x doc per provider. Each source table already held
   every provider's rows, and the redesign layer works table by table, so 0x
   became one doc per table family with providers as fixed-order subsections.
   The cost was that a provider's story spread over several docs, so the 0x
   overview's matrix became the per-provider entry point.
2. **Fold small cross-cutting docs into the docs they cut across.** Volume,
   secrets and identity docs became subsections of each family doc. A
   separate doc survives only when it spans several docs as a baseline for a
   later layer (attribution) or belongs to none of them (encryption keys).
3. **A census counts surfaces, not implementations.** A "raw SQL and joins"
   doc was dropped: how a query is written did not matter, and which app
   reads or writes which data did. The one useful part, reads combined with
   other tables, became an attribute in the taxonomy. Ask for a taxonomy
   by need, not a count.
4. **Each doc lives in the layer whose question it answers.** A catalog of
   the RPCs that exist today moved from the API-design layer to the grounded
   layer. Migrating callers moved from the API-design layer to the rollout
   layer.
5. **Design before placement when the design can change the placement.** The
   table design moved ahead of the keyspace choice, because a key that
   embeds a repo id would change which keyspace fits.
6. **Run layers in parallel only when the later one needs nothing from the
   earlier.** 0x and 1x were drafted as parallel. The user pushed back: sorting
   readers by what they need from a row requires knowing what a row means.
   They became sequential.
7. **Name things to disambiguate early.** `grant` became `account_grant`, to
   keep it apart from grants the provider issues. `dao` became
   `cross-db-daos`.
8. **Mark the effort each doc deserves.** One doc is labeled a low-effort
   sketch, not authoritative. Another is labeled "needs a bullet-proof
   answer", with the reason, and "Done when" requires it.
9. **When the user drops a concern you think is still open, list the cases
   and ask.** The user deleted a deletes-and-consistency doc as solved by
   cutting readers and writers over together. The agent listed five cases
   that cutover leaves open. The user took positions on four and wanted the
   fifth worked through.
10. **Carry unsettled discussion into the doc that owns it.** Those positions
    went into the hydration-strategy doc as dated starting positions, not
    into more plan revisions.
11. **Open questions get an owner, a leaning and a trigger.** Each row in
    "Still open" names the leaning with its confidence, and the layer or
    finding that answers it. "The agent proposes after 1x" is a valid answer.
12. **Docs that depend on findings are provisional.** A possible id-rewrite
    doc is described under its layer with a `TODO(investigate:…)`, instead of
    being added or left out now.
13. **Settle where the tree lives before lock.** Someone else would pick the
    work up within the month, so the tree is checked in under `docs/` and
    every doc must read cold. The move waited until the review round closed,
    because comment threads are keyed by file path.

---

# Connection store: documentation plan

This plan lays out the doc tree for moving provider connection data out of
the main database and into `connections-db`, behind `connections-api` RPCs.
Provider connection data here means app installations, user OAuth tokens,
protected scopes and GitLab service account tokens. The tree feeds a
`/create-spec` for GitHub, the first provider through the migration. Nothing
here is investigated yet. This doc settles the layout so each section can be
filled in on its own.

## Driving question

What tables, DAOs, RPCs and rollout mechanics let every reader and writer of
provider connection data talk to `connections-api`, so the store behind it
can move from the main database to per-provider `connections-db` keyspaces
one provider at a time, without downtime and with a rollback at every step?

## Where this starts

- **The data lives in the main database, in tables named for GitHub.**
  `github_installations` holds GitHub App installations and also stands in
  for self-managed GitLab and Bitbucket connections. gitlab.com and Azure
  DevOps have no row in it. `github_refresh_tokens` holds user OAuth tokens
  for several providers and doubles as the map from an Acme user to a
  provider user. `protected_scopes` and `gitlab_service_account_tokens` are
  smaller.
- **Many services read and write these tables directly.** ORM calls, raw SQL,
  and row ids that cross process boundaries all depend on the main database's
  shape. 1x sorts them into a taxonomy by what each one needs from the row,
  not only a count. NOTE(unverified:direct-reader-taxonomy)
- **`connections-api` already serves the settings page's connection RPCs.**
  They are moving off the monolith's `SettingsService` as
  `ConnectionSettingsService`, behind forward and shadow flags. Those RPCs
  still read and write the main database, and their shapes mirror its tables
  rather than what callers need.
- **`connections-db` exists and holds no auth data.** It is a sharded MySQL
  database with a sharded `github` keyspace and an unsharded `github_lookup`
  keyspace. Today it holds PR state, repo access and reference rows (host,
  app, actor, org, team). `connections-db-client` is its DAO package.
- **A grant table migration is already in flight inside the main database.**
  `installation_tenants` records which teams or users may use an
  installation, written alongside the owner columns on
  `github_installations`.
- **The leading idea is that every Acme association goes through one
  `account_grant` table.** No installation or connection row in
  `connections-db` holds an Acme user or team id. A many-to-many
  `account_grant` table records which Acme user, team or organization may use
  it. The name keeps it apart from grants that GitHub itself issues. 0x
  documents every place attribution lives today, and 2x explores this model
  in depth before choosing it.
- **This project replaces an earlier draft RFC for a connection datastore.**
  That RFC aimed at the same end state with a different store and rollout.
  Its current-state appendix (reader inventory, write paths, leaks, who can
  decrypt) is a starting point that every section verifies against code
  before relying on it.

## The migration this tree supports

For each provider, in descending order of traffic (GitHub first, at more than
80% of traffic NOTE(unverified:github-traffic-share), which the 0x overview
checks explicitly):

1. Build the provider's tables in its lookup keyspace.
2. Build the DAOs for the main database and for `connections-db`.
3. Build the `connections-api` RPCs that compose the DAOs.
4. Move every reader and writer onto `connections-api`, with the flag set to
   the main database.
5. Build hydration: async upserts, a bulk backfill, or both.
6. Flip the flag so reads and writes go to `connections-db` together. A read
   that misses `connections-db` falls back to the main database and queues an
   async upsert of the rows it returned, so `connections-db` fills in over
   time.

Much later, when table stats show no reads or writes, drop the main-database
tables and their DAO.

Steps 1 to 3 are per provider, but the RPCs in step 3 and the cross-provider
reads in the DAO serve all providers from day one. A provider that has not
migrated yet answers from the main database through the same RPCs.

## Known unknowns

- What each provider's rows mean: which columns each provider uses, which are
  sentinels, which are dead.
- How many rows and how much read and write traffic each provider has, per
  table.
- Every app that touches these tables, how (ORM, raw SQL, joins with other
  tables), and on which path (request, cron, webhook, workflow).
- Which flows write connection rows and other main-database rows in one
  transaction (team delete, account merge, connect callbacks), and so cannot
  keep that transaction once the stores split.
- Which reads return a list, where a miss in `connections-db` cannot be
  detected. These break the fallback in step 6 unless `connections-db` is
  complete first.
- How deletes behave across the flip, so a fallback read cannot bring back a
  row that `connections-db` already deleted.
- Whether secrets can live in the lookup keyspace, which the webhook writers
  also reach, or need their own keyspace and database role.
- What the hot paths cost today (connection status checks, installation
  lookups, token leases) and what an RPC hop adds.
- How the flag is keyed (provider, table, user or team, or a fixed key) and
  what one evaluation per read costs.

## Scope

### In scope

- The four table families named above, for every provider that writes to
  them.
- Tables the four cannot be modeled without, documented in 0x and placed into
  migration scope only if 2x shows they cannot be separated:
  `enterprise_hosts`, `installation_tenants`, `installation_settings`, and the
  token columns on `gitlab_repos` and `bitbucket_repos`.
  TODO(author:adjacent-table-scope)
- Every app that reads or writes these tables, whether through
  `SettingsService`, `connections-api`, or the main database directly.
- The GitHub table design in full, including whether it belongs in the
  unsharded lookup keyspace or the sharded one. The working assumption is the
  lookup keyspace, and 2x tests it from first principles.
- The DAO, RPCs and rollout mechanics, designed for all providers and
  detailed for GitHub.

### Out of scope

- The table design for GitLab, Bitbucket and Azure DevOps beyond a sketch
  that shows the GitHub design extends to them. Each gets its own pass when
  its turn in the loop comes.
- Repository settings tables, apart from credential columns.
- Running provider calls inside `connections-api` instead of handing out
  tokens. The RPCs here may return tokens to callers that need them.
- The PR and repo-access tables already in `connections-db`, except where an
  auth table must line up with them (host ids, account ids).
- Webhook ingestion. The installation webhooks are documented as writers in
  1x, and the webhook pipeline itself belongs to its owner.

## Doc tree

The tens digit is the layer and the ones digit is the doc. Lower layers
describe what exists. Higher layers describe what we will build. Each layer
with five or more docs gets a folder with its own `00-overview.md`.

```
connection-store/
├── documentation-plan.md
├── scratch.md
├── appendix-data-sources.md
├── 00-provider-data-models/
├── 10-apps/
├── 20-model-redesign/
├── 30-cross-db-daos/
├── 40-rpcs/
├── 50-migration/
├── 97-NN-{decision}.md
├── 98-NN-{risk}.md
├── 99-summary.md
└── reviews/
```

### 0x: how each table family works today, per provider

Grounded and factual. One doc per table family, because each table already
holds several providers' rows, and 2x redesigns family by family. Inside each
doc, providers get one subsection each, in a fixed order: GitHub, GitLab,
Bitbucket, Azure DevOps. Every subsection has the same parts:

- what a row means
- which columns are live, deprecated or sentinel
- how rows are created, refreshed and deleted
- which columns are secrets
- row counts and read and write rates

GitHub's subsections go deep. The others go deep enough to show how they
differ.

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | One matrix: table family × provider, with row counts and what a row means. Rolls up the per-provider volume from each family doc and states GitHub's share of rows, reads and writes, which confirms or corrects the provider order. |
| `01-installations-and-connections.md` | `github_installations` and its stand-in rows for other providers, Azure DevOps organization links, Bitbucket app installations. What each provider's row means and how its id is encoded. |
| `02-user-oauth-tokens.md` | `github_refresh_tokens` for each provider, and its second job as the map from an Acme user to a provider user, with the readers that use only that map. |
| `03-protected-scopes.md` | `protected_scopes`: what it protects, how each provider's org or group is identified, how renames heal. |
| `04-service-account-tokens.md` | `gitlab_service_account_tokens` at the team level, and the per-repository token columns on `gitlab_repos` and `bitbucket_repos`. |
| `05-attribution.md` | Every place an Acme user, team or organization is attached to a connection row today: owner columns, `installation_tenants`, and anything else. The baseline for the grant-table model in 2x. |
| `06-hosts-and-settings.md` | `enterprise_hosts` and `installation_settings`: what the four families need from them, and whether they can stay behind. |
| `07-decryption-and-keys.md` | Which encryption keys protect these columns and which services can decrypt them. This is an IAM fact that belongs to no single table, so it gets its own short doc. |

### 1x: every app that touches these tables

Grounded and factual. Built from code search and traffic data, starting from
the RFC appendix and checking every entry. The unit of interest is the
surface: which app reads or writes which data, and why. How the query is
written is not. 1x covers the four families and the adjacent tables, because
whether those migrate depends on who reads and writes them.

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | The taxonomy of readers and writers: classes by what the caller needs from the row (a token, an installation for a repo, the installations a user or team can use, an Acme user for a provider user, a protection check, and so on), by access shape (point read, list, scan, or a read combined with other tables), and by path (request, cron, webhook, workflow). Each app sits in one or more classes. The classes are the access patterns 2x and 4x design for. |
| `01-settings-service.md` | The catalog of `SettingsService` connection RPCs now moving to `connections-api`: each method, what it reads and writes, its traffic, and every caller. All of them retire. 4x builds its RPCs from this, and 5x moves each caller off it. |
| `02-connections-api-internal.md` | The same catalog for token minting, the internal provider service and the per-provider access services, plus how each resolves an installation or token. |
| `03-direct-readers.md` | Code outside those services that reads the tables directly, grouped by owning area (background agents, code review bot, billing, admin tools, others). What each one actually needs from the row, tagged with its taxonomy class. |
| `04-writers-and-lifecycle.md` | Every write: connect and callback flows, installation webhooks, token refresh, token mint failures that delete rows, team delete, account merge. Which writes share a transaction with other tables. |
| `05-stored-references.md` | Places outside these tables that keep a copy of one of their ids: a job payload that carries an installation row id, another database that stores an installation id or a sentinel such as `-1`, a Redis key or a metric tag built from one. Each breaks if `connections-db` rows get new ids or ids change type, so 2x needs this list before it chooses ids, and 5x needs it to plan any rewrite. |

### 2x: towards a new set of data models in `connections-db` for GitHub

Speculative. Seeded from the access patterns 1x finds, and bound by the
conventions the existing `connections-db` tables already follow (types,
collations, bookkeeping columns, guard rules). The table design comes before
keyspace placement, because a key choice such as embedding a repo id would
change where the tables belong.

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | The proposed tables, and how each 1x access pattern is served by them. |
| `01-access-patterns.md` | Every class from the 1x taxonomy, with key, cardinality and rate. Includes the cross-provider reads, such as all of a user's installations. 3x and 4x both build on this doc. |
| `02-entities.md` | What an installation, a connection, a user credential, an identity link, an account grant and a protected scope are, independent of provider. Which ones the provider owns and which ones only Acme knows. |
| `03-account-grants.md` | The model where every Acme association goes through one many-to-many `account_grant` table and no connection row holds an Acme id. Grant kinds (ownership versus an explicit extra grant), principal types (user, team, organization), how deletes on either side clean up without foreign keys, how "all of a user's installations" reads, and whether grants live per provider or in a shared keyspace. Ends in a 97 decision. TODO(author:shared-keyspace-allowed) |
| `04-github-tables.md` | The GitHub tables, independent of keyspace: columns, keys, indexes, writes, deletes, size. How they line up with the existing host, app, actor and org rows. Flags any key that would tie a table to a repo. |
| `05-keyspace-placement.md` | Whether the tables from 04 belong in the unsharded lookup keyspace or the sharded one, argued from their keys, size and growth, read and write rates, any read that needs sharded rows, and the unsharded keyspace's limits. Ends in a 97 decision that tests the working assumption. TODO(investigate:auth-keyspace-placement) |
| `06-secrets.md` | Where token columns live, which database role can read them, which key encrypts them. TODO(author:secrets-keyspace) TODO(author:key-split-scope) |
| `07-other-providers.md` | **A low-effort sketch, not authoritative.** About a page, written last and quickly. It only checks that nothing in the GitHub design blocks GitLab, Bitbucket or Azure DevOps. Their real design happens in their own pass through the loop. |

### 3x: the cross-db DAOs

Speculative. DAOs are lower level than the 2x access patterns and need not
map one to one with them. The 4x RPCs match the access patterns and compose
DAO calls to serve them. Each DAO has a main-database implementation and a
`connections-db` implementation, chosen per call by a feature flag. Only
GitHub needs a `connections-db` implementation for now.

The DAOs live in `connections-db-client`, beside its existing DAOs and in
their style. That package would then also hold the main-database DAOs. How
to structure that is a decision to align on before 3x starts in earnest.
TODO(author:main-dao-home)

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | The DAO set, where it lives, and how 4x RPCs compose it. |
| `01-interface.md` | Methods and return types, built from the 2x access patterns but lower level: the smallest reads and writes that the RPCs compose. Provider-neutral and provider-specific methods. Whether DAOs return API types or internal types that the RPC layer converts. |
| `02-main-db-dao.md` | The main-database implementation over today's tables, including sentinel decoding, so nothing above the DAO sees the old shape. Blocked on `TODO(author:main-dao-home)`. |
| `03-connections-db-dao.md` | The `connections-db` implementation for GitHub, using `connections-db-client`'s DAO patterns. |
| `04-flag-routing.md` | How a call picks a store: flag name, key, and evaluation cost per call. Reads and writes for one provider follow the same flag, and its key must be stable per row so a row's reads and writes always agree. |
| `05-cross-provider-queries.md` | **Needs a bullet-proof answer.** How a query that spans providers (all of a user's installations, all of a team's connections) returns a correct, complete result while some providers read `connections-db` and others read the main database. This is the first concern other engineers will raise about a per-provider migration. Ends in a 97 decision. |
| `06-caching.md` | Starts from the shared Redis memoize helper (`memoize`, `memoizeBatch`, and `evict` with per-key eviction versions), which allows long TTLs with eviction on every write. Which reads it fronts, how eviction hooks into each DAO write, and how lists are cached and evicted. TODO(investigate:memoize-reachable-from-connections-api) |

### 4x: the `connections-api` RPCs

Speculative. Each RPC matches an access pattern from 2x and composes 3x DAO
calls. None mirrors a main-database table.

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | The service or services, and the full RPC list with the access pattern each one serves. |
| `01-rpc-catalog.md` | Each RPC's request, response, errors, idempotency, traffic estimate, and the DAO calls it composes. Traffic and callers come from the existing-RPC catalogs in 1x. |
| `02-authz.md` | Who may call each RPC, and which RPCs may return a secret. |
| `03-latency-and-availability.md` | Latency budget per hot RPC against today's direct read, and the availability `connections-api` must meet for its busiest caller. |

### 5x: moving readers and writers onto `connections-db`

Speculative. The rollout mechanics for one provider, written for GitHub.
Readers and writers for a provider cut over together on one flag. After the
cutover, a row in `connections-db` is the latest version. On a miss, the main
database holds the latest version, because nothing writes it for that
provider anymore.

| Doc | Questions it answers |
| --- | --- |
| `00-overview.md` | The per-provider loop above, with entry and exit criteria for each step and the rollback at each step. |
| `01-cutover.md` | The single flag flip for one provider: entry criteria, the flag and its ramp, and how each caller observes it. The cases the cutover leaves open are worked through in `03-hydration-strategy.md`. |
| `02-read-fallback.md` | The read path on a miss: read the main database, return the rows, queue the async upsert. Queue, dedupe, ordering against a concurrent write, failure handling. |
| `03-hydration-strategy.md` | How `connections-db` fills up: an async upsert queued by each fallback read, a one-time bulk backfill, or both, with pros and cons of each. Also works through the cases the cutover leaves open, starting from Adam's positions (2026-11-03): a delete removes the row from both stores; a write to a row `connections-db` lacks upserts the full entity, never a partial row; list reads return a deduplicated union of both stores until hydration completes, which is probably unavoidable; flag propagation across pods is not a concern. Rollback after the cutover is the open one, since writes after it exist only in `connections-db`. TODO(investigate:post-cutover-rollback) |
| `04-caller-migration.md` | Every caller of every existing RPC, and every app that reads the main database directly, with its move onto the new RPCs, the order, and the lint rule that stops new direct reads. |
| `05-observability.md` | Metrics and dashboards that show fallback rate, hydration progress, per-RPC latency and errors, so each step's exit criteria can be read off a chart. |
| `06-main-db-retirement.md` | The table stats that show the main-database tables are unused, and the order in which those tables, their DAOs, the old key and the old grants go away. |

Provisional: if 1x's stored-references doc finds copies of ids that must
change when 2x picks new ids, 5x gets one more doc on rewriting them (job
payloads in flight, other databases, cache keys, dashboards). If 2x keeps ids
that existing copies still resolve, 5x does not need it.
TODO(investigate:stored-reference-rewrites)

### 97, 98, 99: decisions, risks, summary

- `97-NN-{decision}.md`: one doc per decision that later layers depend on.
  Candidates:
  - every Acme association goes through one `account_grant` table
  - the GitHub auth tables live in the lookup keyspace, not the sharded one
  - how cross-provider reads stay correct during a per-provider migration
  - where secrets live
  - whether a shared keyspace exists
  - where main-database DAOs live
- `98-NN-{risk}.md`: one doc per risk. Candidates:
  - a delete of a row only the main database holds comes back through a
    fallback read
  - a list read silently misses rows while `connections-db` fills up
  - rolling back after the cutover loses writes that exist only in
    `connections-db`
  - `connections-api` becomes a hard dependency on hot paths
  - flows that write several tables lose their single transaction
  - secrets become readable by services outside `connections-api`
- `99-summary.md`: the rollup that feeds `/create-spec`.

Both lists are provisional and grow as 0x and 1x land.

## Decisions

### Decided

- Readers and writers for a provider cut over to `connections-db` together,
  on one flag. (Adam, 2026-11-03)
- Hydration is weighed in 5x as async upserts, a bulk backfill, or both.
  (Adam, 2026-11-03)
- The `connections-db` DAOs live in `connections-db-client`, and only GitHub
  needs one for now. (Adam, 2026-11-03)
- The tree is checked in under `docs/connection-store/`, because someone else
  is expected to pick up this workstream before the end of November 2026.
  Every doc must be readable without the context of the sessions that wrote
  it. (Adam, 2026-11-03)
- The layout was locked on 2026-11-03. It can still change as findings land,
  but changes are recorded in `scratch.md`.

### Still open

None of these block 0x. Each has an owner and a point where it gets answered.

| Marker | Question | Leaning | Answered when |
| --- | --- | --- | --- |
| `TODO(author:adjacent-table-scope)` | Do hosts, tenant grants, install settings and the repo credential columns migrate with the four, or only get documented? | Likely migrate (Adam, not confident). | After 1x, from who reads and writes those tables. 1x inventories them alongside the four. |
| `TODO(author:main-dao-home)` | How do main-database DAOs sit in `connections-db-client` beside the `connections-db` DAOs? | None yet. | The agent proposes a structure before 3x starts, and Adam aligns on it. |
| `TODO(author:secrets-keyspace)` | Can token columns sit in the lookup keyspace, or do they need their own keyspace and role so only `connections-api` can read them? | None yet. | The agent proposes after 1x, from who can reach the lookup keyspace today. |
| `TODO(author:key-split-scope)` | Is moving secrets to a key only `connections-api` can use part of this project? | None yet. | The agent proposes after 1x, from 0x's decryption doc and 1x's reader list. |
| `TODO(author:shared-keyspace-allowed)` | May cross-provider grants and identity links live in a small shared keyspace, or must each provider's keyspace hold its own? | Partitioned per provider (Adam, ~80%). | In 2x, argued from first principles after 1x, together with the keyspace placement, since the two are tied. |

## How the investigation runs

- **Order.** 0x runs first. 1x starts once the 0x overview has its key
  findings, because sorting readers by what they need from a row depends on
  knowing what each provider's row means. 2x starts once the 1x overview has
  its key findings. 3x starts after 2x and after the main-database DAO home
  is aligned. 4x starts once the 3x interface exists, because RPCs compose
  DAO calls. 5x starts after 3x and 4x, except `03-hydration-strategy.md`,
  which can start after 2x.
- **Between layers.** Before a layer starts, the previous layer's overview
  lists its tensions and open questions, and each one becomes a question in a
  doc of the next layer. For that reason, a layer's topic docs are seeded
  when the layer starts. Until then its folder holds only an index that lists
  the planned docs.
- **Subagents.** 0x splits into one agent per table family doc (01 to 07).
  1x splits into one agent per doc (01 to 05). Each agent owns only its
  files. Overviews, including the 1x taxonomy and the 0x volume rollup, are
  written by the lead from the agents' findings.
- **Evidence.** Code search for shapes and call sites. Read-only production
  queries for row counts, column usage per provider, and table stats. APM
  traces for RPC and query rates. Git history for why columns exist. Every
  number goes in `appendix-data-sources.md` with its query and date.
- **Markers.** Docs use `TODO(author:…)`, `TODO(investigate:…)`,
  `NOTE(unverified:…)`, `NOTE(boundary:…)`, `NOTE(simplification:…)` and
  `FUTURE(…)`, with one id per open question reused across docs.
- **Prose.** Docs follow the legible-prose rules and pass its linter before
  review.

## Prior art

- The draft connection-datastore RFC and its current-state appendix, for the
  reader inventory, write paths, leaks and the installation versus connection
  distinction.
- The `SettingsService` migration plan and its RPC list, for what
  `connections-api` already serves.
- The `connections-db` table specs and foundation spec, for keyspace
  conventions and the DAO package's design.

## Done when

The tree is ready for `/create-spec` when:

- 0x and 1x have no open `TODO(investigate:…)` or `NOTE(unverified:…)`
  markers, and every number has a source.
- Every access pattern in 2x maps to tables and keys in 2x, an RPC in 4x,
  and the DAO calls that RPC composes in 3x.
- 3x gives a bullet-proof answer for cross-provider reads during a
  per-provider migration.
- 5x handles each cutover case in `03-hydration-strategy.md` with a
  mechanism, not a caveat.
- Every `TODO(author:…)` above has an answer recorded in a 97 doc.
- A reader can write the GitHub PR stack for steps 1 to 4 of the loop from
  the tree alone.
