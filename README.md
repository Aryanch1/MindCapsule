# MindCapsule

Portable verifiable knowledge capsules for AI agents, by Aryanmouli Cherupalli.

One agent packs its notes into a single capsule file. Another agent receives
that file, checks the root pin, and searches it locally with citations. Every
search can leave a receipt that proves exactly which chunks were used. No
model call, no vector database, no server. Plain Python and plain JSON.

## Why This Exists

Knowledge trapped inside one app cannot travel. Knowledge pasted into a
prompt cannot be checked. A capsule fixes both problems at once. The whole
set of notes is pinned by one digest, every entry and chunk carries its own
digest, and retrieval is deterministic, so the same query over the same
capsule returns the same cited chunks on every machine.

## What You Get

* Pack a folder of markdown and text notes into one capsule file
* A root pin that identifies the exact knowledge set
* Verification that rechecks every digest and fails loudly on tampering
* Deterministic local search with file and chunk citations
* Proof receipts that bind a query to the capsule root and the chunks used
* Diff and merge for two capsules, with honest conflict handling
* Unpack back to plain files whenever you want them

## Quick Start

```bash
python3 -m mindcapsule pack examples/notes demo.mindcapsule --name demo
python3 -m mindcapsule inspect demo.mindcapsule
python3 -m mindcapsule verify demo.mindcapsule
python3 -m mindcapsule search demo.mindcapsule "root pin" --receipt receipt.json
python3 -m mindcapsule check-receipt demo.mindcapsule receipt.json
```

## Commands

| Command | Job |
| --- | --- |
| `pack FOLDER OUT` | Build a capsule from a folder of notes |
| `inspect CAPSULE` | Show entries, chunks, bytes and the root pin |
| `verify CAPSULE` | Recheck every digest and the root pin |
| `search CAPSULE QUERY` | Cited local search, optional proof receipt |
| `check-receipt CAPSULE RECEIPT` | Prove a receipt came from this capsule |
| `diff OLD NEW` | Added, removed and changed entries |
| `merge FIRST SECOND OUT` | Combine two capsules into one |
| `unpack CAPSULE FOLDER` | Write entries back out as files |

## How The Pin Works

Each entry is hashed with SHA-256. Each chunk is hashed and given a stable
id from its path, position and digest. The capsule root is the SHA-256 of
the sorted entry pins. Packing the same notes always produces the same
capsule and the same root, so two agents can confirm they hold identical
knowledge by comparing one string.

Verification means integrity, not truth. A matching pin proves the bytes
are the bytes that were packed. Whether the notes are right is still a
human judgement, and MindCapsule keeps that line bright and clear.

## Use It As A Library

```python
from mindcapsule import pack_folder, search_capsule, make_receipt, verify_capsule

capsule = pack_folder("examples/notes", name="demo")
assert verify_capsule(capsule) == []
hits = search_capsule(capsule, "receipts prove")
receipt = make_receipt(capsule, "receipts prove", hits)
print(receipt["receipt_id"], hits[0]["path"], hits[0]["chunk_id"])
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Author

Built and maintained by Aryanmouli Cherupalli.
Portfolio: https://aryanmoulich.vercel.app
GitHub: https://github.com/Aryanch1

## License

MIT. Copyright (c) Aryanmouli Cherupalli.
