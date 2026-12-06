#!/usr/bin/env bash
# Build packaging/mcpb into packaging/mcpb/dist/locus-files-<version>.mcpb with the official MCPB CLI.
# No publish, no upload. Needs node + npx (the CLI is fetched from npm, pinned below).
# The bundle is a thin launcher: the engine itself is installed at first run from PyPI by uv, pinned to the
# version in the manifest. This script refuses to build when the manifest and the engine's version disagree.
set -euo pipefail

MCPB_CLI_VERSION="${MCPB_CLI_VERSION:-2.1.2}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/packaging/mcpb"
DIST="$SRC/dist"

engine_version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/locus/__init__.py")"
manifest_version="$(node -p "require('$SRC/manifest.json').version")"
manifest_spec="$(node -p "require('$SRC/manifest.json').server.mcp_config.env.LOCUSFILES_SPEC")"
manifest_embedder="$(node -p "require('$SRC/manifest.json').server.mcp_config.env.LOCUS_EMBEDDER")"

[ "$engine_version" = "$manifest_version" ] || { echo "manifest version $manifest_version != engine $engine_version" >&2; exit 1; }
[ "$manifest_spec" = "locusfiles[local]==$engine_version" ] || { echo "LOCUSFILES_SPEC '$manifest_spec' is not locusfiles[local]==$engine_version" >&2; exit 1; }
[ "$manifest_embedder" = "local" ] || { echo "the bundle must pin LOCUS_EMBEDDER=local" >&2; exit 1; }
grep -q "locusfiles\[local\]==$engine_version" "$SRC/server/launcher.js" || { echo "launcher default spec is out of step with $engine_version" >&2; exit 1; }
node --check "$SRC/server/launcher.js"

mcpb() { npx --yes "@anthropic-ai/mcpb@$MCPB_CLI_VERSION" "$@"; }

# Stage exactly what ships: manifest, launcher, and the engine's licence texts (README and dist/ stay out).
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/server"
cp "$SRC/manifest.json" "$STAGE/"
cp "$SRC/server/launcher.js" "$STAGE/server/"
cp "$ROOT/src/locus/LICENSE" "$STAGE/LICENSE"
cp "$ROOT/src/locus/NOTICE" "$STAGE/NOTICE"

mkdir -p "$DIST"
out="$DIST/locus-files-$engine_version.mcpb"
rm -f "$out"
mcpb validate "$STAGE/manifest.json"
mcpb pack "$STAGE" "$out"
mcpb info "$out" || true
echo "built $out"
echo "UNVERIFIED in Claude Desktop until the founder runs packaging/mcpb/README.md section 'Founder verification'."
