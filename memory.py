import argparse
from itertools import zip_longest
from collections import OrderedDict
from threading import Lock
import json
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import numpy as np

from live import LiveError

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
ROOT = Path(__file__).parent / ".memory"


@lru_cache(maxsize=1)
def encoder():
    from fastembed import TextEmbedding

    return TextEmbedding(EMBED_MODEL, threads=2)


def embed(texts):
    return np.asarray(list(encoder().embed(texts)), dtype=np.float32)


def database(project):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", project):
        raise LiveError(
            "Use a project ID with letters, digits, underscores or hyphens.", 400
        )
    ROOT.mkdir(exist_ok=True)
    db = sqlite3.connect(ROOT / ("project-" + project + ".db"), timeout=15)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='session_history'"
    ).fetchone():
        return db
    db.executescript("""
        CREATE TABLE IF NOT EXISTS chunks(
            id INTEGER PRIMARY KEY, source TEXT, part INTEGER, body TEXT, vector BLOB,
            UNIQUE(source, part)
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS keywords USING fts5(body);
        CREATE TABLE IF NOT EXISTS records(
            source TEXT,part INTEGER,ordinal INTEGER,code TEXT COLLATE NOCASE,fields TEXT,
            PRIMARY KEY(source,part)
        );
        CREATE INDEX IF NOT EXISTS record_lookup ON records(code);

        CREATE TABLE IF NOT EXISTS index_state(revision TEXT);
        INSERT INTO index_state SELECT hex(randomblob(16)) WHERE NOT EXISTS (SELECT 1 FROM index_state);
        CREATE TRIGGER IF NOT EXISTS invalidate_insert AFTER INSERT ON chunks
        WHEN NEW.source NOT GLOB 'session:*' BEGIN
            UPDATE index_state SET revision=hex(randomblob(16));
        END;
        CREATE TRIGGER IF NOT EXISTS invalidate_delete AFTER DELETE ON chunks
        WHEN OLD.source NOT GLOB 'session:*' BEGIN
            UPDATE index_state SET revision=hex(randomblob(16));
        END;
        CREATE TABLE IF NOT EXISTS turns(
            id INTEGER PRIMARY KEY, session TEXT, question TEXT, answer TEXT
        );
    """)
    db.execute("CREATE INDEX IF NOT EXISTS session_history ON turns(session,id)")
    return db


def chunks(body):
    start = 0
    while start < len(body):
        end = start + 1100
        if end < len(body):
            split = body.rfind("\n", start + 600, end)
            if split > 0:
                end = split + 1
        yield body[start:end]
        if end >= len(body):
            break
        start = end - 120


def replace(db, source, body):
    pieces = list(chunks(body))
    vectors = embed(pieces) if pieces else []
    with db:
        remove(db, source)
        insert(db, source, pieces, vectors)


def remove(db, source):
    db.execute(
        "DELETE FROM keywords WHERE rowid IN (SELECT id FROM chunks WHERE source=?)",
        (source,),
    )
    db.execute("DELETE FROM records WHERE source=?", (source,))
    db.execute("DELETE FROM chunks WHERE source=?", (source,))


def insert(db, source, pieces, vectors):
    for number, (piece, vector) in enumerate(zip(pieces, vectors, strict=True)):
        row = db.execute(
            "INSERT INTO chunks(source,part,body,vector) VALUES(?,?,?,?)",
            (source, number, piece, vector.tobytes()),
        )
        db.execute(
            "INSERT INTO keywords(rowid,body) VALUES (?,?)", (row.lastrowid, piece)
        )


def remember(db, session, question, answer):
    pieces = list(chunks("User: " + question + "\nAssistant: " + answer))
    vectors = embed(pieces)
    with db:
        row = db.execute(
            "INSERT INTO turns(session,question,answer) VALUES(?,?,?)",
            (session, question, answer),
        )
        insert(db, f"session:{session}:{row.lastrowid}", pieces, vectors)


def history(db, session, limit=32):
    turns = []
    for question, answer in db.execute(
        "SELECT question,answer FROM (SELECT id,question,answer FROM turns WHERE session=? ORDER BY id DESC LIMIT ?) ORDER BY id",
        (session, limit),
    ):
        turns.extend(
            [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer},
            ]
        )
    return turns


_matrices = OrderedDict()
_matrix_lock = Lock()


