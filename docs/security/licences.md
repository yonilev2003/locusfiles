# Licence inventory

Produced on 2026-12-02 for the lock `uv.lock` (174 package entries, the engine itself excluded) and for the model
weights the engine downloads or can use. How to regenerate: `README.md`. This is a technical inventory, not legal
advice; "as published" means what the package's own metadata (or, where stated, its licence file) says, which is
not always what a lawyer would conclude.

The engine's own licence is PolyForm Noncommercial 1.0.0 (`pyproject.toml`). The engine ships no third-party
code: every package below is installed by pip or uv from its own upstream release and keeps its own licence and
notices. The engine's shipped list of direct dependencies is `src/locus/THIRD_PARTY_LICENSES.md`; this file
covers the full transitive set and the extras.

## Result in one paragraph

No package in the lock is published under a strong copyleft licence (GPL, AGPL, SSPL, EUPL) or a
non-commercial licence. Four are weak (file-level) copyleft, MPL-2.0: `certifi`, `orjson`, `tqdm` (each with
other licences in an expression) and `pathspec` (dev tools only); the first three are in the default install.
Obligations of MPL-2.0 attach to the MPL-covered files if they are modified or redistributed; Locus modifies
and redistributes none of them. Fifteen NVIDIA CUDA runtime packages (`nvidia-*`, only through the
`local-torch` extra, which pulls PyTorch) are published under NVIDIA's proprietary licence
(`LicenseRef-NVIDIA-Proprietary`, one reads "NVIDIA Proprietary Software"): free to download from PyPI under
NVIDIA's terms, whose text was not read for this inventory. One entry has no licence in its metadata:
`cuda-toolkit` 13.2.2 (a meta-package that only depends on the `nvidia-*` packages above). One more,
`py-rust-stemmers`, declares none in its metadata but its wheel ships an MIT licence file (read directly).

## Model weights

The engine does not ship any model. With `LOCUS_EMBEDDER=local` it downloads weights from huggingface.co on
first use (`src/locus/ingest/embedder.py`, `src/locus/config.py`); nothing is redistributed by Locus, the
download is made by the user's machine straight from Hugging Face. Licence fields below are what the Hub API
returned on 2026-12-02 (`https://huggingface.co/api/models/<id>`, tag `license:` and the card header); sizes are the
Hub's file sizes.

| Model | Role in Locus | Licence on the model card | Source | What is downloaded, and when | Redistributed by Locus |
|---|---|---|---|---|---|
| intfloat/multilingual-e5-small | The default local model (`DEFAULT_LOCAL_MODEL`). | MIT | https://huggingface.co/intfloat/multilingual-e5-small (revision `614241f6` when read) | ONNX route (the `local` extra, fastembed): `onnx/model_qint8_avx512_vnni.onnx` 118,346,824 bytes plus `tokenizer.json` 17,082,730 bytes and three small config files; a cache directory measured on this machine after a real download held 135,430,819 bytes. On first local index or query, then cached (`~/.cache/locus/onnx` or `FASTEMBED_CACHE_PATH`). PyTorch route (`local-torch`, sentence-transformers): the whole repository snapshot as sentence-transformers fetches it (the repository holds 43 files, 2.28 GB in all; `model.safetensors` alone is 470,641,600 bytes). | No |
| intfloat/multilingual-e5-base | Optional, `LOCUS_LOCAL_MODEL`; named in the README as needing the PyTorch route. | MIT | https://huggingface.co/intfloat/multilingual-e5-base | Only if the user sets it. Repository 23 files, 5.32 GB; `model.safetensors` 1.11 GB. | No |
| intfloat/multilingual-e5-large | Optional, `LOCUS_LOCAL_MODEL`; fastembed lists it. | MIT | https://huggingface.co/intfloat/multilingual-e5-large | Only if the user sets it. Repository 44 files, 9.56 GB; the quantised ONNX file is 561,845,741 bytes. | No |
| BAAI/bge-m3 | Optional, `LOCUS_LOCAL_MODEL`; PyTorch route. | MIT | https://huggingface.co/BAAI/bge-m3 | Only if the user sets it. Repository 30 files, 4.59 GB. | No |
| BAAI/bge-small-en-v1.5 | The default before 0.2.0 (still recognised in the code for its English query instruction). | MIT | https://huggingface.co/BAAI/bge-small-en-v1.5 | Only if the user sets it. Repository 14 files, 401 MB. | No |
| voyage-4 (Voyage AI) and text-embedding-3-small (OpenAI) | Hosted embedding APIs (`LOCUS_EMBEDDER=voyage` or `openai`; the managed plan uses voyage-4 through the Locus relay). | Not weights: a hosted service under the provider's terms. | https://www.voyageai.com and https://platform.openai.com | Nothing is downloaded; chunk text is sent to the provider's API. | Not applicable |

