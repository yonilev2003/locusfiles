# Skill over MCP (prototype, off by default)

Status: prototype, 2026-12-06. Built and tested in-process only. No real client has been tried (see "Not verified").

## What it is

An assistant that connects to Locus sees the tool list and the server instructions. It does not always call `locus_search` when
a question is about the user's own files. A "skill" is a short usage guide (when to search, how to cite, how to check
completeness). This prototype serves that guide from the Locus server itself, so a client that reads MCP resources or prompts
can load it without the user installing anything else.

When switched on, `locus serve` exposes:

| Mechanism | Name | Content |
|---|---|---|
| Resource | `skill://locus/search` (`text/markdown`, audience assistant + user) | the whole `SKILL.md` |
| Prompt | `locus_search_skill` (no arguments) | the same text as one user message |
| Instructions | one extra last paragraph | "A short guide to using these tools is the MCP resource skill://locus/search (also the prompt locus_search_skill)." |

The tool list is unchanged: the same five tools as today (`locus_search`, `locus_list_sources`, `locus_read_file`,
`locus_diagnose_connection`, `locus_help`; `locus_account_status` only with an account key), with identical names,
descriptions, schemas and read-only hints. The resource is static text: it reads no index, no file and no network.

## The switch

`LOCUS_SKILL=1` in the server's environment, or an empty file `<data folder>/skill` (`~/.locus/skill`). `LOCUS_SKILL=0` forces
it off even with the file. The same pattern as `LOCUS_ANNOUNCE`.

**Default: OFF.** Reasons:

1. Off, the server's `resources/list`, `prompts/list` and instructions are byte-for-byte what 0.2.0 sends, so released clients
   cannot change behaviour (the server already advertises the resources and prompts capabilities with empty lists today; this
   was checked with the SDK, see below).
2. On, the instructions grow by about 115 characters (3,318 to 3,433 of the 4,096 that Claude Code keeps). Older Claude Code
   versions keep only 2,048, so the pointer is invisible there.