def vector_index(db):
    path = db.execute("PRAGMA database_list").fetchone()[2]
    revision = db.execute("SELECT revision FROM index_state").fetchone()[0]
    with _matrix_lock:
        if (
            path
            and not db.in_transaction
            and path in _matrices
            and _matrices[path][0] == revision
        ):
            _matrices.move_to_end(path)
            return _matrices[path][1]
        rows = db.execute(
            "SELECT id,vector FROM chunks WHERE source NOT GLOB 'session:*'"
        ).fetchall()
        ids = np.fromiter((r[0] for r in rows), dtype=np.int64)
        matrix = (
            np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(
                len(ids), -1
            )
            if rows
            else None
        )
        if path and not db.in_transaction:
            _matrices[path] = (revision, (ids, matrix))
            if len(_matrices) > 2:
                _matrices.popitem(last=False)
        return ids, matrix


def direct(db, query, limit):
    """Match whole keys or keys inside questions, preserving request order."""
    tokens = re.findall(r"\b[\w]+(?:[-./][\w]+)+\b|\b\w*\d\w*\b", query)[:16]
    candidates = list(dict.fromkeys([query.strip(), *tokens]))
    matches = []
    requested_key = False
    for value in candidates:
        rows = db.execute(
            """
            SELECT r.source,r.part,c.body,r.ordinal,r.code
            FROM records r JOIN chunks c USING(source,part)
            WHERE r.code=? COLLATE NOCASE AND r.code!='' ORDER BY r.source,r.part LIMIT ?
        """,
            (value, limit),
        ).fetchall()
        if rows:
            matches.append(
                [dict(zip(("source", "part", "text", "row", "id"), r)) for r in rows]
            )
        # Never substitute a similar ticket when the requested identifier is missing.
        key = re.fullmatch(r"([a-zA-Z]+[-_])\d+", value)
        if (
            key
            and db.execute(
                "SELECT 1 FROM records WHERE code LIKE ? LIMIT 1", (key[1] + "%",)
            ).fetchone()
        ):
            requested_key = True
    if matches:
        # Round-robin includes the first chunk for each requested identifier.
        return [
            fragment
            for group in zip_longest(*matches)
            for fragment in group
            if fragment
        ][:limit]
    return [] if requested_key else None


def search(db, query, limit=6, session=None):
    if session and not re.fullmatch(r"[\w-]{1,64}", session):
        raise LiveError("Invalid session ID.", 400)
    hits = direct(db, query, limit)
    if hits is not None:
        return hits
    ids, matrix = vector_index(db)
    pattern = f"session:{session}:*" if session else ""
    private_rows = (
        db.execute(
            "SELECT id,vector FROM chunks WHERE source GLOB ?", (pattern,)
        ).fetchall()
        if session
        else []
    )
    if matrix is None and not private_rows:
        return []
    q = next(encoder().query_embed(query[:1600]))
    size = max(limit * 4, 24)
    vectors = []

    def nearest(idx, values):
        sim = np.einsum("ij,j->i", values, q)
        count = min(len(idx), size)
        for i in np.argpartition(-sim, count - 1)[:count]:
            vectors.append((float(sim[i]), int(idx[i])))

    if matrix is not None:
        nearest(ids, matrix)
    if private_rows:
        nearest(
            [r[0] for r in private_rows],
            np.stack([np.frombuffer(v, dtype=np.float32) for _, v in private_rows]),
        )
    semantic = [i for _, i in sorted(vectors, reverse=True)[:size]]
    terms = list(dict.fromkeys(re.findall(r"\w+", query)))[:48]
    expression = " OR ".join(f'"{term}"' for term in terms)
    lexical = (
        [
            r[0]
            for r in db.execute(
                "SELECT k.rowid FROM keywords k JOIN chunks c ON c.id=k.rowid "
                "WHERE keywords MATCH ? AND (c.source NOT GLOB 'session:*' OR c.source GLOB ?) "
                "ORDER BY rank LIMIT ?",
                (expression, pattern, size),
            )
        ]
        if terms
        else []
    )
    scores = {}
    for ranking in (semantic, lexical):
        for rank, index in enumerate(ranking):
            scores[index] = scores.get(index, 0) + 1 / (60 + rank)
    rows = db.execute(
        """
        SELECT c.id,c.source,c.part,c.body,r.ordinal,r.code
        FROM chunks c LEFT JOIN records r USING(source,part)
        WHERE c.id IN (SELECT value FROM json_each(?))
    """,
        (json.dumps(sorted(scores, key=scores.get, reverse=True)[:size]),),
    )
    hits = []
    for index, source, part, body, ordinal, code in sorted(
        rows, key=lambda row: -scores[row[0]]
    ):
        hit = {"source": source, "part": part, "text": body}
        if ordinal is not None:
            hit.update(row=ordinal, id=code)
        hits.append(hit)
    return hits[:limit]


def encode(packet):
    return json.dumps(packet, ensure_ascii=False, separators=(",", ":"))