Notes and what was not determined:

- A model path given in `LOCUS_LOCAL_MODEL` (a folder or any Hub id) is whatever the user chooses; the engine
  does not check its licence. Any model named there needs its own check.
- No model revision is pinned in `src/` (no `revision=` argument), so the download is the repository's current
  state on the day of the download, not a fixed hash. The e5-small revision read for this file is
  `614241f622f53c4eeff9890bdc4f31cfecc418b3` (last modified on the Hub 2026-04-02). `trust_remote_code` is not
  used anywhere in `src/`.
- The MIT tag is the publisher's licence for the weights. The e5 card lists the training data (filtered mC4,
  CC News, NLLB, Wikipedia, filtered Reddit, S2ORC, Stack Exchange, xP3, MS MARCO, NQ, Trivia QA and others).
  Whether the licences of that data restrict use of the weights was not examined; the model card does not say
  and the MIT tag does not settle it. Anyone relying on the weights commercially should have counsel look at
  this first.
- ChromaDB has a default embedding function of its own (`DefaultEmbeddingFunction`, seen on a collection created in
  the installed environment); it downloads a model only if it is ever invoked. Locus never invokes it: the code
  passes its own vectors to `add` and `query_embeddings` to `query` (`src/locus/ingest/store.py`, lines 455 and
  617 when checked). The download-on-use behaviour of that function was not run here.
- Not checked: how fastembed fetches models other than the default one (the default is read from Hugging Face
  through `huggingface_hub`, which is what the code and the measured cache show); benchmark figures on the model
  cards were not read for this inventory.

## Packages