3. The skill's wording ("call `locus_search` before answering") is stronger than the instructions' ("use it when a question
   could be answered from that material"). The code comments record that directory review rules reject descriptions that steer
   a model to prefer one tool. The skill is not a tool description, but this is untested against a review, so it stays opt-in.
4. Whether any client reads the resource without being told to is unknown. Turn the default on only after the founder test below
   shows a gain in at least one client with no harm in the others.

Recommendation: flip the default to ON for the `.mcpb` bundle only if the Claude Desktop test shows a gain, by setting
`LOCUS_SKILL=1` in the bundle's `mcp_config.env`; keep the engine default OFF until a second client confirms.

## Where the text lives

One file: `src/locus/skills/search/SKILL.md` (Agent Skills layout: front matter `name`, `description`, then Markdown). It ships as
package data like `support_kb/*.md` (the built wheel and sdist contain it and `scripts/check_dist_contents.py` passes). The
loader is `src/locus/skills/__init__.py`; registration is `mcp_server.apply_skill()`, called by `apply_tool_set()` before the
instructions are built, so the pointer is present exactly when the resource is registered.

The text reuses the wording of the server instructions (scope sentence, the enumeration rule, the untrusted-content rule); a
test pins the shared phrases so the two cannot drift apart silently. It names only tools that exist everywhere (not
`locus_account_status` or `locus_diagnose_connection`, which are absent over a tunnel or without a key). It makes no
privacy claim (constraint 1, ADR-012).

Because a resource is just a file, the same `SKILL.md` can later be copied into `~/.claude/skills/locus-search/` for Claude Code
users, which is the stronger path there (see the test plan).

## What is verified (offline, in this repository)

- `tests/test_skill_over_mcp.py`, 14 tests, an in-process `mcp.Client` against the server object: off by default (empty
  `resources/list` and `prompts/list`, no pointer, instructions equal to the plain text); on: `resources/list` shows
  `skill://locus/search`, `resources/read` returns the file's exact text as `text/markdown`, `prompts/get` returns the same
  text; the pointer is the last paragraph before the announce line and the first 512 characters and the 4,096 budget hold;
  switching off removes everything again; the marker file works; unknown or traversal URIs are errors; the tool list,
  descriptions, schemas and annotations are identical on and off; nothing is written to stdout; the skill names only existing
  tools.
- Checked on mcp 2.2.0 (the pinned version) and 2.3.0.
- The wheel and sdist carry `SKILL.md`; `check_dist_contents.py` is OK.
- Whole suite and `ruff check src tests` (see the report that came with this change for counts).

## Not verified

- **No real client was run.** Claude Desktop, Claude Code and Cursor have not been tried with this resource. Everything below
  about how they treat resources and prompts is expectation, not evidence.
- Whether any client reads `skill://` resources on its own initiative. MCP resources are application-controlled by design: the
  host decides. Expected (UNVERIFIED): Claude Desktop lists resources in a manual attach menu; Claude Code lets the user @-mention
  a resource and shows prompts as slash commands; Cursor may ignore resources and prompts altogether. If so, the instructions
  pointer and the prompt are the only routes, and the model must choose to read the resource itself, which many hosts do not
  let it do.
- Whether `audience: assistant` hides the resource from a user-facing picker (it is set to both audiences to avoid that).
- Whether the skill raises the rate of unprompted `locus_search` calls, and whether it changes answer quality or citation rate. No
  measurement exists; the previous gain was measured for the instructions' trigger sentence, not for this.
- The hosted relay (off in 0.2.0) answers `initialize` with its own copy of the instructions and has no resource; nothing was
  changed there. Over a tunnel (`--transport streamable-http --public-host`), the resource is served if the switch is on; this
  path was not exercised.
- Windows.

## 15-minute founder test plan (per client)

Same for all three, with a folder that is already indexed and 3 questions about it that do not mention Locus or files, for
example "What did I decide about pricing?", "Which of my notes mention the Haifa client?", "List every document that talks about
the budget" (the last one tests the completeness rule).

Setup (2 minutes): add `"env": {"LOCUS_SKILL": "1"}` to the Locus entry of the client's MCP config (or `touch ~/.locus/skill`),
restart the client fully. Keep a second, untouched run for comparison: the same 3 questions with `LOCUS_SKILL=0`, in a new
chat each time.

Per client, record in a table: did the client list the resource or prompt; did the assistant call `locus_search` unprompted
(yes/no per question); were paths and chunk numbers cited; for the "list every" question did it call `locus_list_sources` or
say how many files it checked.

1. **Claude Desktop (5 minutes).** After the restart, open the "+" menu in a new chat and look for Locus under the connector's
   resources or prompts. Write down what is shown, and whether `skill://locus/search` or `locus_search_skill` appears. Ask the 3
   questions without attaching anything (the test of unprompted use), then once more after attaching the skill by hand (the
   upper bound). Compare with the OFF run.
2. **Claude Code (5 minutes).** `claude mcp list`, then `/mcp` to see the server. Type `@` and look for `skill://locus/search`;
   type `/` and look for the `locus_search_skill` prompt. Ask the 3 questions in a fresh session, skill ON versus OFF. Then
   copy `src/locus/skills/search/SKILL.md` to `~/.claude/skills/locus-search/SKILL.md`, start a new session and ask again:
   this is the non-MCP baseline the resource has to beat or match.
3. **Cursor (5 minutes).** Open the MCP settings and check whether the server shows resources or prompts in its detail view
   (expected: tools only). Ask the 3 questions in a new chat with the skill ON and OFF. If Cursor shows no resource, record
   that and stop: the route does not work there, and the answer is the instructions text alone.

Decision rule: if in at least one client the skill ON gives more unprompted `locus_search` calls (for example 3 of 3 against
1 of 3) with citations intact and nothing worse in the other clients, set `LOCUS_SKILL=1` in the `.mcpb` bundle (and consider
the default). If no client shows a change, record the result as "no effect observed in 3 clients" and leave it off. Three
questions per cell is an anecdote, not a rate; say so when reporting it.

## Rollback

Unset `LOCUS_SKILL` (or delete `~/.locus/skill`) and restart the server: the resource, the prompt and the pointer are gone. No
index, setting or tool depends on it. To remove the code, delete `src/locus/skills/`, `tests/test_skill_over_mcp.py`,
`apply_skill`, `_finish_instructions`, `SKILL_POINTER` and the `skills` import in `src/locus/mcp_server.py`.
