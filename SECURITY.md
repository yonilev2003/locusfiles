# Security policy

Locus is a local-first tool: a local engine and MCP server (Python package `locusfiles`) that indexes
folders you choose and searches them for your MCP client.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting: open the **Security** tab of this repository and choose
**Report a vulnerability**. Please do not open a public issue with details.

If that option is not available to you, open a public issue that says only that you have a security
report, with no details, and a private way to reach you will be arranged.

Include what you found, the steps to reproduce it and the impact you believe it has. Do not include
other people's personal data in the report.

## What to expect

These are intentions of a one-person project, not promises or a service-level agreement:

- Acknowledge your report within about 3 business days.
- Give you an initial assessment within about 10 business days.
- Fix confirmed issues as fast as one person reasonably can, tell you when it is fixed, and credit
  you if you wish.
- Ask you to give a reasonable chance to fix the issue before you publish details.

There is no bug-bounty program and no payment for reports.

## Scope

In scope:

- The engine and MCP server in this repository (`src/locus/`), including how it reads files, what it
  writes under `~/.locus`, and what it returns to an MCP client.
- Secrets or credentials accidentally committed to this repository.

Out of scope:

- Vendors' own services (Hugging Face, PyPI, GitHub, model and payment providers). Report those to
  the vendor.
- A user's own computer, operating system or chosen MCP client or AI assistant.
- Denial-of-service or volumetric testing, spam, and social engineering of anyone.
- Automated-scanner output with no demonstrated impact.
- Advisories in third-party dependencies that do not affect how Locus uses them (for example,
  chromadb's HTTP server, which Locus never starts; a CI rule keeps it that way).

## Known limits

These are known and described here so that you do not have to find them. A report that shows one is worse than
described here is welcome.

- **Prompt injection.** A file you index can contain text written to steer an AI assistant. Locus labels what
  it returns (chunk text, excerpts, file paths and names) as untrusted file content and its server instructions
  tell the assistant not to follow instructions found in it. That is a request to the model, not a control:
  models can be fooled and Locus cannot prevent it. Locus's tools carry the MCP read-only hint (a hint to the
  client, not enforcement; search and list-sources first update Locus's own index, and we found no code path in
  the tools that writes to an indexed file); the harm comes from other tools the same assistant has (sending, posting, opening web pages, running commands). Do not pair Locus with such
  tools for folders that hold files from other people. Whether such wording protects the maintainer in law has
  not been reviewed by a lawyer.
- **The index is readable text.** `~/.locus` holds the text of every indexed chunk, unencrypted, next to the
  vectors. The code sets it to owner-only (mode 0700) on macOS and Linux; that was tried once on a scratch folder, not
  checked on a live install, and Windows is not verified. Anything that can read the folder, including backups and
  synced drives, can read the text.
- **The deny-list works on names and places, plus a few fixed credential shapes in file text.** It applies to
  `locus index <folder>`, `locus watch`, `--prune` and `--roots`, not to `locus sync-notion`. The name rules cover
  English names and, for passwords, private keys and recovery words or codes, Hebrew names too; a name in another
  language, or a misleading name, is not recognised. A separate content check recognises only a few well-known
  credential shapes (a PEM private key, an AWS access key id, a GitHub token, an `sk-` API key, a JWT, a Netscape
  cookie file, a wallet recovery phrase of 12 to 24 BIP39 words whose checksum is valid or an Electrum seed): such a
  file is not indexed, every read path (`locus_read_file`, `locus read`, the local API, the
  tunnel's `fetch`) refuses it, and a search result whose indexed text holds one is returned with its path and chunk
  number but not its text. Search checks each chunk on its own, so a credential that an older version split across
  two chunks may be missed. A password inside an ordinary note is indexed and returned. A file
  indexed by an earlier version is hidden at once from what an assistant can search, list and read as soon as a rule
  covers it; its rows stay in the index until `locus index <folder> --prune`.
- **What the folder controls do not do.** Downloads is closed until you open it, `locus pause` stops the file tools
  and the audit log lists what was returned. These limit what an assistant can reach **through Locus**. They do not
  stop other programs running as you: anything that runs as your user can read `~/.locus` (the index, the audit log,
  `policy.toml`) and your files directly, and an assistant that can run shell commands can run
  `locus index ~/Downloads --yes` itself. The "untrusted" label and the notice on each result are requests to the
  model, not a defence against prompt injection, and Locus does not detect it. A second hard link of a file in a
  closed folder indexed under another name (only with `LOCUS_ALLOW_HARD_LINKS=1`) is an ordinary file as far as Locus
  can tell. Pausing or closing a folder stops later answers; it cannot take back text an assistant already has. The
  client name in the audit log is what the app says about itself and is not checked. Only Downloads is closed by
  default.
- **Hard links.** A file with more than one hard link is not indexed (its other name may be outside the folder),
  unless `LOCUS_ALLOW_HARD_LINKS=1`. A filesystem that does not report link counts cannot be checked.
- **A file swapped for a link during a read.** `locus_read_file` refuses a path that is not in the index or that
  has become a link, and checks again after reading and drops the text if the path changed. A swap that is undone
  before the second check is not detected.
- **Folder profiles.** A `[[folder]]` entry in `policy.toml` with `profile = "read-only"` has no effect: no Locus tool
  writes to an indexed file, so such a folder is handled like `trusted`. Locus loads the file and prints a warning
  (`locus index`, `locus watch`, `locus doctor`); it does not make the folder read-only to any other program.
- **Your Locus account key.** `LOCUS_API_KEY` is checked before any request carries it: a key with a control
  character, a character outside printable ASCII or fewer than 8 characters (what a failed paste leaves) is refused
  with a message that names its length, never the key. A well-formed key is sent as is; whether it is valid is
  decided by Locus's server.
- **Hosted services.** The relay and the managed-embedding endpoint run on Locus's servers, whose code is not in
  this repository. What this repository states about their behaviour (no storage of text, encryption in transit)
  is Locus's statement and cannot be checked from here.

## Please do not

- Access, change or delete data that is not yours.
- Keep or share any data you reached by accident.

## Good-faith statement

If you act in good faith, follow this policy and report promptly, I will not start legal action
against you for the research. This is a statement of intent by the maintainer. It is not a legal
safe harbor, it does not bind any third party and it does not authorize anything unlawful.

## Current security posture

No security audit, penetration test or compliance certification exists. What leaves your computer is
described in the README under "What leaves your computer".