Columns: "Licence as published" is, in order of preference, the `License-Expression` field, a short `License`
field, or the `License ::` classifiers, read from the package's PyPI metadata for that exact version (and from
the wheel's own METADATA where the PyPI record is empty); "Read from" says which. "Installed with" is
`default` when the package is part of the default install, otherwise the extras that pull it in (computed from
the lock's dependency edges, ignoring environment markers, so it is an upper bound for any one platform). Flag:
`weak copyleft` (MPL, LGPL, EPL), `COPYLEFT` (strong), `NON-COMMERCIAL`, `PROPRIETARY`, `UNKNOWN`; empty means
none of those words appear in the published licence. The flag is a text match on the published licence, not a
legal reading. Some licence strings are as the package wrote them ("Apache 2.0", "MIT license"), not
normalised to SPDX. Cross-check: `pip-licenses` 6.0.0 on the installed `.[dev,local,relay]` environment (111
distributions) reported `UNKNOWN` for one package only (`py_rust_stemmers`, resolved above) and no GPL text.
Raw per-package records: `licences.json`.

<!-- BEGIN PACKAGE TABLE -->
174 lock entries; flags: PROPRIETARY: 15, UNKNOWN: 1, none: 154, weak copyleft: 4

| Package | Version | Licence as published | Read from | Installed with | Flag |
|---|---|---|---|---|---|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | License field | default |  |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | License-Expression | default |  |
| aiohttp-retry | 2.9.1 | MIT | License field | default |  |
| aiolimiter | 1.3.0 | MIT | License-Expression | voyage |  |
| aiosignal | 1.4.0 | Apache 2.0 | License field | default |  |
| annotated-doc | 0.0.6 | MIT | License-Expression | default |  |
| annotated-types | 0.8.0 | MIT | License-Expression | default |  |
| anyio | 4.16.0 | MIT | License-Expression | default |  |
| attrs | 26.1.0 | MIT | License-Expression | default |  |
| bcrypt | 5.0.0 | Apache-2.0 | License field | default |  |
| build | 1.6.1 | MIT | License-Expression | default |  |
| certifi | 2026.10.23 | MPL-2.0 | License field | default | weak copyleft |
| cffi | 2.1.1 | MIT-0 | License-Expression | default |  |
| charset-normalizer | 3.5.2 | MIT | License field | default |  |
| chromadb | 1.5.9 | Apache-2.0 | classifier | default |  |
| click | 8.5.1 | BSD-3-Clause | License-Expression | default |  |
| cloudpickle | 3.1.2 | BSD-3-Clause | License field | local-torch |  |
| colorama | 0.4.6 | BSD (variant not stated) | classifier | default |  |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | License-Expression | default |  |
| cuda-bindings | 13.5.0 | Apache-2.0 | License-Expression | local-torch |  |
| cuda-pathfinder | 1.8.6 | Apache-2.0 | License-Expression | local-torch |  |
| cuda-toolkit | 13.2.2 | not declared in PyPI metadata | - | local-torch | UNKNOWN |
| deprecation | 2.1.0 | Apache 2 | License field | lancedb |  |
| distro | 1.9.0 | Apache License, Version 2.0 | License field | voyage |  |
| durationpy | 0.11 | MIT | License field | default |  |
| fastembed | 0.9.1 | Apache-2.0 | License-Expression | local |  |
| filelock | 4.2.10 | MIT | License-Expression | default |  |
| flatbuffers | 25.12.19 | Apache 2.0 | License field | default |  |
| frozenlist | 1.8.0 | Apache-2.0 | License field | default |  |
| fsspec | 2026.9.0 | BSD-3-Clause | License-Expression | default |  |
| googleapis-common-protos | 1.76.0 | Apache-2.0 | License-Expression | default |  |
| grpcio | 1.85.1 | Apache-2.0 | License-Expression | default |  |
| h11 | 0.16.0 | MIT | License field | default |  |
| hatchling | 1.33.0 | MIT | License-Expression | dev |  |
| hf-xet | 1.8.0 | Apache-2.0 | License-Expression | default |  |
| httpcore | 1.0.9 | BSD-3-Clause | License-Expression | default |  |
| httpcore2 | 2.16.0 | BSD-3-Clause | License-Expression | default |  |
| httptools | 0.9.0 | MIT | License-Expression | default |  |
| httpx | 0.28.1 | BSD-3-Clause | License field | default |  |
| httpx2 | 2.16.0 | BSD-3-Clause | License-Expression | default |  |
| httpx2-jsfetch | 1.0 | BSD-3-Clause | License-Expression | default |  |
| huggingface-hub | 1.33.0 | Apache-2.0 | License field | default |  |
| idna | 3.20 | BSD-3-Clause | License-Expression | default |  |
| importlib-resources | 7.1.0 | Apache-2.0 | License-Expression | default |  |
| iniconfig | 2.3.1 | MIT | License-Expression | dev |  |
| jinja2 | 3.1.6 | BSD (variant not stated) | classifier | local-torch |  |
| jiter | 0.19.0 | MIT | License-Expression | openai |  |
| joblib | 1.6.0 | BSD-3-Clause | License-Expression | local-torch |  |
| jsonpatch | 1.47 | BSD-3-Clause | License-Expression | voyage |  |
| jsonpointer | 3.12 | BSD-3-Clause | License-Expression | voyage |  |
| jsonschema | 4.26.0 | MIT | License-Expression | default |  |
| jsonschema-specifications | 2025.9.1 | MIT | License-Expression | default |  |
| kubernetes | 37.0.2 | Apache-2.0 | License-Expression | default |  |
| lance-namespace | 0.13.0 | Apache-2.0 | License field | lancedb |  |
| lance-namespace-urllib3-client | 0.13.0 | Apache-2.0 | License field | lancedb |  |
| lancedb | 0.41.0 | Apache-2.0 | classifier | lancedb |  |
| langchain-core | 1.8.0 | MIT | License field | voyage |  |
| langchain-protocol | 0.0.21 | MIT | License field | voyage |  |
| langchain-text-splitters | 1.1.3 | MIT | License field | voyage |  |
| langsmith | 0.14.17 | MIT | License field | voyage |  |
| loguru | 0.7.3 | MIT | classifier | local |  |
| lxml | 6.1.3 | BSD-3-Clause | License field | default |  |
| markdown-it-py | 4.3.0 | MIT | classifier | default |  |
| markupsafe | 3.0.4 | BSD-3-Clause | License-Expression | local-torch |  |
| mcp | 2.2.0 | MIT | License field | default |  |
| mcp-types | 2.2.0 | MIT | License field | default |  |
| mdurl | 0.1.2 | MIT | classifier | default |  |
| mmh3 | 5.3.1 | MIT | classifier | default |  |
| mpmath | 1.3.0 | BSD | License field | local-torch |  |
| multidict | 7.2.1 | Apache-2.0 | License-Expression | default |  |
| narwhals | 2.28.0 | MIT | License-Expression | local-torch |  |
| networkx | 3.6.1 | BSD-3-Clause | License-Expression | local-torch |  |
| networkx | 3.7 | BSD-3-Clause | License-Expression | local-torch |  |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | License-Expression | default |  |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | License-Expression | default |  |
| nvidia-cublas | 13.4.1.3 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cuda-cccl | 13.3.5.0.6 | LicenseRef-NVIDIA-Proprietary | License-Expression | local-torch | PROPRIETARY |
| nvidia-cuda-cupti | 13.2.86 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cuda-nvrtc | 13.2.86 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cuda-runtime | 13.2.86 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cudnn-cu13 | 9.26.0.51 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cufft | 12.2.0.57 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cufile | 1.17.1.22 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cusolver | 12.2.0.11 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cusparse | 12.7.10.12 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-cusparselt-cu13 | 0.8.1 | NVIDIA Proprietary Software | License field | local-torch | PROPRIETARY |
| nvidia-nccl-cu13 | 2.30.7 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-nvjitlink | 13.5.37 | LicenseRef-NVIDIA-Proprietary | License-Expression | local-torch | PROPRIETARY |
| nvidia-nvshmem-cu13 | 3.7.2 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| nvidia-nvtx | 13.2.86 | LicenseRef-NVIDIA-Proprietary | License-Expression (wheel METADATA) | local-torch | PROPRIETARY |
| oauthlib | 4.0.1 | BSD-3-Clause | License field | default |  |
| onnxruntime | 1.31.1 | MIT License | License field | default |  |
| openai | 3.49.0 | Apache-2.0 | License-Expression | openai |  |
| opentelemetry-api | 1.45.2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-exporter-otlp-common | 0.66b2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-exporter-otlp-proto-common | 1.45.2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-exporter-otlp-proto-grpc | 1.45.2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-proto | 1.45.2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-sdk | 1.45.2 | Apache-2.0 | License-Expression | default |  |
| opentelemetry-semantic-conventions | 0.66b2 | Apache-2.0 | License-Expression | default |  |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) | License-Expression | default | weak copyleft |
| overrides | 7.7.0 | Apache License, Version 2.0 | License field | default |  |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | License-Expression | default |  |
| pathspec | 1.1.1 | MPL-2.0 | classifier | dev | weak copyleft |
| pillow | 13.0.0 | MIT-CMU | License-Expression | voyage, local |  |
| pluggy | 1.7.0 | MIT | License field | dev |  |
| propcache | 0.5.4 | Apache-2.0 | License field | default |  |
| protobuf | 7.36.2 | 3-Clause BSD License | License field | default |  |
| py-rust-stemmers | 0.1.8 | MIT | licence file in the wheel (metadata declares none) | local |  |
| pyarrow | 26.0.1 | Apache-2.0 | License-Expression | lancedb |  |
| pybase64 | 1.5.2 | BSD-2-Clause | License-Expression | default |  |
| pycparser | 3.12 | BSD-3-Clause | License-Expression | default |  |
| pydantic | 2.14.3 | MIT | License-Expression | default |  |
| pydantic-core | 2.50.4 | MIT | License-Expression | default |  |
| pydantic-settings | 2.16.2 | MIT | License-Expression | default |  |
| pygments | 2.21.0 | BSD-2-Clause | License-Expression | default |  |
| pyjwt | 2.15.1 | MIT | License-Expression | default |  |
| pypdfium2 | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses | License field | default |  |
| pypika | 0.51.1 | Apache License Version 2.0 | License field | default |  |
| pyproject-hooks | 1.3.3 | MIT | License-Expression | default |  |
| pytest | 9.2.0 | MIT | License-Expression | dev |  |
| python-dateutil | 4.0.0 | BSD-3-Clause | License-Expression | default |  |
| python-docx | 1.2.0 | MIT | License field | default |  |
| python-dotenv | 1.2.4 | BSD-3-Clause | License field | default |  |
| python-multipart | 0.0.33 | Apache-2.0 | License-Expression | default |  |
| pywin32 | 312 | PSF | License field | default |  |
| pyyaml | 6.0.3 | MIT | License field | default |  |
| realtime | 2.31.0 | MIT | License-Expression | relay |  |
| referencing | 0.37.0 | MIT | License-Expression | default |  |
| regex | 2026.11.9 | Apache-2.0 AND CNRI-Python | License-Expression | local-torch |  |
| requests | 2.34.2 | Apache-2.0 | License field | default |  |
| requests-oauthlib | 2.0.0 | ISC | License field | default |  |
| requests-toolbelt | 1.0.0 | Apache 2.0 | License field | voyage |  |
| rich | 15.0.0 | MIT | License field | default |  |
| rpds-py | 2026.9.1 | MIT | License-Expression | default |  |
| ruff | 0.17.4 | MIT | License-Expression | dev |  |
| safetensors | 0.8.0 | Apache-2.0 | classifier | local-torch |  |
| scikit-learn | 1.9.1 | BSD-3-Clause | License-Expression | local-torch |  |
| scipy | 1.17.1 | BSD (variant not stated) | classifier | local-torch |  |
| scipy | 1.18.1 | BSD (variant not stated) | classifier | local-torch |  |
| sentence-transformers | 6.3.0 | Apache-2.0 | License-Expression | local-torch |  |
| setuptools | 84.2.1 | MIT | License-Expression | local-torch |  |
| shellingham | 1.5.4 | ISC License | License field | default |  |
| sniffio | 1.3.1 | MIT OR Apache-2.0 | License field | voyage, openai |  |
| sse-starlette | 3.7.0 | BSD-3-Clause | License-Expression | default |  |
| starlette | 1.10.0 | BSD-3-Clause | License-Expression | default |  |
| sympy | 1.14.0 | BSD | License field | local-torch |  |
| tenacity | 9.2.1 | Apache-2.0 | License-Expression | default |  |
| threadpoolctl | 3.8.0 | BSD-3-Clause | License-Expression | local-torch |  |
| tokenizers | 0.23.3 | Apache-2.0 | classifier | default |  |
| tomlkit | 0.15.2 | MIT | License-Expression | dev |  |
| torch | 2.15.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | License-Expression | local-torch |  |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | License field | default | weak copyleft |
| transformers | 5.22.2 | Apache 2.0 License | License field | local-torch |  |
| triton | 3.9.0 | MIT | License field | local-torch |  |
| trove-classifiers | 2026.9.21.13 | Apache-2.0 | classifier | dev |  |
| truststore | 0.10.5 | MIT | License-Expression | default |  |
| typer | 0.29.1 | MIT | License-Expression | default |  |
| typing-extensions | 4.16.0 | PSF-2.0 | License-Expression | default |  |
| typing-inspection | 0.4.5 | MIT | License-Expression | default |  |
| tzdata | 2026.6 | Apache-2.0 | License field | default |  |
| urllib3 | 2.8.0 | MIT | License-Expression | default |  |
| uuid-utils | 0.19.0 | BSD-3-Clause | License-Expression | voyage |  |
| uvicorn | 0.54.0 | BSD-3-Clause | License-Expression | default |  |
| uvloop | 0.23.0 | MIT License | License field | default |  |
| voyageai | 0.6.0 | MIT | License field | voyage |  |
| watchdog | 7.1.0 | Apache-2.0 | License field | default |  |
| watchfiles | 1.3.0 | MIT | License field | default |  |
| websocket-client | 1.9.2 | Apache-2.0 | License field | default |  |
| websockets | 15.0.1 | BSD-3-Clause | License field | default |  |
| win32-setctime | 1.2.1 | MIT license | License field | local |  |
| xxhash | 4.1.0 | BSD-2-Clause | License field | voyage |  |
| yarl | 1.25.1 | Apache-2.0 | License field | default |  |
| zstandard | 0.25.0 | BSD-3-Clause | License-Expression | voyage |  |
<!-- END PACKAGE TABLE -->
