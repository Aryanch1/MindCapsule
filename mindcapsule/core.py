"""MindCapsule core.

Pack a folder of notes into one portable, verifiable capsule file.
A capsule is plain JSON: every entry and every chunk carries a SHA-256
digest, and the capsule root pins the whole set. Search is deterministic
lexical scoring with no model call and no vector database, and every
search can emit a receipt that proves exactly which chunks were used.

Author: Aryanmouli Cherupalli. MIT licensed.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

FORMAT = "mindcapsule/1"
RECEIPT_FORMAT = "mindcapsule-receipt/1"
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".rst", ".json", ".csv"}
_WORD = re.compile(r"[a-z0-9]+")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def tokenize(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def chunk_text(text: str, max_chars: int = 900) -> list[str]:
    """Split text into paragraph sized chunks, hard splitting long ones."""
    chunks: list[str] = []
    current = ""
    for para in re.split(r"\n\s*\n", text.strip()):
        para = para.strip()
        if not para:
            continue
        while len(para) > max_chars:
            cut = para.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars
            head, para = para[:cut].strip(), para[cut:].strip()
            if current:
                chunks.append(current)
                current = ""
            if head:
                chunks.append(head)
        if not current:
            current = para
        elif len(current) + 2 + len(para) <= max_chars:
            current = current + "\n\n" + para
        else:
            chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    return chunks


def _title_for(path: str, text: str) -> str:
    for line in text.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:120]
    return Path(path).stem


def make_entry(path: str, text: str) -> dict:
    chunks = []
    for index, piece in enumerate(chunk_text(text)):
        digest = sha256_text(piece)
        chunk_id = sha256_text(f"{path}\n{index}\n{digest}")[:16]
        chunks.append({"id": chunk_id, "index": index, "text": piece, "sha256": digest})
    return {
        "path": path,
        "title": _title_for(path, text),
        "sha256": sha256_text(text),
        "bytes": len(text.encode("utf-8")),
        "text": text,
        "chunks": chunks,
    }


def capsule_root(entries: list[dict]) -> str:
    lines = [f"{e['path']}:{e['sha256']}" for e in sorted(entries, key=lambda e: e["path"])]
    return sha256_text("\n".join(lines))


def build_capsule(name: str, entries: list[dict]) -> dict:
    entries = sorted(entries, key=lambda e: e["path"])
    paths = [e["path"] for e in entries]
    if len(paths) != len(set(paths)):
        raise ValueError("duplicate entry paths in capsule")
    return {
        "format": FORMAT,
        "name": name,
        "author": "Aryanmouli Cherupalli",
        "entries": entries,
        "root": capsule_root(entries),
    }


def pack_folder(folder: str | Path, name: str | None = None) -> dict:
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"not a folder: {folder}")
    entries = []
    for file in sorted(folder.rglob("*")):
        if file.is_file() and file.suffix.lower() in TEXT_SUFFIXES:
            rel = file.relative_to(folder).as_posix()
            entries.append(make_entry(rel, file.read_text(encoding="utf-8")))
    if not entries:
        raise ValueError(f"no text notes found under {folder}")
    return build_capsule(name or folder.name, entries)


def save_capsule(capsule: dict, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(capsule, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def load_capsule(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"not a {FORMAT} capsule")
    return data


def verify_capsule(capsule: dict) -> list[str]:
    """Return a list of problems. An empty list means the capsule is sound."""
    problems: list[str] = []
    if capsule.get("format") != FORMAT:
        problems.append("unknown capsule format")
    seen_paths = set()
    for entry in capsule.get("entries", []):
        path = entry.get("path", "?")
        if path in seen_paths:
            problems.append(f"duplicate entry: {path}")
        seen_paths.add(path)
        if sha256_text(entry.get("text", "")) != entry.get("sha256"):
            problems.append(f"entry digest mismatch: {path}")
        expected = make_entry(path, entry.get("text", ""))
        if [c["id"] for c in expected["chunks"]] != [c.get("id") for c in entry.get("chunks", [])]:
            problems.append(f"chunk set mismatch: {path}")
        for chunk in entry.get("chunks", []):
            if sha256_text(chunk.get("text", "")) != chunk.get("sha256"):
                problems.append(f"chunk digest mismatch: {path}#{chunk.get('index')}")
    if capsule_root(capsule.get("entries", [])) != capsule.get("root"):
        problems.append("capsule root mismatch")
    return problems


def inspect_capsule(capsule: dict) -> dict:
    entries = capsule.get("entries", [])
    return {
        "name": capsule.get("name"),
        "root": capsule.get("root"),
        "entries": len(entries),
        "chunks": sum(len(e["chunks"]) for e in entries),
        "bytes": sum(e["bytes"] for e in entries),
        "paths": [e["path"] for e in entries],
    }


def search_capsule(capsule: dict, query: str, limit: int = 5) -> list[dict]:
    """Deterministic lexical search. Same capsule and query, same hits, always."""
    terms = tokenize(query)
    if not terms:
        return []
    phrase = query.strip().lower()
    hits = []
    for entry in capsule.get("entries", []):
        title_words = Counter(tokenize(entry["title"]))
        for chunk in entry["chunks"]:
            words = Counter(tokenize(chunk["text"]))
            score = sum(words[t] for t in terms)
            score += 3 * sum(title_words[t] for t in terms)
            if phrase and phrase in chunk["text"].lower():
                score += 5
            if score <= 0:
                continue
            hits.append(
                {
                    "chunk_id": chunk["id"],
                    "path": entry["path"],
                    "title": entry["title"],
                    "index": chunk["index"],
                    "score": score,
                    "snippet": " ".join(chunk["text"].split())[:240],
                }
            )
    hits.sort(key=lambda h: (-h["score"], h["path"], h["index"]))
    return hits[:limit]


def make_receipt(capsule: dict, query: str, hits: list[dict]) -> dict:
    body = {
        "format": RECEIPT_FORMAT,
        "query": query,
        "capsule_name": capsule.get("name"),
        "capsule_root": capsule.get("root"),
        "hits": [
            {"chunk_id": h["chunk_id"], "path": h["path"], "index": h["index"], "score": h["score"]}
            for h in hits
        ],
    }
    body["receipt_id"] = sha256_text(_canonical(body))[:24]
    return body


def verify_receipt(capsule: dict, receipt: dict) -> list[str]:
    problems: list[str] = []
    if receipt.get("format") != RECEIPT_FORMAT:
        problems.append("unknown receipt format")
    if receipt.get("capsule_root") != capsule.get("root"):
        problems.append("receipt was made against a different capsule root")
    known = {c["id"] for e in capsule.get("entries", []) for c in e["chunks"]}
    for hit in receipt.get("hits", []):
        if hit.get("chunk_id") not in known:
            problems.append(f"receipt cites unknown chunk: {hit.get('chunk_id')}")
    body = {k: v for k, v in receipt.items() if k != "receipt_id"}
    if sha256_text(_canonical(body))[:24] != receipt.get("receipt_id"):
        problems.append("receipt id mismatch")
    return problems


def diff_capsules(old: dict, new: dict) -> dict:
    old_map = {e["path"]: e["sha256"] for e in old.get("entries", [])}
    new_map = {e["path"]: e["sha256"] for e in new.get("entries", [])}
    return {
        "added": sorted(set(new_map) - set(old_map)),
        "removed": sorted(set(old_map) - set(new_map)),
        "changed": sorted(p for p in set(old_map) & set(new_map) if old_map[p] != new_map[p]),
        "unchanged": sorted(p for p in set(old_map) & set(new_map) if old_map[p] == new_map[p]),
    }


def merge_capsules(first: dict, second: dict, name: str, prefer: str = "error") -> dict:
    merged: dict[str, dict] = {e["path"]: e for e in first.get("entries", [])}
    conflicts = []
    for entry in second.get("entries", []):
        existing = merged.get(entry["path"])
        if existing is None:
            merged[entry["path"]] = entry
        elif existing["sha256"] != entry["sha256"]:
            conflicts.append(entry["path"])
            if prefer == "second":
                merged[entry["path"]] = entry
    if conflicts and prefer == "error":
        raise ValueError("merge conflicts on: " + ", ".join(sorted(conflicts)))
    return build_capsule(name, list(merged.values()))


def unpack_capsule(capsule: dict, folder: str | Path) -> list[str]:
    folder = Path(folder)
    written = []
    for entry in capsule.get("entries", []):
        target = (folder / entry["path"]).resolve()
        if folder.resolve() not in target.parents and target != folder.resolve():
            raise ValueError(f"unsafe entry path: {entry['path']}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(entry["text"], encoding="utf-8")
        written.append(entry["path"])
    return written
