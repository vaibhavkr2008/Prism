"""Row-preserving CSV and JSON Lines imports. The uploaded data stays local until chat."""

import csv
import json
from pathlib import Path
from contextlib import closing

import memory
from live import LiveError


def read(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        if path.suffix.lower() == ".csv":
            reader = csv.DictReader(f)
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(
                reader.fieldnames
            ):
                raise ValueError("Provide a CSV with unique column names.")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError(f"Wrong column count at line {reader.line_num}.")
                yield row
        elif path.suffix.lower() in {".jsonl", ".ndjson"}:
            for line in f:
                if line.strip():
                    yield json.loads(line)
        else:
            raise ValueError("Choose a CSV or JSONL file.")


def import_rows(db, source, rows, key="id"):
    if source.startswith("session:"):
        raise ValueError("Reserved source prefix.")
    # Stage outside the main index. A malformed row cannot replace a good index.
    db.execute("DROP TABLE IF EXISTS temp.incoming")
    db.execute(
        "CREATE TEMP TABLE incoming(part INTEGER PRIMARY KEY, body TEXT, vector BLOB, ordinal INTEGER, code TEXT, fields TEXT)"
    )
    batch = []
    count = 0

    def flush():
        vectors = memory.embed([piece[0] for piece in batch])
        db.executemany(
            "INSERT INTO incoming(body,vector,ordinal,code,fields) VALUES(?,?,?,?,?)",
            (
                (text, vec.tobytes(), row, code, fields)
                for (text, row, code, fields), vec in zip(batch, vectors, strict=True)
            ),
        )
        batch.clear()

    try:
        for count, row in enumerate(rows, 1):
            if not isinstance(row, dict) or not row:
                raise ValueError(f"Row {count} must be a JSON object.")
            values = {
                k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
                for k, v in row.items()
            }
            code = values.get(key, "").strip()
            fields = json.dumps(row, ensure_ascii=False)
            text = " | ".join(f"{k}: {v}" for k, v in values.items())
            for piece in memory.chunks(text):
                batch.append((piece, count, code, fields))
                if len(batch) == 256:
                    flush()
        if not count:
            raise ValueError("The dataset contains no records.")
        if batch:
            flush()
        with db:
            memory.remove(db, source)
            db.execute(
                "INSERT INTO chunks(source,part,body,vector) SELECT ?,part-1,body,vector FROM incoming",
                (source,),
            )
            db.execute(
                "INSERT INTO keywords(rowid,body) SELECT id,body FROM chunks WHERE source=?",
                (source,),
            )
            db.execute(
                "INSERT INTO records(source,part,ordinal,code,fields) SELECT ?,part-1,ordinal,code,fields FROM incoming",
                (source,),
            )
        return count
    finally:
        db.execute("DROP TABLE IF EXISTS temp.incoming")
        db.commit()


def counts(db, field=None, source=None):
    # Each record can span multiple fragments. Count it only once.
    where = " WHERE source=?" if source else ""
    params = (source,) if source else ()
    base = (
        "WITH items AS (SELECT source,ordinal,min(fields) AS fields FROM records"
        + where
        + " GROUP BY source,ordinal) "
    )
    total = db.execute(base + "SELECT count(*) FROM items", params).fetchone()[0]
    result = {"total": total}
    if field:
        groups = db.execute(
            base
            + "SELECT j.value,count(*) FROM items,json_each(items.fields) AS j WHERE j.key=? GROUP BY j.value ORDER BY 2 DESC,1 LIMIT 101",
            params + (field,),
        ).fetchall()
        if total and not groups:
            raise LiveError("No matching column in the selected records.", 400)
        result["groups"] = [{"value": k, "count": v} for k, v in groups]
        result["truncated"] = len(groups) > 100
        result["groups"] = result["groups"][:100]
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Index CSV or JSONL with local embeddings."
    )
    parser.add_argument("project")
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--key", default="id", help="Identifier column for direct lookup"
    )
    parser.add_argument("--source", help="Stable source name; defaults to the filename")
    args = parser.parse_args()
    if (
        not args.path.is_file()
        or args.path.is_symlink()
        or args.path.name.startswith(".env")
    ):
        parser.error("Choose a regular CSV or JSONL file.")
    with closing(memory.database(args.project)) as db:
        print(
            "Indexed",
            import_rows(db, args.source or args.path.name, read(args.path), args.key),
            "records.",
        )
