# Locus (Claude Code plugin)

This plugin registers the Locus Files MCP server so that Claude Code can search folders you choose on your own computer by meaning. Every result carries the file path and the chunk number, so you can check where an answer came from. It is open source under Apache-2.0.

## What this plugin runs

When Claude Code starts the plugin it runs `uvx --from "locusfiles[local]==0.2.1" locus serve`. That downloads the published `locusfiles` package from PyPI into uv's cache (it needs [uv](https://docs.astral.sh/uv/)) and starts a local MCP server over stdio. The first time you use it, Locus downloads a search model (134 MB) from Hugging Face; the whole install is about 530 MB on disk. The plugin contains no other code, no hooks and no scripts.

## Index a folder first

The plugin does not index anything by itself. Run this once for each folder you want searchable, then ask Claude Code a question about those files:

```bash
uvx --from "locusfiles[local]==0.2.1" locus index ~/Documents/notes
```

## Tools

`locus_search`, `locus_list_sources`, `locus_read_file`, `locus_diagnose_connection` and `locus_help`. `locus_read_file` only reads paths that are already in the index, and refuses a file whose text looks like it holds a credential.

## Where your data goes

Indexing and embeddings run on your computer. When your assistant searches, the matching excerpts go to that assistant, as they would if you pasted them in. Your raw files are never uploaded to Locus. The index is stored under `~/.locus`.

More: https://locusfiles.tech and https://github.com/yonilev2003/locusfiles
