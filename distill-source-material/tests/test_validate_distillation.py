"""Focused tests for the distillation validator's core contract."""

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
SCRIPT = SKILL_ROOT / "scripts" / "validate_distillation.py"
SPEC = importlib.util.spec_from_file_location("validate_distillation", SCRIPT)
assert SPEC and SPEC.loader
VALIDATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = VALIDATOR
SPEC.loader.exec_module(VALIDATOR)


class KnowledgeFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "sources/source-one/items").mkdir(parents=True)
        (root / "sources/source-one/intents").mkdir(parents=True)
        (root / "groups/general").mkdir(parents=True)

    def write(self, relative: str, metadata: dict, body: str = "") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        frontmatter = yaml.safe_dump(metadata, sort_keys=False).strip()
        path.write_text(f"---\n{frontmatter}\n---\n\n{body}\n", encoding="utf-8")
        return path

    def build(self) -> None:
        model = ["provider/model-version"]
        self.write(
            "_index.md",
            {
                "title": "Collection",
                "collection_id": "collection-one",
                "last_updated": "2026-08-10",
                "model": model,
            },
            "# Collection",
        )
        self.write(
            "reconstruction.md",
            {
                "title": "Collection reconstruction",
                "reconstruction_scope": "collection",
                "last_updated": "2026-08-10",
                "model": model,
            },
            "# Collection reconstruction",
        )
        self.write(
            "research-followups.md",
            {
                "title": "Research follow-ups",
                "collection_id": "collection-one",
                "last_updated": "2026-08-10",
                "model": model,
            },
            """# Research follow-ups

| ID | External reference as presented | Source item | Source location | How the source uses it | Research question | Group | Priority |
| --- | --- | --- | --- | --- | --- | --- | --- |""",
        )
        self.write(
            "sources/source-one/_source.md",
            {
                "source_id": "source-one",
                "title": "Source one",
                "source_type": "document",
                "creator": "Author",
                "original_source": "supplied.pdf",
                "local_material": "supplied.pdf",
                "captured": "2026-08-10",
                "groups": ["general"],
                "coverage": "complete",
                "model": model,
            },
            "# Source one",
        )
        self.write(
            "sources/source-one/exclusions.md",
            {
                "source_id": "source-one",
                "last_updated": "2026-08-10",
                "model": model,
            },
            """# Exclusions

## Exclusions

| Location | Applies to | Category | Description | Rationale | Treatment |
| --- | --- | --- | --- | --- | --- |

None identified.""",
        )
        self.write(
            "sources/source-one/items/item-one.md",
            {
                "item_id": "item-one",
                "title": "Item one",
                "item_type": "claim",
                "source_id": "source-one",
                "source_locator": "p. 1",
                "locator_precision": "exact",
                "presentation": "author-claim",
                "groups": ["general"],
                "external_references": [],
                "model": model,
            },
            "# Item one",
        )
        self.write(
            "sources/source-one/intents/intent-one.md",
            {
                "intent_id": "intent-one",
                "title": "Intent one",
                "source_id": "source-one",
                "source_locator": "p. 1",
                "locator_precision": "exact",
                "intent_basis": "stated",
                "groups": ["general"],
                "items": ["../items/item-one.md"],
                "model": model,
            },
            "# Intent one",
        )
        self.write(
            "groups/general/_index.md",
            {
                "group_id": "general",
                "title": "General",
                "purpose": "General reference",
                "source_ids": ["source-one"],
                "extraction_depth": "standard",
                "reconstruction_mode": "thematic",
                "default_followup_priority": "medium",
                "model": model,
            },
            "# General",
        )
        self.write(
            "groups/general/reconstruction.md",
            {
                "title": "General reconstruction",
                "reconstruction_scope": "group",
                "group_id": "general",
                "last_updated": "2026-08-10",
                "model": model,
            },
            "# General reconstruction",
        )


