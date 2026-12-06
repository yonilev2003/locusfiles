#!/usr/bin/env node
"use strict";
// Locus .mcpb launcher (UNVERIFIED in a real Claude Desktop; see packaging/mcpb/README.md).
//
// It does two things and nothing else:
//   1. runs `locus serve` (MCP over stdio) from the PyPI package, pinned to one version, through uv;
//   2. in the background, indexes the ONE folder the user picked in the install dialog.
//
// Constraint 5 (AGENTS.md): nothing but MCP protocol may reach stdout. This file never writes to stdout.
// The server child inherits stdin/stdout/stderr directly (so the protocol never passes through this
// process); the indexer child gets stdout redirected to stderr. All our own messages go to stderr.
//
// Local-first (constraint 1): LOCUS_EMBEDDER is forced to "local" (on-device ONNX model). No key, no
// hosted embedder, no network call for embeddings. The only downloads are the Python packages (PyPI)
// and, once, the on-device model files (Hugging Face), both on first run.

const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SPEC = process.env.LOCUSFILES_SPEC || "locusfiles[local]==0.2.0"; // the build script checks this against src/locus/__init__.py
const FOLDER = (process.env.LOCUS_FOLDER || "").trim();
const IS_WIN = process.platform === "win32";

function log(msg) {
  process.stderr.write(`locus-mcpb: ${msg}\n`);
}

// Claude Desktop is a GUI app: on macOS it does not inherit the shell PATH, so ~/.local/bin (where the
// official uv installer puts uv) and /opt/homebrew/bin are usually NOT on PATH. Look there explicitly.
function findUv() {
  const exe = IS_WIN ? "uv.exe" : "uv";
  const home = os.homedir();
  const dirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  dirs.push(
    path.join(home, ".local", "bin"),
    path.join(home, ".cargo", "bin"),
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/usr/bin"
  );
  if (IS_WIN && process.env.LOCALAPPDATA) {
    dirs.push(path.join(process.env.LOCALAPPDATA, "Programs", "uv"), path.join(process.env.LOCALAPPDATA, "uv", "bin"));
  }
  for (const dir of dirs) {
    const candidate = path.join(dir, exe);
    try {
      fs.accessSync(candidate, fs.constants.X_OK);
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch (_) {
      /* not here */
    }
  }
  return null;
}

const uv = findUv();
if (!uv) {
  log("uv was not found. Locus runs through uv (https://docs.astral.sh/uv/).");
  log("Install it once (macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh ; Windows: winget install astral-sh.uv), then restart Claude Desktop.");
  process.exit(127);
}

if (FOLDER && !fs.existsSync(FOLDER)) {
  log(`the folder you chose does not exist any more: ${FOLDER}. Search will work only on what is already indexed.`);
}

const env = {
  ...process.env,
  LOCUS_EMBEDDER: "local", // forced: on-device embeddings only in this bundle
  PYTHONUTF8: "1", // Windows: avoid cp1252 stdio surprises
  PYTHONUNBUFFERED: "1",
};
delete env.LOCUS_FOLDER;

const base = ["tool", "run", "--from", SPEC];

// 1. The MCP server. stdio is inherited: Claude Desktop talks to it directly.
const server = spawn(uv, [...base, "locus", "serve"], { stdio: ["inherit", "inherit", "inherit"], env, windowsHide: true });

// 2. The one-folder index, in the background, so the first answer does not wait for the whole first index.
//    `--yes`: the user picked this folder in the install dialog, that is the consent. The home folder as a
//    whole is still refused by `locus index` itself, and its deny-list (keys, passwords, browser profiles) applies.
let indexer = null;
if (FOLDER && fs.existsSync(FOLDER)) {
  log(`indexing ${FOLDER} in the background (first run also downloads the on-device model; this can take minutes).`);
  indexer = spawn(uv, [...base, "locus", "index", FOLDER, "--prune", "--yes"], {
    stdio: ["ignore", 2, 2], // the index report goes to stderr, never stdout
    env,
    windowsHide: true,
  });
  indexer.on("exit", (code) => log(`background index finished (exit ${code}).`));
  indexer.on("error", (err) => log(`background index could not start: ${err.message}`));
} else if (!FOLDER) {
  log("no folder was chosen; serving whatever is already indexed.");
}

function stopAll(signal) {
  for (const child of [indexer, server]) {
    if (child && child.exitCode === null) {
      try {
        child.kill(signal);
      } catch (_) {
        /* already gone */
      }
    }
  }
}

server.on("error", (err) => {
  log(`could not start locus serve: ${err.message}`);
  stopAll("SIGTERM");
  process.exit(1);
});
server.on("exit", (code, signal) => {
  stopAll("SIGTERM");
  process.exit(code === null ? (signal ? 1 : 0) : code);
});
for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"]) {
  process.on(sig, () => stopAll(sig));
}
// Claude Desktop closes our stdin when it stops the extension; the server child sees EOF on the same pipe and exits,
// which fires the 'exit' handler above.
