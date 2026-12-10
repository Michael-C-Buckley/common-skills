#!/usr/bin/env python3
"""Validate the core distillation knowledge-base contract."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

try:
    import yaml
except ImportError:  # pragma: no cover - exercised by CLI environments
    yaml = None


ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FOLLOWUP_ID_RE = re.compile(r"^ref-([a-z0-9]+(?:-[a-z0-9]+)*)-[a-z0-9]+$")
PLACEHOLDER_RE = re.compile(r"__REPLACE_[A-Z0-9_]+__")
LINK_RE = re.compile(r"(?<!!)\[[^]]*]\(([^)]+)\)")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ITEM_TYPES = {
    "claim",
    "concept",
    "definition",
    "example",
    "framework",
    "procedure",
    "question",
    "structure",
}
PRESENTATIONS = {
    "author-claim",
    "author-opinion",
    "quotation",
    "reported-view",
    "compiler-inference",
}
LOCATOR_PRECISIONS = {"exact", "approximate", "unknown"}
EXTRACTION_DEPTHS = {"exhaustive", "standard", "selective"}
RECONSTRUCTION_MODES = {
    "thematic",
    "procedural",
    "chronological",
    "comparative",
    "source-order",
}
PRIORITIES = {"high", "medium", "low", "deferred"}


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


class Validator:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.issues: list[Issue] = []
        self.documents: dict[Path, Document] = {}
        self.sources: dict[str, Document] = {}
        self.groups: dict[str, Document] = {}
        self.items: dict[str, Document] = {}
        self.intents: dict[str, Document] = {}
        self.followups: dict[str, dict[str, str]] = {}

    def add(self, severity: str, code: str, path: str | Path, message: str) -> None:
        if isinstance(path, Path):
            try:
                path = path.resolve().relative_to(self.root).as_posix()
            except ValueError:
                path = str(path)
        self.issues.append(Issue(severity, code, path, message))

    def load_documents(self) -> None:
        for path in sorted(self.root.rglob("*.md")):
            relative = path.relative_to(self.root).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as error:
                self.add("error", "file.read", relative, str(error))
                continue
            if PLACEHOLDER_RE.search(text):
                self.add(
                    "error", "placeholder", relative, "reserved template token remains"
                )
            metadata, body = self.parse_frontmatter(relative, text)
            if metadata is None:
                continue
            document = Document(path.resolve(), relative, text, body, metadata)
            self.documents[document.path] = document
            self.validate_model(document)
            self.validate_links(document)

    def parse_frontmatter(self, relative: str, text: str) -> tuple[dict | None, str]:
        lines = text.splitlines()
        if not lines or lines[0] != "---":
            self.add(
                "error", "frontmatter.missing", relative, "missing YAML frontmatter"
            )
            return None, text
        try:
            closing = lines.index("---", 1)
        except ValueError:
            self.add(
                "error", "frontmatter.unclosed", relative, "frontmatter is not closed"
            )
            return None, text
        try:
            metadata = yaml.safe_load("\n".join(lines[1:closing]))
        except yaml.YAMLError as error:
            self.add("error", "frontmatter.yaml", relative, str(error).splitlines()[0])
            return None, "\n".join(lines[closing + 1 :])
        if not isinstance(metadata, dict):
            self.add(
                "error",
                "frontmatter.mapping",
                relative,
                "frontmatter must be a mapping",
            )
            return None, "\n".join(lines[closing + 1 :])
        return metadata, "\n".join(lines[closing + 1 :])

    def validate_model(self, document: Document) -> None:
        model = document.metadata.get("model")
        if not isinstance(model, list) or not model:
            self.add(
                "error", "model", document.relative, "model must be a non-empty list"
            )
            return
        if any(
            not isinstance(value, str) or not value.strip() or value != value.strip()
            for value in model
        ):
            self.add(
                "error",
                "model",
                document.relative,
                "model entries must be non-empty, trimmed strings",
            )
            return
        if len(model) != len(set(model)):
            self.add(
                "error", "model", document.relative, "model entries must be unique"
            )
        if "unknown" in model:
            self.add(
                "warning",
                "model.unknown",
                document.relative,
                "model identity is unavailable; replace `unknown` when known",
            )

    def validate_links(self, document: Document) -> None:
        outside_fence: list[str] = []
        in_fence = False
        for line in document.body.splitlines():
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if not in_fence:
                outside_fence.append(line)
        for raw in LINK_RE.findall("\n".join(outside_fence)):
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
                    f"link leaves knowledge root: {target}",
                )
                continue
            if not candidate.exists():
                self.add(
                    "error",
                    "link.missing",
                    document.relative,
                    f"link target does not exist: {target}",
                )

    def required(self, document: Document, fields: set[str]) -> None:
        missing = sorted(field for field in fields if field not in document.metadata)
        if missing:
            self.add(
                "error",
                "metadata.missing",
                document.relative,
                f"missing fields: {', '.join(missing)}",
            )

    def validate_id(
        self, document: Document, field: str, expected: str | None = None
    ) -> str | None:
        value = document.metadata.get(field)
        if not isinstance(value, str) or not ID_RE.fullmatch(value):
            self.add(
                "error",
                "id",
                document.relative,
                f"{field} must be a lowercase hyphenated ID",
            )
            return None
        if expected is not None and value != expected:
            self.add(
                "error",
                "id.path",
                document.relative,
                f"{field} must match path value {expected!r}",
            )
        return value

    def validate_string_list(
        self, document: Document, field: str, *, allow_empty: bool = False
    ) -> list[str]:
        value = document.metadata.get(field)
        if not isinstance(value, list) or (not value and not allow_empty):
            self.add(
                "error",
                "metadata.list",
                document.relative,
                f"{field} must be {'a' if allow_empty else 'a non-empty'} list",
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

    def validate_date(
        self, document: Document, field: str, *, allow_unknown: bool = False
    ) -> None:
        value = document.metadata.get(field)
        if allow_unknown and value == "unknown":
            return
        if isinstance(value, date):
            return
        if not isinstance(value, str) or not DATE_RE.fullmatch(value):
            self.add("error", "date", document.relative, f"{field} must use YYYY-MM-DD")

    def discover(self) -> None:
        for document in self.documents.values():
            parts = Path(document.relative).parts
            if len(parts) == 3 and parts[0] == "sources" and parts[2] == "_source.md":
                source_id = self.validate_id(document, "source_id", parts[1])
                if source_id:
                    self.register(self.sources, source_id, document, "source")
            elif len(parts) == 4 and parts[0] == "sources" and parts[2] == "items":
                item_id = self.validate_id(document, "item_id", Path(parts[3]).stem)
                if item_id:
                    self.register(self.items, item_id, document, "item")
            elif len(parts) == 4 and parts[0] == "sources" and parts[2] == "intents":
                intent_id = self.validate_id(document, "intent_id", Path(parts[3]).stem)
                if intent_id:
                    self.register(self.intents, intent_id, document, "intent")
            elif len(parts) == 3 and parts[0] == "groups" and parts[2] == "_index.md":
                group_id = self.validate_id(document, "group_id", parts[1])
                if group_id:
                    self.register(self.groups, group_id, document, "group")

    def register(
        self,
        registry: dict[str, Document],
        identifier: str,
        document: Document,
        kind: str,
    ) -> None:
        if identifier in registry:
            self.add(
                "error",
                "id.duplicate",
                document.relative,
                f"duplicate {kind} ID {identifier!r}",
            )
        else:
            registry[identifier] = document

    def validate_collection(self) -> str | None:
        document = self.documents.get((self.root / "_index.md").resolve())
        if document is None:
            return None
        self.required(document, {"title", "collection_id", "last_updated", "model"})
        self.validate_date(document, "last_updated")
        return self.validate_id(document, "collection_id")

    def validate_sources(self) -> None:
        for source_id, document in self.sources.items():
            self.required(
                document,
                {
                    "source_id",
                    "title",
                    "source_type",
                    "creator",
                    "original_source",
                    "local_material",
                    "captured",
                    "groups",
                    "coverage",
                    "model",
                },
            )
            self.validate_date(document, "captured", allow_unknown=True)
            if document.metadata.get("coverage") not in {
                "complete",
                "partial",
                "selective",
            }:
                self.add(
                    "error",
                    "source.coverage",
                    document.relative,
                    "coverage must be complete, partial, or selective",
                )
            for group_id in self.validate_string_list(document, "groups"):
                if group_id not in self.groups:
                    self.add(
                        "error",
                        "source.group",
                        document.relative,
                        f"unknown group {group_id!r}",
                    )
            source_root = self.root / "sources" / source_id
            for required in (
                source_root / "exclusions.md",
                source_root / "items",
                source_root / "intents",
            ):
                if not required.exists():
                    self.add(
                        "error",
                        "layout.source",
                        document.relative,
                        f"missing {required.relative_to(self.root).as_posix()}",
                    )
            exclusions = self.documents.get((source_root / "exclusions.md").resolve())
            if exclusions:
                self.required(exclusions, {"source_id", "last_updated", "model"})
                self.validate_id(exclusions, "source_id", source_id)
                self.validate_date(exclusions, "last_updated")
                table_rows = self.table_rows(exclusions.body, "Exclusions")
                has_marker = bool(
                    re.search(r"(?m)^None identified\.$", exclusions.body)
                )
                if bool(table_rows) == has_marker:
                    self.add(
                        "error",
                        "exclusions.empty",
                        exclusions.relative,
                        "use `None identified.` only when the exclusions table is empty",
                    )

    def validate_groups(self) -> None:
        for group_id, document in self.groups.items():
            self.required(
                document,
                {
                    "group_id",
                    "title",
                    "purpose",
                    "source_ids",
                    "extraction_depth",
                    "reconstruction_mode",
                    "default_followup_priority",
                    "model",
                },
            )
            for source_id in self.validate_string_list(document, "source_ids"):
                if source_id not in self.sources:
                    self.add(
                        "error",
                        "group.source",
                        document.relative,
                        f"unknown source {source_id!r}",
                    )
            self.enum(document, "extraction_depth", EXTRACTION_DEPTHS)
            self.enum(document, "reconstruction_mode", RECONSTRUCTION_MODES)
            self.enum(document, "default_followup_priority", PRIORITIES)
            reconstruction = self.documents.get(
                (self.root / "groups" / group_id / "reconstruction.md").resolve()
            )
            if reconstruction is None:
                self.add(
                    "error",
                    "layout.group",
                    document.relative,
                    "missing group reconstruction.md",
                )
            else:
                self.validate_reconstruction(reconstruction, group_id)

    def validate_items(self) -> None:
        for item_id, document in self.items.items():
            self.required(
                document,
                {
                    "item_id",
                    "title",
                    "item_type",
                    "source_id",
                    "source_locator",
                    "locator_precision",
                    "presentation",
                    "groups",
                    "external_references",
                    "model",
                },
            )
            source_id = document.metadata.get("source_id")
            path_source_id = Path(document.relative).parts[1]
            if source_id != path_source_id or source_id not in self.sources:
                self.add(
                    "error",
                    "item.source",
                    document.relative,
                    "source_id must match an existing source and the item path",
                )
            self.enum(document, "item_type", ITEM_TYPES)
            self.enum(document, "locator_precision", LOCATOR_PRECISIONS)
            self.enum(document, "presentation", PRESENTATIONS)
            for group_id in self.validate_string_list(document, "groups"):
                if group_id not in self.groups:
                    self.add(
                        "error",
                        "item.group",
                        document.relative,
                        f"unknown group {group_id!r}",
                    )
            self.validate_string_list(document, "external_references", allow_empty=True)

    def validate_intents(self) -> None:
        for document in self.intents.values():
            self.required(
                document,
                {
                    "intent_id",
                    "title",
                    "source_id",
                    "source_locator",
                    "locator_precision",
                    "intent_basis",
                    "groups",
                    "items",
                    "model",
                },
            )
            source_id = document.metadata.get("source_id")
            if (
                source_id != Path(document.relative).parts[1]
                or source_id not in self.sources
            ):
                self.add(
                    "error",
                    "intent.source",
                    document.relative,
                    "source_id must match an existing source and the intent path",
                )
            self.enum(document, "locator_precision", LOCATOR_PRECISIONS)
            self.enum(document, "intent_basis", {"stated", "inferred", "mixed"})
            for group_id in self.validate_string_list(document, "groups"):
                if group_id not in self.groups:
                    self.add(
                        "error",
                        "intent.group",
                        document.relative,
                        f"unknown group {group_id!r}",
                    )
            for item_path in self.validate_string_list(document, "items"):
                candidate = (document.path.parent / item_path).resolve()
                if (
                    candidate not in self.documents
                    or candidate.parent.parent != document.path.parent.parent
                ):
                    self.add(
                        "error",
                        "intent.item",
                        document.relative,
                        f"item path must resolve inside the same source: {item_path}",
                    )

    def enum(self, document: Document, field: str, allowed: set[str]) -> None:
        if document.metadata.get(field) not in allowed:
            self.add(
                "error",
                "metadata.enum",
                document.relative,
                f"{field} must be one of {', '.join(sorted(allowed))}",
            )

    def validate_reconstruction(self, document: Document, group_id: str | None) -> None:
        required = {"title", "reconstruction_scope", "last_updated", "model"}
        if group_id is not None:
            required.add("group_id")
        self.required(document, required)
        self.validate_date(document, "last_updated")
        expected_scope = "group" if group_id else "collection"
        if document.metadata.get("reconstruction_scope") != expected_scope:
            self.add(
                "error",
                "reconstruction.scope",
                document.relative,
                f"reconstruction_scope must be {expected_scope!r}",
            )
        if group_id is None:
            if "group_id" in document.metadata:
                self.add(
                    "error",
                    "reconstruction.group",
                    document.relative,
                    "collection reconstruction must omit group_id",
                )
        else:
            self.validate_id(document, "group_id", group_id)

    def table_rows(self, body: str, heading: str) -> list[list[str]]:
        lines = body.splitlines()
        matches = [
            index
            for index, line in enumerate(lines)
            if line.lstrip("# ").strip() == heading and line.strip().startswith("#")
        ]
        if not matches:
            return []
        start = matches[-1]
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

    def validate_followups(self, collection_id: str | None) -> None:
        document = self.documents.get((self.root / "research-followups.md").resolve())
        if document is None:
            return
        self.required(document, {"title", "collection_id", "last_updated", "model"})
        self.validate_date(document, "last_updated")
        if collection_id and document.metadata.get("collection_id") != collection_id:
            self.add(
                "error",
                "followup.collection",
                document.relative,
                "collection_id must match the collection index",
            )
        rows = self.table_rows(document.body, "Research follow-ups")
        for cells in rows:
            if len(cells) != 8:
                self.add(
                    "error",
                    "followup.columns",
                    document.relative,
                    "every follow-up row must have eight columns",
                )
                continue
            identifier, _, item_cell, locator, _, question, group_id, priority = cells
            if not FOLLOWUP_ID_RE.fullmatch(identifier):
                self.add(
                    "error",
                    "followup.id",
                    document.relative,
                    f"invalid follow-up ID {identifier!r}",
                )
                continue
            if identifier in self.followups:
                self.add(
                    "error",
                    "followup.id",
                    document.relative,
                    f"duplicate follow-up ID {identifier!r}",
                )
                continue
            link = LINK_RE.search(item_cell)
            if link is None:
                self.add(
                    "error",
                    "followup.item",
                    document.relative,
                    f"{identifier} must link one item",
                )
                continue
            target = (
                document.path.parent / unquote(urlparse(link.group(1)).path)
            ).resolve()
            item = self.documents.get(target)
            if item is None or "item_id" not in item.metadata:
                self.add(
                    "error",
                    "followup.item",
                    document.relative,
                    f"{identifier} links an unknown item",
                )
                continue
            if locator != str(item.metadata.get("source_locator", "")):
                self.add(
                    "error",
                    "followup.locator",
                    document.relative,
                    f"{identifier} source location differs from its item",
                )
            if (
                group_id not in item.metadata.get("groups", [])
                or group_id not in self.groups
            ):
                self.add(
                    "error",
                    "followup.group",
                    document.relative,
                    f"{identifier} has an invalid group",
                )
            if priority not in PRIORITIES:
                self.add(
                    "error",
                    "followup.priority",
                    document.relative,
                    f"{identifier} has an invalid priority",
                )
            if not question:
                self.add(
                    "error",
                    "followup.question",
                    document.relative,
                    f"{identifier} needs a research question",
                )
            if identifier not in item.metadata.get("external_references", []):
                self.add(
                    "error",
                    "followup.backlink",
                    document.relative,
                    f"{identifier} is not declared by its item",
                )
            self.followups[identifier] = {"item": item.relative}
        for item in self.items.values():
            for identifier in item.metadata.get("external_references", []):
                if identifier not in self.followups:
                    self.add(
                        "error",
                        "followup.missing",
                        item.relative,
                        f"declared follow-up {identifier!r} has no ledger row",
                    )

    def run(self) -> dict:
        for required in (
            "_index.md",
            "reconstruction.md",
            "research-followups.md",
            "sources",
            "groups",
        ):
            if not (self.root / required).exists():
                self.add(
                    "error",
                    "layout.root",
                    required,
                    "required root artifact is missing",
                )
        self.load_documents()
        self.discover()
        collection_id = self.validate_collection()
        self.validate_sources()
        self.validate_groups()
        self.validate_items()
        self.validate_intents()
        root_reconstruction = self.documents.get(
            (self.root / "reconstruction.md").resolve()
        )
        if root_reconstruction:
            self.validate_reconstruction(root_reconstruction, None)
        self.validate_followups(collection_id)
        self.issues.sort(
            key=lambda issue: (issue.path, issue.severity, issue.code, issue.message)
        )
        return {
            "issues": [asdict(issue) for issue in self.issues],
            "summary": {
                "documents": len(self.documents),
                "sources": len(self.sources),
                "groups": len(self.groups),
                "items": len(self.items),
                "intents": len(self.intents),
                "followups": len(self.followups),
            },
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge-root", type=Path, required=True)
    parser.add_argument("--warnings-as-errors", action="store_true")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if yaml is None:
        print("ERROR: PyYAML is required", file=sys.stderr)
        return 2
    root = args.knowledge_root.resolve()
    if not root.is_dir():
        print(f"ERROR: knowledge root is not a directory: {root}", file=sys.stderr)
        return 2
    result = Validator(root).run()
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
