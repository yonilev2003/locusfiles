"""The content check (`policy.secret_content`) on every door that returns file text, not only at indexing and in
`locus_read_file`: `locus read`, the local API and the tunnel's `fetch` refuse a file whose text holds a credential, and
every search surface (`locus_search`, `locus query` with and without --json, the API, the tunnel's `search`) lists such
a chunk with its path and chunk index but without its text. The index here is built with the check switched off, the
way an older version built it. Fixtures are assembled from fragments so this file itself holds no credential. Offline,
HashEmbedder."""

from __future__ import annotations

import asyncio
import json
from pathlib import PurePath

import pytest

pytest.importorskip("chromadb")

from locus import cli, restrictions, service  # noqa: E402
from locus import mcp_server as srv  # noqa: E402
from locus import remote_tools as rt  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import indexer  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

from .test_api import _world, call  # noqa: E402
from .test_cli_json import _wire, run  # noqa: E402

_GH = "gh" + "p_" + "Zq7" * 12
_SK = "sk" + "-" + "Rt5w" * 10
_PEM = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END " + "OPENSSH PRIVATE KEY-----"
TOKENS = {"github": _GH, "sk": _SK, "pem": _PEM}
CLEAN = "harmless meeting note about the zebra release plan and its pricing tiers. " * 3


def _marker(token: str) -> str:
    """A part of the credential that must never appear in any answer (the PEM header alone is not secret)."""
    return token.splitlines()[1] if "\n" in token else token[4:24]