def keywords(text):
    return set(re.findall(r"[\w-]+", text.casefold())) - set(
        "a an and or i that what the this in it was are for when is to of my please how".split()
    )


def context(messages, project=None, pins="", budget=24000, session=None, details=None):
    latest = messages[-1]["content"]
    packet = {"older_excerpts": [], "references": [], "recent": [], "request": latest}
    remaining = budget - len(pins) - len(encode(packet))
    if remaining < 0:
        raise LiveError(
            "Latest request and pins exceed the context budget including JSON. Increase it or shorten the message.",
            413,
        )
    # Preserve each exchange as a unit. Skip an oversized exchange rather than
    # allowing it to hide every earlier turn.
    groups = []
    for turn in messages[:-1]:
        if turn["role"] == "user" or not groups:
            groups.append([])
        groups[-1].append(turn)
    question_terms = keywords(latest)
    candidates = []
    if project:
        with closing(database(project)) as db:
            query = latest
            if (
                len(question_terms) <= 4
                and len(groups)
                and not re.search(r"\d", latest)
            ):
                query += " " + groups[-1][0]["content"][:320]
            candidates = search(db, query, 12, session)
    quota = int(remaining * (0.55 if candidates else 0.95))
    omitted = []
    for group in reversed(groups):
        cost = sum(len(encode(m)) + 1 for m in group)
        if cost <= quota and len(packet["recent"]) + len(group) <= 64:
            packet["recent"][:0] = group
            quota -= cost
            remaining -= cost
        else:
            omitted.append(group)
    seen = {m["content"] for m in packet["recent"]}
    # Reserve space for older decisions even with a large document collection.
    excerpt_space = min(remaining // 3, 1400) if omitted else 0
    selected = set()
    for hit in candidates:
        if len(packet["references"]) >= 6:
            break
        if hit["text"] in seen:
            continue
        if hit["source"].startswith("session:") and any(
            len(s) > 30 and s in hit["text"] for s in seen
        ):
            continue
        # Keep one fragment per record before spending space on continuations.
        record = (hit["source"], hit.get("row"))
        if hit.get("row") and record in selected and len(candidates) > 6:
            continue
        cost = len(encode(hit)) + 1
        if cost <= remaining - excerpt_space:
            packet["references"].append(hit)
            selected.add(record)
            remaining -= cost
            seen.add(hit["text"])
    # Extract the most relevant passage from older messages, including their
    # middle and end. Prefer user decisions over equally relevant model prose.
    excerpts = []
    for position, group in enumerate(omitted):
        for turn in group:
            body = turn["content"]
            if body in seen or not body.strip():
                continue

            def relevance(piece):
                shared = keywords(piece) & question_terms
                return sum(
                    3 if any(ch.isdigit() for ch in tok) else 1 for tok in shared
                )

            text = max(chunks(body), key=relevance)
            score = relevance(text)
            match = next(
                (
                    m
                    for m in re.finditer(r"[\w-]+", text)
                    if m[0].casefold() in question_terms
                ),
                None,
            )
            start = max(0, match.start() - 80) if match else 0
            excerpts.append(
                (
                    score,
                    turn["role"] == "user",
                    -position,
                    turn["role"],
                    text[start : start + 340],
                )
            )
    chosen = []
    for _, _, pos, role, text in sorted(excerpts, reverse=True):
        if len(chosen) >= 8 or remaining < 50:
            break
        if text in seen:
            continue
        snippet = {"role": role, "excerpt": text}
        if len(encode(snippet)) + 1 > remaining:
            snippet["excerpt"] = text[: max(0, remaining - 42)]
        cost = len(encode(snippet)) + 1
        if snippet["excerpt"] and cost <= remaining:
            chosen.append((pos, snippet))
            remaining -= cost
            seen.add(text)
    packet["older_excerpts"] = [s for _, s in sorted(chosen, key=lambda pair: pair[0])]
    packed = encode(packet)
    if details is not None:
        details.update(
            budget=budget,
            characters=len(packed) + len(pins),
            recent_messages=len(packet["recent"]),
            excerpts=len(chosen),
            references=len(packet["references"]),
            omitted_exchanges=len(omitted),
        )
    return packed, [
        {k: v for k, v in h.items() if k != "text"} for h in packet["references"]
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Index selected UTF-8 files locally.")
    parser.add_argument("project")
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    with closing(database(args.project)) as db:
        for file in args.files:
            source = Path(os.path.relpath(file)).as_posix()
            if args.remove:
                with db:
                    remove(db, source)
                continue
            if not file.is_file() or file.name.startswith(".env") or file.is_symlink():
                parser.error(f"Expected a regular project file: {file}")
            replace(db, source, file.read_text(encoding="utf-8"))
            print(source)
