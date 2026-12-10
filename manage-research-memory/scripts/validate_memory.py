#!/usr/bin/env python3
"""Validate the core Markdown research-memory contract."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

try:
    import yaml
except ImportError:  # pragma: no cover - exercised by CLI environments
    yaml = None


TOPIC_RE = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
NOTE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER_RE = re.compile(r"__REPLACE_[A-Z0-9_]+__")
LINK_RE = re.compile(r"(?<!!)\[[^]]*]\(([^)]+)\)")

NOTE_TYPES = {
    "concept",
    "component",
    "behavior",
    "decision",
    "evidence",
    "failure-mode",
    "procedure",
    "question",
    "source",
    "test-scenario",
}
SOURCE_TYPES = {
    "primary",
    "secondary",
    "internal",
    "user-provided",
    "observation",
    "synthesis",
}
CONFIDENCE = {"high", "medium", "low"}


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    path: str
    message: str


@dataclass
class Document:
    path: Path
    relative: str
    text: str
    body: str
    metadata: dict
    topic: str
    draft: bool
    index: bool


class Validator:
    def __init__(self, root: Path, *, allow_empty: bool = False) -> None:
        self.root = root.resolve()
        self.allow_empty = allow_empty
        self.issues: list[Issue] = []
        self.documents: dict[Path, Document] = {}
        self.notes: list[Document] = []
        self.indexes: list[Document] = []
        self.note_ids: dict[str, list[Document]] = defaultdict(list)

    def add(self, severity: str, code: str, path: str | Path, message: str) -> None:
        if isinstance(path, Path):
            try:
                path = path.resolve().relative_to(self.root).as_posix()
            except ValueError:
                path = str(path)
        self.issues.append(Issue(severity, code, path, message))

    def classify(self, path: Path) -> tuple[str, bool, bool] | None:
        parts = path.relative_to(self.root).parts
        if len(parts) == 3 and parts[0] == "drafts":
            topic, filename = parts[1], parts[2]
            return topic, True, filename == "_index.md"
        if len(parts) == 2 and parts[0] != "drafts":
            topic, filename = parts
            return topic, False, filename == "_index.md"
        self.add(
            "error", "path.layout", path, "Markdown file is outside a topic collection"
        )
        return None

    def load(self) -> None:
        if (self.root / ".research-memory").exists():
            self.add(
                "error",
                "layout.legacy-control",
                ".research-memory",
                "legacy control-plane directory is not part of this format",
            )
        for path in sorted(self.root.rglob("*.md")):
            classification = self.classify(path)
            if classification is None:
                continue
            topic, draft, index = classification
            if not TOPIC_RE.fullmatch(topic):
                self.add(
                    "error", "path.topic", path, f"invalid topic directory {topic!r}"
                )
            if path.name != "_index.md" and not TOPIC_RE.fullmatch(path.stem):
                self.add(
                    "error",
                    "path.filename",
                    path,
                    "note filename must be lowercase words separated by hyphens or underscores",
                )
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as error:
                self.add("error", "file.read", path, str(error))
                continue
            if PLACEHOLDER_RE.search(text):
                self.add(
                    "error", "placeholder", path, "reserved template token remains"
                )
            metadata, body = self.parse_frontmatter(path, text)
            if metadata is None:
                continue
            document = Document(
                path.resolve(),
                path.relative_to(self.root).as_posix(),
                text,
                body,
                metadata,
                topic,
                draft,
                index,
            )
            self.documents[document.path] = document
            self.validate_links(document)
            if index:
                self.indexes.append(document)
            else:
                self.notes.append(document)

    def parse_frontmatter(self, path: Path, text: str) -> tuple[dict | None, str]:
        lines = text.splitlines()
        if not lines or lines[0] != "---":
            self.add("error", "frontmatter.missing", path, "missing YAML frontmatter")
            return None, text
        try:
            closing = lines.index("---", 1)
        except ValueError:
            self.add("error", "frontmatter.unclosed", path, "frontmatter is not closed")
            return None, text
        try:
            metadata = yaml.safe_load("\n".join(lines[1:closing]))
        except yaml.YAMLError as error:
            self.add("error", "frontmatter.yaml", path, str(error).splitlines()[0])
            return None, "\n".join(lines[closing + 1 :])
        if not isinstance(metadata, dict):
            self.add(
                "error", "frontmatter.mapping", path, "frontmatter must be a mapping"
            )
            return None, "\n".join(lines[closing + 1 :])
        return metadata, "\n".join(lines[closing + 1 :])

    def required(self, document: Document, fields: set[str]) -> None:
        missing = sorted(field for field in fields if field not in document.metadata)
        if missing:
            self.add(
                "error",
                "metadata.missing",
                document.relative,
                f"missing fields: {', '.join(missing)}",
            )

    def string(
        self, document: Document, field: str, *, permit_pending: bool = True
    ) -> str | None:
        value = document.metadata.get(field)
        if not isinstance(value, str) or not value.strip():
            self.add(
                "error",
                "metadata.string",
                document.relative,
                f"{field} must be a non-empty string",
            )
            return None
        if not permit_pending and value == "pending":
            self.add(
                "error",
                "metadata.pending",
                document.relative,
                f"published {field} cannot be pending",
            )
        return value

    def string_list(
        self, document: Document, field: str, *, allow_empty: bool
    ) -> list[str]:
        value = document.metadata.get(field)
        if not isinstance(value, list) or (not allow_empty and not value):
            qualifier = "possibly empty" if allow_empty else "non-empty"
            self.add(
                "error",
                "metadata.list",
                document.relative,
                f"{field} must be a {qualifier} list",
            )
            return []
        if any(not isinstance(entry, str) or not entry.strip() for entry in value):
            self.add(
                "error",
                "metadata.list",
                document.relative,
                f"{field} entries must be non-empty strings",
            )
            return []
        if len(value) != len(set(value)):
            self.add(
                "error",
                "metadata.list",
                document.relative,
                f"{field} entries must be unique",
            )
        return value

    def date_field(
        self, document: Document, field: str, *, pending_allowed: bool
    ) -> None:
        value = document.metadata.get(field)
        if pending_allowed and value == "pending":
            return
        if isinstance(value, date):
            return
        if not isinstance(value, str) or not DATE_RE.fullmatch(value):
            self.add(
                "error",
                "metadata.date",
                document.relative,
                f"{field} must use YYYY-MM-DD",
            )

    def enum(self, document: Document, field: str, values: set[str]) -> None:
        if document.metadata.get(field) not in values:
            self.add(
                "error",
                "metadata.enum",
                document.relative,
                f"{field} must be one of {', '.join(sorted(values))}",
            )

    def validate_notes(self) -> None:
        fields = {
            "note_id",
            "title",
            "aliases",
            "note_type",
            "topic",
            "source_type",
            "confidence",
            "owner",
            "last_verified",
            "review_state",
            "reviewer",
            "reviewed_on",
            "sources",
        }
        for note in self.notes:
            self.required(note, fields)
            note_id = note.metadata.get("note_id")
            if not isinstance(note_id, str) or not NOTE_ID_RE.fullmatch(note_id):
                self.add(
                    "error", "note.id", note.relative, "note_id has an invalid format"
                )
            else:
                self.note_ids[note_id].append(note)
            for field in ("title", "topic", "source_type", "owner", "reviewer"):
                self.string(
                    note,
                    field,
                    permit_pending=note.draft or field not in {"owner", "reviewer"},
                )
            if note.metadata.get("topic") != note.topic:
                self.add(
                    "error",
                    "note.topic",
                    note.relative,
                    "topic must match the containing directory",
                )
            self.string_list(note, "aliases", allow_empty=True)
            self.string_list(note, "sources", allow_empty=False)
            self.enum(note, "note_type", NOTE_TYPES)
            self.enum(note, "source_type", SOURCE_TYPES)
            self.enum(note, "confidence", CONFIDENCE)
            self.date_field(note, "last_verified", pending_allowed=note.draft)
            self.date_field(note, "reviewed_on", pending_allowed=note.draft)
            expected_state = "pending" if note.draft else "approved"
            if note.metadata.get("review_state") != expected_state:
                self.add(
                    "error",
                    "review.state",
                    note.relative,
                    f"review_state must be {expected_state!r} in this location",
                )
            if note.draft:
                for field in ("reviewer", "reviewed_on"):
                    if note.metadata.get(field) != "pending":
                        self.add(
                            "error",
                            "review.pending",
                            note.relative,
                            f"draft {field} must be pending",
                        )
            elif note.metadata.get("reviewer") == "pending":
                self.add(
                    "error",
                    "review.reviewer",
                    note.relative,
                    "published reviewer cannot be pending",
                )

    def validate_note_ids(self) -> None:
        for note_id, notes in self.note_ids.items():
            if len(notes) == 1:
                continue
            if len(notes) != 2:
                self.add(
                    "error",
                    "note.id.duplicate",
                    notes[-1].relative,
                    f"note_id {note_id!r} appears more than twice",
                )
                continue
            drafts = [note for note in notes if note.draft]
            published = [note for note in notes if not note.draft]
            if len(drafts) != 1 or len(published) != 1:
                self.add(
                    "error",
                    "note.id.duplicate",
                    notes[-1].relative,
                    f"note_id {note_id!r} is not one draft/published amendment pair",
                )
                continue
            draft, baseline = drafts[0], published[0]
            if draft.topic != baseline.topic or draft.path.name != baseline.path.name:
                self.add(
                    "error",
                    "amendment.identity",
                    draft.relative,
                    "draft amendment must match the published topic and filename",
                )

    def validate_indexes(self) -> None:
        index_by_collection = {
            (index.draft, index.topic): index for index in self.indexes
        }
        for note in self.notes:
            if (note.draft, note.topic) not in index_by_collection:
                self.add(
                    "error",
                    "index.missing",
                    note.relative,
                    "topic collection has no _index.md",
                )

        for index in self.indexes:
            self.required(
                index,
                {"title", "note_type", "topic", "collection", "owner", "last_updated"},
            )
            for field in ("title", "topic", "owner"):
                self.string(
                    index, field, permit_pending=index.draft or field != "owner"
                )
            if index.metadata.get("note_type") != "index":
                self.add(
                    "error", "index.type", index.relative, "note_type must be 'index'"
                )
            if index.metadata.get("topic") != index.topic:
                self.add(
                    "error",
                    "index.topic",
                    index.relative,
                    "topic must match the containing directory",
                )
            expected_collection = "draft" if index.draft else "published"
            if index.metadata.get("collection") != expected_collection:
                self.add(
                    "error",
                    "index.collection",
                    index.relative,
                    f"collection must be {expected_collection!r}",
                )
            self.date_field(index, "last_updated", pending_allowed=False)
            self.validate_navigation(index)

    def table_rows(self, body: str, heading: str) -> list[list[str]]:
        lines = body.splitlines()
        try:
            start = next(
                index
                for index, line in enumerate(lines)
                if line.strip() == f"## {heading}"
            )
        except StopIteration:
            return []
        table: list[list[str]] = []
        for line in lines[start + 1 :]:
            stripped = line.strip()
            if stripped.startswith("## "):
                break
            if stripped.startswith("|") and stripped.endswith("|"):
                table.append([cell.strip() for cell in stripped.strip("|").split("|")])
            elif table and stripped and not stripped.startswith("<!--"):
                break
        return table[2:] if len(table) >= 2 else []

    def validate_navigation(self, index: Document) -> None:
        rows = self.table_rows(index.body, "Navigation")
        linked: list[Path] = []
        for cells in rows:
            if len(cells) != 5:
                self.add(
                    "error",
                    "index.columns",
                    index.relative,
                    "navigation rows must have five columns",
                )
                continue
            _, note_cell, note_type, review, confidence = cells
            links = LINK_RE.findall(note_cell)
            if len(links) != 1:
                self.add(
                    "error",
                    "index.note",
                    index.relative,
                    "navigation row must link exactly one note",
                )
                continue
            target = (index.path.parent / unquote(urlparse(links[0]).path)).resolve()
            note = self.documents.get(target)
            if note is None or note.index or target.parent != index.path.parent:
                self.add(
                    "error",
                    "index.note",
                    index.relative,
                    "navigation link must target a note in the same directory",
                )
                continue
            linked.append(target)
            expected_review = "pending" if index.draft else "approved"
            expected = (
                note.metadata.get("note_type"),
                expected_review,
                note.metadata.get("confidence"),
            )
            if (note_type, review, confidence) != expected:
                self.add(
                    "error",
                    "index.metadata",
                    index.relative,
                    f"navigation metadata does not match {note.path.name}",
                )
        expected_paths = {
            note.path
            for note in self.notes
            if note.draft == index.draft and note.topic == index.topic
        }
        linked_paths = set(linked)
        for missing in sorted(expected_paths - linked_paths):
            self.add(
                "error",
                "index.coverage",
                index.relative,
                f"note is not linked: {missing.name}",
            )
        if len(linked) != len(linked_paths):
            self.add(
                "error",
                "index.duplicate",
                index.relative,
                "a note is linked more than once",
            )

    def validate_links(self, document: Document) -> None:
        lines: list[str] = []
        in_fence = False
        for line in document.body.splitlines():
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if not in_fence:
                lines.append(line)
        for raw in LINK_RE.findall("\n".join(lines)):
            target = raw.strip().split(maxsplit=1)[0].strip("<>")
            parsed = urlparse(target)
            if parsed.scheme or not parsed.path:
                continue
            decoded = unquote(parsed.path)
            if "\\" in decoded:
                self.add(
                    "error",
                    "link.separator",
                    document.relative,
                    f"use forward slashes: {target}",
                )
                continue
            candidate = (document.path.parent / decoded).resolve()
            try:
                candidate.relative_to(self.root)
            except ValueError:
                self.add(
                    "error",
                    "link.outside",
                    document.relative,
                    f"link leaves memory root: {target}",
                )
                continue
            if not candidate.exists():
                self.add(
                    "error",
                    "link.missing",
                    document.relative,
                    f"link target does not exist: {target}",
                )

    def run(self) -> dict:
        self.load()
        self.validate_notes()
        self.validate_note_ids()
        self.validate_indexes()
        if not self.notes and not self.allow_empty:
            self.add(
                "error",
                "memory.empty",
                ".",
                "memory contains no notes; use --allow-empty only for an intentional empty root",
            )
        amendments = sum(1 for notes in self.note_ids.values() if len(notes) == 2)
        self.issues.sort(
            key=lambda issue: (issue.path, issue.severity, issue.code, issue.message)
        )
        return {
            "issues": [asdict(issue) for issue in self.issues],
            "summary": {
                "documents": len(self.documents),
                "indexes": len(self.indexes),
                "notes": len(self.notes),
                "drafts": sum(note.draft for note in self.notes),
                "published": sum(not note.draft for note in self.notes),
                "amendments": amendments,
            },
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-root", type=Path, required=True)
    parser.add_argument("--allow-empty", action="store_true")
    parser.add_argument("--warnings-as-errors", action="store_true")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if yaml is None:
        print("ERROR: PyYAML is required", file=sys.stderr)
        return 2
    root = args.memory_root.resolve()
    if not root.is_dir():
        print(f"ERROR: memory root is not a directory: {root}", file=sys.stderr)
        return 2
    result = Validator(root, allow_empty=args.allow_empty).run()
    issues = result["issues"]
    errors = sum(issue["severity"] == "error" for issue in issues)
    warnings = sum(issue["severity"] == "warning" for issue in issues)
    failed = errors > 0 or (args.warnings_as_errors and warnings > 0)
    if args.format == "json":
        print(json.dumps({"valid": not failed, **result}, indent=2, sort_keys=True))
    else:
        for issue in issues:
            print(
                f"{issue['severity'].upper()} [{issue['code']}] {issue['path']}: {issue['message']}"
            )
        summary = result["summary"]
        counts = ", ".join(f"{key}={value}" for key, value in summary.items())
        print(
            f"Validation {'failed' if failed else 'passed'}: {counts}; errors={errors}, warnings={warnings}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
