"""MindCapsule tests. Author: Aryanmouli Cherupalli."""

import json
import tempfile
import unittest
from pathlib import Path

from mindcapsule.cli import main
from mindcapsule.core import (
    build_capsule,
    chunk_text,
    diff_capsules,
    inspect_capsule,
    load_capsule,
    make_entry,
    make_receipt,
    merge_capsules,
    pack_folder,
    save_capsule,
    search_capsule,
    unpack_capsule,
    verify_capsule,
    verify_receipt,
)


def sample_capsule():
    return build_capsule(
        "sample",
        [
            make_entry("memory.md", "# Agent Memory\n\nAgents share knowledge as pinned files.\n\nThe root pin proves the set."),
            make_entry("search.md", "# Local Search\n\nLexical search returns cited chunks every time."),
        ],
    )


class ChunkTests(unittest.TestCase):
    def test_paragraph_chunks(self):
        self.assertEqual(chunk_text("one\n\ntwo\n\nthree"), ["one\n\ntwo\n\nthree"])

    def test_long_paragraph_splits(self):
        chunks = chunk_text("word " * 400, max_chars=200)
        self.assertTrue(all(len(c) <= 200 for c in chunks))
        self.assertGreater(len(chunks), 3)

    def test_empty_text(self):
        self.assertEqual(chunk_text("  \n\n "), [])


class CapsuleTests(unittest.TestCase):
    def test_verify_clean_capsule(self):
        self.assertEqual(verify_capsule(sample_capsule()), [])

    def test_packing_is_deterministic(self):
        self.assertEqual(sample_capsule()["root"], sample_capsule()["root"])
        self.assertEqual(sample_capsule(), sample_capsule())

    def test_tampered_text_fails(self):
        capsule = sample_capsule()
        capsule["entries"][0]["text"] = "quietly changed"
        problems = verify_capsule(capsule)
        self.assertTrue(any("digest mismatch" in p for p in problems))

    def test_tampered_root_fails(self):
        capsule = sample_capsule()
        capsule["root"] = "0" * 64
        self.assertIn("capsule root mismatch", verify_capsule(capsule))

    def test_duplicate_paths_rejected(self):
        with self.assertRaises(ValueError):
            build_capsule("x", [make_entry("a.md", "one"), make_entry("a.md", "two")])

    def test_inspect_counts(self):
        info = inspect_capsule(sample_capsule())
        self.assertEqual(info["entries"], 2)
        self.assertEqual(info["paths"], ["memory.md", "search.md"])
        self.assertGreater(info["chunks"], 0)

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = save_capsule(sample_capsule(), Path(tmp) / "c.mindcapsule")
            self.assertEqual(load_capsule(path), sample_capsule())

    def test_load_rejects_foreign_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            path.write_text(json.dumps({"format": "other"}))
            with self.assertRaises(ValueError):
                load_capsule(path)

    def test_pack_folder_reads_notes_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("# Alpha\n\nfirst note")
            (root / "sub").mkdir()
            (root / "sub" / "b.txt").write_text("second note")
            (root / "image.png").write_bytes(b"\x89PNG")
            capsule = pack_folder(root, "notes")
            self.assertEqual(inspect_capsule(capsule)["paths"], ["a.md", "sub/b.txt"])

    def test_pack_empty_folder_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pack_folder(tmp)


