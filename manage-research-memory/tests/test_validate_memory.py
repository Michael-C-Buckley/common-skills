"""Focused tests for the research-memory validator's core contract."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate_memory.py"
SPEC = importlib.util.spec_from_file_location("validate_memory", SCRIPT)
assert SPEC and SPEC.loader
VALIDATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = VALIDATOR
SPEC.loader.exec_module(VALIDATOR)


class MemoryFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "drafts/networking").mkdir(parents=True)
        (root / "networking").mkdir(parents=True)

    def write(self, relative: str, metadata: dict, body: str = "") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        frontmatter = yaml.safe_dump(metadata, sort_keys=False).strip()
        path.write_text(f"---\n{frontmatter}\n---\n\n{body}\n", encoding="utf-8")
        return path

    def note_metadata(self, *, draft: bool, note_id: str, title: str) -> dict:
        return {
            "note_id": note_id,
            "title": title,
            "aliases": [],
            "note_type": "concept",
            "topic": "networking",
            "source_type": "synthesis",
            "confidence": "medium",
            "owner": "pending" if draft else "network-team",
            "last_verified": "pending" if draft else "2026-08-10",
            "review_state": "pending" if draft else "approved",
            "reviewer": "pending" if draft else "reviewer@example",
            "reviewed_on": "pending" if draft else "2026-08-10",
            "sources": ["test evidence"],
        }

    def index_metadata(self, *, draft: bool) -> dict:
        return {
            "title": "Networking Knowledge Index",
            "note_type": "index",
            "topic": "networking",
            "collection": "draft" if draft else "published",
            "owner": "pending" if draft else "network-team",
            "last_updated": "2026-08-10",
        }

    def navigation(self, *, filename: str, title: str, review: str) -> str:
        return f"""# Networking Knowledge Index

## Navigation

| Question | Note | Type | Review | Confidence |
| --- | --- | --- | --- | --- |
| What is this? | [{title}]({filename}) | concept | {review} | medium |"""

    def build(self) -> None:
        self.write(
            "drafts/networking/draft-note.md",
            self.note_metadata(draft=True, note_id="draft-note", title="Draft note"),
            "# Draft note\n\nPending finding.",
        )
        self.write(
            "drafts/networking/_index.md",
            self.index_metadata(draft=True),
            self.navigation(
                filename="draft-note.md", title="Draft note", review="pending"
            ),
        )
        self.write(
            "networking/published-note.md",
            self.note_metadata(
                draft=False, note_id="published-note", title="Published note"
            ),
            "# Published note\n\nApproved finding.",
        )
        self.write(
            "networking/_index.md",
            self.index_metadata(draft=False),
            self.navigation(
                filename="published-note.md", title="Published note", review="approved"
            ),
        )


class ValidatorTests(unittest.TestCase):
    def validate(self, change=None, *, allow_empty: bool = False):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        fixture = MemoryFixture(Path(temporary.name))
        fixture.build()
        if change:
            change(fixture)
        return VALIDATOR.Validator(fixture.root, allow_empty=allow_empty).run(), fixture

    def test_valid_memory(self) -> None:
        result, _ = self.validate()
        self.assertEqual([], result["issues"])
        self.assertEqual(
            {
                "documents": 4,
                "indexes": 2,
                "notes": 2,
                "drafts": 1,
                "published": 1,
                "amendments": 0,
            },
            result["summary"],
        )

    def test_published_note_requires_approval_and_identity(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            path = fixture.root / "networking/published-note.md"
            text = path.read_text(encoding="utf-8")
            text = text.replace("review_state: approved", "review_state: pending")
            text = text.replace("reviewer: reviewer@example", "reviewer: pending")
            path.write_text(text, encoding="utf-8")

        result, _ = self.validate(change)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("review.state", codes)
        self.assertIn("review.reviewer", codes)

    def test_draft_cannot_claim_approval(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            path = fixture.root / "drafts/networking/draft-note.md"
            text = path.read_text(encoding="utf-8")
            text = text.replace("review_state: pending", "review_state: approved")
            text = text.replace("reviewer: pending", "reviewer: reviewer@example")
            path.write_text(text, encoding="utf-8")

        result, _ = self.validate(change)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("review.state", codes)
        self.assertIn("review.pending", codes)

    def test_matching_draft_amendment_may_share_note_id(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            draft = fixture.root / "drafts/networking/draft-note.md"
            draft.unlink()
            fixture.write(
                "drafts/networking/published-note.md",
                fixture.note_metadata(
                    draft=True, note_id="published-note", title="Replacement"
                ),
                "# Replacement",
            )
            fixture.write(
                "drafts/networking/_index.md",
                fixture.index_metadata(draft=True),
                fixture.navigation(
                    filename="published-note.md", title="Replacement", review="pending"
                ),
            )

        result, _ = self.validate(change)
        self.assertEqual([], result["issues"])
        self.assertEqual(1, result["summary"]["amendments"])

    def test_duplicate_id_outside_amendment_pair_is_an_error(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            path = fixture.root / "drafts/networking/draft-note.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("note_id: draft-note", "note_id: published-note"),
                encoding="utf-8",
            )

        result, _ = self.validate(change)
        self.assertIn(
            "amendment.identity", {issue["code"] for issue in result["issues"]}
        )

    def test_index_must_cover_notes_with_matching_metadata(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            index = fixture.root / "networking/_index.md"
            text = index.read_text(encoding="utf-8")
            index.write_text(
                text.replace("| approved | medium |", "| pending | high |"),
                encoding="utf-8",
            )

        result, _ = self.validate(change)
        self.assertIn("index.metadata", {issue["code"] for issue in result["issues"]})

    def test_legacy_control_plane_and_broken_links_are_errors(self) -> None:
        def change(fixture: MemoryFixture) -> None:
            (fixture.root / ".research-memory").mkdir()
            path = fixture.root / "drafts/networking/draft-note.md"
            with path.open("a", encoding="utf-8") as handle:
                handle.write("\n[Missing](missing.md)\n")

        result, _ = self.validate(change)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("layout.legacy-control", codes)
        self.assertIn("link.missing", codes)

    def test_allow_empty_and_cli_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = VALIDATOR.Validator(root, allow_empty=True).run()
            self.assertEqual([], result["issues"])

            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--memory-root",
                    temporary,
                    "--allow-empty",
                    "--format",
                    "json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, completed.returncode, completed.stderr)
            self.assertTrue(json.loads(completed.stdout)["valid"])

        missing = subprocess.run(
            [sys.executable, str(SCRIPT), "--memory-root", "/path/that/does/not/exist"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, missing.returncode)


if __name__ == "__main__":
    unittest.main()