class ValidatorTests(unittest.TestCase):
    def validate(self, change=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        fixture = KnowledgeFixture(Path(temporary.name))
        fixture.build()
        if change:
            change(fixture)
        return VALIDATOR.Validator(fixture.root).run(), fixture

    def test_valid_minimal_knowledge_base(self) -> None:
        result, _ = self.validate()
        self.assertEqual([], result["issues"])
        self.assertEqual(
            {
                "documents": 9,
                "sources": 1,
                "groups": 1,
                "items": 1,
                "intents": 1,
                "followups": 0,
            },
            result["summary"],
        )

    def test_missing_model_is_an_error(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            path = fixture.root / "_index.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("model:\n- provider/model-version\n", ""), encoding="utf-8"
            )

        result, _ = self.validate(change)
        self.assertIn("model", {issue["code"] for issue in result["issues"]})

    def test_unknown_model_warns_without_failing_default_validation(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            for path in fixture.root.rglob("*.md"):
                text = path.read_text(encoding="utf-8")
                path.write_text(
                    text.replace("provider/model-version", "unknown"),
                    encoding="utf-8",
                )

        result, _ = self.validate(change)
        self.assertNotIn("error", {issue["severity"] for issue in result["issues"]})
        self.assertEqual(
            {"model.unknown"}, {issue["code"] for issue in result["issues"]}
        )

    def test_model_descriptors_must_be_trimmed(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            path = fixture.root / "_index.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace(
                    "- provider/model-version", "- ' provider/model-version '"
                ),
                encoding="utf-8",
            )

        result, _ = self.validate(change)
        self.assertIn("model", {issue["code"] for issue in result["issues"]})

    def test_placeholder_and_broken_link_are_errors(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            path = fixture.root / "_index.md"
            with path.open("a", encoding="utf-8") as handle:
                handle.write("\n__REPLACE_THING__ [missing](missing.md)\n")

        result, _ = self.validate(change)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("placeholder", codes)
        self.assertIn("link.missing", codes)

    def test_followup_row_and_item_backlink_must_match(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            item = fixture.root / "sources/source-one/items/item-one.md"
            text = item.read_text(encoding="utf-8")
            item.write_text(
                text.replace(
                    "external_references: []",
                    "external_references:\n- ref-source-one-1",
                ),
                encoding="utf-8",
            )
            ledger = fixture.root / "research-followups.md"
            with ledger.open("a", encoding="utf-8") as handle:
                handle.write(
                    "| ref-source-one-1 | Study | [Item](sources/source-one/items/item-one.md) | p. 2 | Support | Is it supported? | general | medium |\n"
                )

        result, _ = self.validate(change)
        self.assertIn("followup.locator", {issue["code"] for issue in result["issues"]})

    def test_valid_followup_is_counted(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            item = fixture.root / "sources/source-one/items/item-one.md"
            text = item.read_text(encoding="utf-8")
            item.write_text(
                text.replace(
                    "external_references: []",
                    "external_references:\n- ref-source-one-1",
                ),
                encoding="utf-8",
            )
            ledger = fixture.root / "research-followups.md"
            with ledger.open("a", encoding="utf-8") as handle:
                handle.write(
                    "| ref-source-one-1 | Study | [Item](sources/source-one/items/item-one.md) | p. 1 | Support | Is it supported? | general | medium |\n"
                )

        result, _ = self.validate(change)
        self.assertEqual([], result["issues"])
        self.assertEqual(1, result["summary"]["followups"])

    def test_unknown_group_is_an_error(self) -> None:
        def change(fixture: KnowledgeFixture) -> None:
            path = fixture.root / "sources/source-one/items/item-one.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("- general", "- missing"), encoding="utf-8")

        result, _ = self.validate(change)
        self.assertIn("item.group", {issue["code"] for issue in result["issues"]})

    def test_cli_json_and_input_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            fixture = KnowledgeFixture(Path(temporary))
            fixture.build()
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--knowledge-root",
                    temporary,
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
            [
                sys.executable,
                str(SCRIPT),
                "--knowledge-root",
                "/path/that/does/not/exist",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, missing.returncode)


if __name__ == "__main__":
    unittest.main()