class SearchAndReceiptTests(unittest.TestCase):
    def test_search_finds_cited_chunk(self):
        hits = search_capsule(sample_capsule(), "pinned files")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["path"], "memory.md")
        self.assertTrue(hits[0]["chunk_id"])

    def test_search_is_deterministic(self):
        capsule = sample_capsule()
        self.assertEqual(search_capsule(capsule, "search chunks"), search_capsule(capsule, "search chunks"))

    def test_search_no_match(self):
        self.assertEqual(search_capsule(sample_capsule(), "zebra quantum"), [])

    def test_receipt_verifies(self):
        capsule = sample_capsule()
        hits = search_capsule(capsule, "root pin")
        receipt = make_receipt(capsule, "root pin", hits)
        self.assertEqual(verify_receipt(capsule, receipt), [])

    def test_receipt_against_other_capsule_fails(self):
        capsule = sample_capsule()
        receipt = make_receipt(capsule, "root pin", search_capsule(capsule, "root pin"))
        other = build_capsule("other", [make_entry("z.md", "unrelated")])
        self.assertTrue(verify_receipt(other, receipt))

    def test_forged_receipt_fails(self):
        capsule = sample_capsule()
        receipt = make_receipt(capsule, "root pin", search_capsule(capsule, "root pin"))
        receipt["query"] = "something else"
        self.assertIn("receipt id mismatch", verify_receipt(capsule, receipt))


class DiffMergeUnpackTests(unittest.TestCase):
    def test_diff(self):
        old = sample_capsule()
        new = build_capsule(
            "sample",
            [
                make_entry("memory.md", "# Agent Memory\n\nChanged body."),
                make_entry("extra.md", "brand new"),
            ],
        )
        result = diff_capsules(old, new)
        self.assertEqual(result["added"], ["extra.md"])
        self.assertEqual(result["removed"], ["search.md"])
        self.assertEqual(result["changed"], ["memory.md"])

    def test_merge_clean(self):
        merged = merge_capsules(
            build_capsule("a", [make_entry("a.md", "alpha")]),
            build_capsule("b", [make_entry("b.md", "beta")]),
            "both",
        )
        self.assertEqual(inspect_capsule(merged)["entries"], 2)
        self.assertEqual(verify_capsule(merged), [])

    def test_merge_conflict_raises(self):
        with self.assertRaises(ValueError):
            merge_capsules(
                build_capsule("a", [make_entry("x.md", "one")]),
                build_capsule("b", [make_entry("x.md", "two")]),
                "both",
            )

    def test_merge_prefer_second(self):
        merged = merge_capsules(
            build_capsule("a", [make_entry("x.md", "one")]),
            build_capsule("b", [make_entry("x.md", "two")]),
            "both",
            prefer="second",
        )
        self.assertEqual(merged["entries"][0]["text"], "two")

    def test_unpack_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            written = unpack_capsule(sample_capsule(), tmp)
            self.assertEqual(sorted(written), ["memory.md", "search.md"])
            self.assertIn("pinned files", (Path(tmp) / "memory.md").read_text())

    def test_unpack_blocks_path_escape(self):
        capsule = build_capsule("evil", [make_entry("../escape.md", "nope")])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                unpack_capsule(capsule, Path(tmp) / "out")


class CliTests(unittest.TestCase):
    def test_full_cli_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = root / "notes"
            notes.mkdir()
            (notes / "a.md").write_text("# Alpha\n\nAgents pin knowledge by root digest.")
            capsule = root / "a.mindcapsule"
            receipt = root / "receipt.json"
            self.assertEqual(main(["pack", str(notes), str(capsule), "--name", "alpha"]), 0)
            self.assertEqual(main(["inspect", str(capsule)]), 0)
            self.assertEqual(main(["verify", str(capsule)]), 0)
            self.assertEqual(main(["search", str(capsule), "root digest", "--receipt", str(receipt)]), 0)
            self.assertEqual(main(["check-receipt", str(capsule), str(receipt)]), 0)
            self.assertEqual(main(["diff", str(capsule), str(capsule)]), 0)
            self.assertEqual(main(["unpack", str(capsule), str(root / "out")]), 0)

    def test_cli_verify_tampered_returns_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            capsule = sample_capsule()
            capsule["root"] = "f" * 64
            path = save_capsule(capsule, Path(tmp) / "bad.mindcapsule")
            self.assertEqual(main(["verify", str(path)]), 1)


if __name__ == "__main__":
    unittest.main()
