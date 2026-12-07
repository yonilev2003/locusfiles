---
name: troubleshooting
description: What to do when Locus is not working (לא עובד, שגיאה, התקנה), its tools are missing or skipped, a Locus tool returns an error, or searches come back empty for no clear reason. Use for any problem with Locus itself, and for questions about installing, connecting, updating, privacy, the licence or erasing data. Run locus_diagnose_connection first when it is among the tools, then locus_help with the problem it reports or the user's own words, and cite the page it returns.
---

# When Locus itself is the problem

Questions about using or fixing Locus (install, connect, privacy, errors, licence, erasing data) are not questions about the user's files. Answer them from Locus's own help pages, not from memory.

## Order

1. If `locus_diagnose_connection` is among the tools, call it. It reports the Locus, Python and OS versions, the embedder and whether its key is present, the data folder, the collection and its chunk count, the index state (not indexed, stale or ready) and the last configuration error. Its report never contains API key values, file contents or file paths. Set `check_remote` to true only when the problem involves managed embeddings, the account, or a web or phone AI app. It is not offered over a tunnel; without it, go to the next step.
2. Call `locus_help` with the problem the report shows, or the user's own words, or the exact error text. It returns the best-matching help articles in full, each with its page on the Locus website: cite that page. It works offline and cannot change anything.
3. Tell the user the fix in plain steps. If a step needs a terminal command, give it to them. Do not run commands on your own initiative.

## Tools missing or not used

- If no Locus tools are listed at all, the AI app has not loaded the server, or it cannot run a local server at all (some web and phone apps cannot). You cannot fix that from inside the conversation: tell the user to check the app's list of connected servers (MCP servers), restart the app, and run `locus doctor` in a terminal. `locus setup --list` shows the apps Locus can connect to.
- If the tools are listed but you did not use them for a question about the user's own files, search first (see the search-protocol skill).
- `locus pause` stops every file tool at once, and `locus resume` undoes it. If a tool says that Locus is paused, tell the user.

## Terminal checks the user can run

- `locus doctor` diagnoses common setup problems.
- `locus status` shows the version, the index size, the files pending, whether Locus is paused, the embedder and which AI apps have Locus set up.
- `locus audit` shows what the file tools handed over lately: calls, characters and paths, never file text.
- `locus feedback` opens a prefilled GitHub issue. Locus sends nothing itself.

## Do not

- Do not guess a cause that the report does not show.
- Do not promise that Locus works with an app or a system that the help pages do not list as tested.