@pytest.fixture(params=sorted(TOKENS))
def old_index(request, tmp_path, monkeypatch):
    """A folder with one clean note and one note holding a credential, indexed as a version without the content check
    would have indexed it (the check switched off for the indexer only)."""
    token = TOKENS[request.param]
    settings = Settings(
        data_dir=tmp_path / "data", collection="secrets", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=200, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = (tmp_path / "notes").resolve()
    root.mkdir()
    (root / "clean.md").write_text(CLEAN)
    (root / "keys.md").write_text(f"zebra release plan notes\n{token}\nend of the zebra release notes\n")
    with monkeypatch.context() as off:
        off.setattr(indexer, "secret_content", lambda _text: False)
        indexer.index_folder(root, embedder, store, settings, log=lambda _m: None)
    assert sorted(PurePath(p).name for p in store.list_paths()) == ["clean.md", "keys.md"]  # not "/": Windows uses "\"
    _wire(monkeypatch, embedder, store, settings)
    return {"settings": settings, "embedder": embedder, "store": store, "root": root, "token": token}


def _fetch_and_search(engine: service.Engine):
    """The tunnel's `search` and `fetch` functions, as register_chatgpt_tools hands them to the server."""

    class Server:
        tools: dict = {}

        def add_tool(self, fn, name, **_kw):
            self.tools[name] = fn

    server = Server()
    rt.register_chatgpt_tools(server, engine, notice="NOTICE", annotations={"readOnlyHint": True})
    return server.tools["search"], server.tools["fetch"]


# --- the shared helpers --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(TOKENS))
def test_the_shared_read_check_names_the_rule_never_the_match(name):
    refusal = restrictions.credential_refusal("/n/keys.md", f"text\n{TOKENS[name]}\n")
    assert refusal and "secret-content" in refusal and _marker(TOKENS[name]) not in refusal
    assert restrictions.credential_refusal("/n/clean.md", CLEAN) is None


def test_the_shared_search_check_keeps_path_and_chunk_index_and_drops_only_the_text():
    from locus.ingest.store import Hit

    hits = [Hit("/n/a.md", 3, f"x {_GH} y", 0.9, also_in=(("/n/b.md", 1),)), Hit("/n/c.md", 0, CLEAN, 0.5)]
    out, withheld = restrictions.withhold_credentials(hits)
    assert withheld == 1
    assert (out[0].path, out[0].chunk_index, out[0].also_in) == ("/n/a.md", 3, (("/n/b.md", 1),))
    assert out[0].text == restrictions.WITHHELD_TEXT and out[1] is hits[1]


# --- read: every door refuses --------------------------------------------------------------------------------------


def test_no_read_path_returns_a_file_that_holds_a_credential(old_index, capsys, monkeypatch):
    path = str(old_index["root"] / "keys.md")
    marker = _marker(old_index["token"])

    mcp = asyncio.run(srv.locus_read_file(path=path))
    assert mcp.startswith("Error: ") and "secret-content" in mcp and marker not in mcp

    engine = service.Engine(components=lambda: (old_index["embedder"], old_index["store"], old_index["settings"]))
    with pytest.raises(service.ServiceError) as err:
        engine.read_file(path)
    assert err.value.code == "confinement_refused" and "secret-content" in err.value.message
    assert marker not in err.value.message
    with pytest.raises(service.ServiceError):  # an excerpt that stops before the credential is refused too
        engine.read_file(path, 0, 200)

    code, out, errtext = run(capsys, "read", path, "--json")
    assert code == cli.EXIT_REFUSED == 4 and json.loads(out)["error"]["code"] == "confinement_refused"
    assert marker not in out + errtext and "secret-content" in errtext
    code, out, errtext = run(capsys, "read", path)
    assert code == 4 and out == "" and marker not in errtext

    api = _world(
        old_index["embedder"], old_index["store"], old_index["settings"], old_index["root"].parent / "api", monkeypatch
    )
    got = call(api.app, "GET", "/v1/files/read", query=f"path={path}")
    assert got.status == 403 and got.code == "confinement_refused" and marker not in got.body.decode()

    _, fetch = _fetch_and_search(engine)
    with pytest.raises(Exception) as tool_err:
        asyncio.run(fetch(id=rt.make_id(path, 0)))
    assert "secret-content" in str(tool_err.value) and marker not in str(tool_err.value)


def test_a_clean_file_in_the_same_index_is_still_read_by_every_door(old_index, capsys):
    path = str(old_index["root"] / "clean.md")
    assert "zebra release plan" in asyncio.run(srv.locus_read_file(path=path))
    engine = service.Engine(components=lambda: (old_index["embedder"], old_index["store"], old_index["settings"]))
    assert "zebra release plan" in engine.read_file(path).text
    code, out, _ = run(capsys, "read", path, "--json")
    assert code == 0 and "zebra release plan" in json.loads(out)["text"]
    _, fetch = _fetch_and_search(engine)
    assert "zebra release plan" in asyncio.run(fetch(id=rt.make_id(path, 0))).text


def test_a_file_that_gained_a_credential_after_indexing_is_refused_by_locus_read(tmp_path, monkeypatch, capsys):
    settings = Settings(
        data_dir=tmp_path / "data", collection="later", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = (tmp_path / "notes").resolve()
    root.mkdir()
    (root / "later.md").write_text(CLEAN)
    indexer.index_folder(root, embedder, store, settings, log=lambda _m: None)
    (root / "later.md").write_text(CLEAN + f"\n{_SK}\n")  # changed after indexing, not re-indexed
    _wire(monkeypatch, embedder, store, settings)
    code, out, errtext = run(capsys, "read", str(root / "later.md"), "--json")
    assert code == 4 and json.loads(out)["error"]["code"] == "confinement_refused" and _SK not in out + errtext


# --- search: every door lists the hit without its text ---------------------------------------------------------------


def test_every_search_door_withholds_the_text_and_keeps_path_and_chunk_index(old_index, capsys, monkeypatch):
    keys = str(old_index["root"] / "keys.md")
    clean = str(old_index["root"] / "clean.md")
    marker = _marker(old_index["token"])
    query = "zebra release plan notes"

    mcp = asyncio.run(srv.locus_search(query=query, top_k=6))
    assert marker not in mcp and restrictions.WITHHELD_TEXT in mcp and "secret-content" in mcp
    assert f"{keys}  (chunk 0" in mcp and f"{clean}  (chunk 0" in mcp and "zebra release plan and its" in mcp

    engine = service.Engine(components=lambda: (old_index["embedder"], old_index["store"], old_index["settings"]))
    for cut in (None, 20):  # the check runs on the full chunk text, before a per-hit cut could hide the match
        result = engine.search(query, k=6, max_chars_per_hit=cut)
        by_path = {h.path: h for h in result.results}
        assert by_path[keys].chunk_index == 0 and by_path[keys].text == restrictions.WITHHELD_TEXT
        assert by_path[clean].text != restrictions.WITHHELD_TEXT
        assert "secret-content" in (result.note or "") and marker not in json.dumps(result.to_dict())

    code, out, errtext = run(capsys, "query", query, "-k", "6", "--json")
    rows = {r["path"]: r for r in json.loads(out)["results"]}
    assert code == 0 and rows[keys]["chunk_index"] == 0 and rows[keys]["text"] == restrictions.WITHHELD_TEXT
    assert marker not in out + errtext

    code, out, errtext = run(capsys, "query", query, "-k", "6", "--width", "4000")
    assert code == 0 and f"{keys} #0" in out and marker not in out + errtext and "secret-content" in errtext

    api = _world(
        old_index["embedder"], old_index["store"], old_index["settings"], old_index["root"].parent / "api", monkeypatch
    )
    got = call(api.app, "POST", "/v1/search", json_body={"query": query, "k": 6})
    assert got.status == 200 and marker not in got.body.decode()
    assert {r["path"]: r["chunk_index"] for r in got.json()["results"]}[keys] == 0

    search, _ = _fetch_and_search(engine)
    ids = [item.id for item in asyncio.run(search(query=query)).results]
    assert rt.make_id(keys, 0) in ids
