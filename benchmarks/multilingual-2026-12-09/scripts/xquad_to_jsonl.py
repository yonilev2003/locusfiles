"""Convert the downloaded XQuAD parquet files to JSONL (id, context, question) for the Locus python."""
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
for d in sorted(src.glob("xquad.*")):
    lang = d.name.split(".", 1)[1]
    t = pq.read_table(next(d.glob("*.parquet"))).to_pylist()
    with open(dst / f"{lang}.jsonl", "w", encoding="utf-8") as f:
        for r in t:
            f.write(json.dumps({"id": r["id"], "context": r["context"], "question": r["question"]}, ensure_ascii=False) + "\n")
    print(lang, len(t), len({r["context"] for r in t}))
