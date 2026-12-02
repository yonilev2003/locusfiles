"""Evidence script for docs/security/pip-audit.md: the embedded Chroma client opens no network endpoint.

Run it with the Python of the environment that has chromadb installed (Linux only: it reads /proc):

    python docs/security/check_chroma_embedded.py

It checks, and prints one line for each:

1. the string ``trust_remote_code`` does not occur in the installed ``chromadb`` package files;
2. ``src/`` of this repository has no Chroma HTTP or cloud client, server import or ``trust_remote_code``;
3. a ``PersistentClient`` is opened in a throwaway directory, a collection is created and one vector is added;
   the socket descriptors this process then holds are matched against /proc/net/{tcp,tcp6,udp,udp6}. A socket
   that appears there is a TCP or UDP endpoint (listening or connected); a descriptor that does not is a local
   socket (for example an inter-process pair) with no network address.

Exit code 0 when all three checks pass, 1 otherwise. It uses only the standard library and chromadb, makes no
network call and never writes outside the temporary directory.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_IN_SRC = re.compile(
    r"HttpClient|AsyncHttpClient|CloudClient|chromadb\.server|chromadb\.app|trust_remote_code"
)


def check_package_text() -> bool:
    spec = importlib.util.find_spec("chromadb")
    if spec is None or not spec.submodule_search_locations:
        print("FAIL chromadb is not installed in this environment")
        return False
    package_dir = Path(next(iter(spec.submodule_search_locations)))
    hits = []
    for path in package_dir.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".json", ".yaml", ".yml", ".toml", ".txt"}:
            if "trust_remote_code" in path.read_text(encoding="utf-8", errors="ignore"):
                hits.append(path)
    print(
        f"{'ok  ' if not hits else 'FAIL'} trust_remote_code occurs in {len(hits)} text file(s) "
        "of the installed chromadb package"
    )
    return not hits


def check_src() -> bool:
    hits = []
    for path in (ROOT / "src").rglob("*.py"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN_IN_SRC.search(line):
                hits.append(f"{path.relative_to(ROOT)}:{number}")
    print(
        f"{'ok  ' if not hits else 'FAIL'} src/ has {len(hits)} use(s) of a Chroma HTTP/cloud client, "
        "server import or trust_remote_code"
    )
    return not hits


def _net_inodes() -> set[str]:
    inodes: set[str] = set()
    for name in ("tcp", "tcp6", "udp", "udp6"):
        table = Path("/proc/net") / name
        if not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) > 9:
                inodes.add(fields[9])
    return inodes


def check_no_network_socket() -> bool:
    if not sys.platform.startswith("linux"):
        print("skip no-listening-socket check: needs /proc (Linux)")
        return True
    import chromadb
    from chromadb.config import Settings

    os.environ["ANONYMIZED_TELEMETRY"] = "False"
    with tempfile.TemporaryDirectory() as tmp:
        client = chromadb.PersistentClient(path=tmp, settings=Settings(anonymized_telemetry=False))
        collection = client.create_collection("probe")
        collection.add(ids=["a"], embeddings=[[0.1, 0.2, 0.3]], documents=["probe"])
        sockets = []
        for fd in Path("/proc/self/fd").iterdir():
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            match = re.fullmatch(r"socket:\[(\d+)\]", target)
            if match:
                sockets.append(match.group(1))
        network = [inode for inode in sockets if inode in _net_inodes()]
        close = getattr(client, "close", None)
        if callable(close):
            close()
    print(
        f"{'ok  ' if not network else 'FAIL'} after open + create_collection + add: "
        f"{len(sockets)} socket descriptor(s) held, {len(network)} of them TCP/UDP "
        f"({'none' if not network else ', '.join(network)})"
    )
    return not network


def main() -> int:
    results = [check_package_text(), check_src(), check_no_network_socket()]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
