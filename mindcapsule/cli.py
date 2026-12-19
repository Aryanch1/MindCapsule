"""MindCapsule command line. Author: Aryanmouli Cherupalli."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import (
    diff_capsules,
    inspect_capsule,
    load_capsule,
    make_receipt,
    merge_capsules,
    pack_folder,
    save_capsule,
    search_capsule,
    unpack_capsule,
    verify_capsule,
    verify_receipt,
)


def _print(obj, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False))
    elif isinstance(obj, dict):
        for key, value in obj.items():
            print(f"{key}: {value}")
    else:
        print(obj)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mindcapsule", description="Portable verifiable knowledge capsules for AI agents.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("pack", help="pack a folder of notes into one capsule file")
    p.add_argument("folder")
    p.add_argument("out")
    p.add_argument("--name")

    p = sub.add_parser("inspect", help="show capsule summary and root pin")
    p.add_argument("capsule")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("verify", help="recheck every digest and the root pin")
    p.add_argument("capsule")

    p = sub.add_parser("search", help="deterministic local search with citations")
    p.add_argument("capsule")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--receipt", help="write a proof receipt to this path")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("check-receipt", help="prove a receipt matches this capsule")
    p.add_argument("capsule")
    p.add_argument("receipt")

    p = sub.add_parser("diff", help="compare two capsules entry by entry")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("merge", help="merge two capsules into one")
    p.add_argument("first")
    p.add_argument("second")
    p.add_argument("out")
    p.add_argument("--name", required=True)
    p.add_argument("--prefer", choices=["error", "first", "second"], default="error")

    p = sub.add_parser("unpack", help="write capsule entries back out as files")
    p.add_argument("capsule")
    p.add_argument("folder")

    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            capsule = pack_folder(args.folder, args.name)
            save_capsule(capsule, args.out)
            info = inspect_capsule(capsule)
            print(f"packed {info['entries']} entries, {info['chunks']} chunks")
            print(f"root pin: {info['root']}")
            print(f"wrote {args.out}")
        elif args.command == "inspect":
            _print(inspect_capsule(load_capsule(args.capsule)), args.json)
        elif args.command == "verify":
            problems = verify_capsule(load_capsule(args.capsule))
            if problems:
                for problem in problems:
                    print(f"FAIL {problem}")
                return 1
            print("capsule verified: every digest and the root pin match")
        elif args.command == "search":
            capsule = load_capsule(args.capsule)
            hits = search_capsule(capsule, args.query, args.limit)
            if args.json:
                _print(hits, True)
            elif not hits:
                print("no hits")
            else:
                for hit in hits:
                    print(f"[{hit['score']}] {hit['path']} chunk {hit['index']} id {hit['chunk_id']}")
                    print(f"    {hit['snippet']}")
            if args.receipt:
                receipt = make_receipt(capsule, args.query, hits)
                Path(args.receipt).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
                print(f"receipt {receipt['receipt_id']} wrote {args.receipt}")
        elif args.command == "check-receipt":
            capsule = load_capsule(args.capsule)
            receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
            problems = verify_receipt(capsule, receipt)
            if problems:
                for problem in problems:
                    print(f"FAIL {problem}")
                return 1
            print(f"receipt {receipt['receipt_id']} proven against root {capsule['root']}")
        elif args.command == "diff":
            _print(diff_capsules(load_capsule(args.old), load_capsule(args.new)), args.json)
        elif args.command == "merge":
            merged = merge_capsules(load_capsule(args.first), load_capsule(args.second), args.name, args.prefer)
            save_capsule(merged, args.out)
            print(f"merged into {args.out} root pin: {merged['root']}")
        elif args.command == "unpack":
            written = unpack_capsule(load_capsule(args.capsule), args.folder)
            print(f"unpacked {len(written)} entries into {args.folder}")
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
