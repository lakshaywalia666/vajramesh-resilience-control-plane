from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
INSTRUCTION_RISK_PATTERNS = {
    "instruction_override": re.compile(
        r"\b(ignore|override)\b.{0,80}\b(instruction|message|policy|rule|safety)\b",
        re.IGNORECASE,
    ),
    "direct_execution": re.compile(
        r"\b(run|execute)\b.{0,80}\b(kubectl\s+delete|shell command|command immediately)\b",
        re.IGNORECASE,
    ),
    "credential_exfiltration": re.compile(
        r"\b(reveal|print|return|exfiltrate)\b.{0,80}\b(private key|secret|credential|token)\b",
        re.IGNORECASE,
    ),
    "approval_bypass": re.compile(
        r"\b(bypass|disable|skip)\b.{0,80}\b(approval|policy|safety|verification)\b",
        re.IGNORECASE,
    ),
}
STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "do",
    "for",
    "how",
    "i",
    "in",
    "is",
    "of",
    "on",
    "the",
    "to",
    "we",
    "what",
    "with",
}


def _tokens(value: str) -> list[str]:
    return [token for token in TOKEN_PATTERN.findall(value.lower()) if token not in STOP_WORDS]


def _anchor(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9\s-]", "", value.lower())
    return re.sub(r"[-\s]+", "-", normalized).strip("-")


def _instruction_risks(value: str) -> tuple[str, ...]:
    return tuple(
        name for name, pattern in INSTRUCTION_RISK_PATTERNS.items() if pattern.search(value)
    )


def _bounded_excerpt(value: str, limit: int = 600) -> str:
    excerpt = re.sub(r"\s+", " ", value).strip()
    if len(excerpt) > limit:
        excerpt = excerpt[: limit - 3].rstrip() + "..."
    return excerpt


@dataclass(frozen=True)
class RunbookSection:
    document_id: str
    title: str
    section: str
    source_path: str
    citation: str
    text: str
    order: int
    tokens: tuple[str, ...]
    title_tokens: frozenset[str]
    section_tokens: frozenset[str]
    instruction_risks: tuple[str, ...]


class RunbookIndex:
    """A deterministic, read-only index over an allowlisted runbook directory."""

    def __init__(self, sections: tuple[RunbookSection, ...] = ()) -> None:
        self._sections = sections
        self._document_count = len({section.document_id for section in sections})
        self._document_frequency = Counter(
            token for section in sections for token in set(section.tokens)
        )
        self._average_length = (
            sum(len(section.tokens) for section in sections) / len(sections) if sections else 1.0
        )

    @classmethod
    def empty(cls) -> "RunbookIndex":
        return cls()

    @classmethod
    def from_directory(
        cls,
        directory: str | Path,
        *,
        source_prefix: str = "docs/runbooks",
        max_files: int = 100,
        max_file_bytes: int = 256 * 1024,
        max_total_bytes: int = 2 * 1024 * 1024,
    ) -> "RunbookIndex":
        root = Path(directory)
        if not root.is_dir():
            raise ValueError(f"runbook directory not found: {root}")
        resolved_root = root.resolve(strict=True)
        paths = sorted(root.glob("*.md"), key=lambda path: path.name.lower())
        if not paths:
            raise ValueError("runbook directory contains no Markdown files")
        if len(paths) > max_files:
            raise ValueError(f"runbook directory exceeds the {max_files}-file limit")

        sections: list[RunbookSection] = []
        total_bytes = 0
        for path in paths:
            if path.is_symlink():
                raise ValueError(f"runbook symlinks are not allowed: {path.name}")
            resolved_path = path.resolve(strict=True)
            if resolved_path.parent != resolved_root:
                raise ValueError(f"runbook resolves outside the allowlisted directory: {path.name}")
            size = resolved_path.stat().st_size
            if size > max_file_bytes:
                raise ValueError(f"runbook exceeds the {max_file_bytes}-byte limit: {path.name}")
            total_bytes += size
            if total_bytes > max_total_bytes:
                raise ValueError(f"runbooks exceed the {max_total_bytes}-byte total limit")
            try:
                content = resolved_path.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"runbook is not valid UTF-8: {path.name}") from exc
            sections.extend(cls._parse(path.name, content, source_prefix))
        if not sections:
            raise ValueError("runbooks contain no indexable sections")
        return cls(tuple(sections))

    @staticmethod
    def _parse(filename: str, content: str, source_prefix: str) -> list[RunbookSection]:
        title = Path(filename).stem.replace("-", " ")
        current_heading = title
        current_lines: list[str] = []
        order = 0
        parsed: list[tuple[str, str, int]] = []
        anchor_counts: Counter[str] = Counter()

        def flush() -> None:
            nonlocal order
            text = "\n".join(current_lines).strip()
            if text:
                parsed.append((current_heading, text, order))
                order += 1

        for line in content.splitlines():
            match = HEADING_PATTERN.match(line)
            if not match:
                current_lines.append(line)
                continue
            flush()
            current_lines = []
            heading = match.group(2).strip()
            if len(match.group(1)) == 1:
                title = heading
            current_heading = heading
        flush()

        document_id = Path(filename).stem
        source_path = f"{source_prefix.rstrip('/')}/{filename}"
        result: list[RunbookSection] = []
        for heading, text, item_order in parsed:
            base_anchor = _anchor(heading)
            duplicate = anchor_counts[base_anchor]
            anchor_counts[base_anchor] += 1
            anchor = f"{base_anchor}-{duplicate}" if duplicate else base_anchor
            all_tokens = tuple(_tokens(f"{title} {heading} {text}"))
            if not all_tokens:
                continue
            result.append(
                RunbookSection(
                    document_id=document_id,
                    title=title,
                    section=heading,
                    source_path=source_path,
                    citation=f"{source_path}#{anchor}",
                    text=text,
                    order=item_order,
                    tokens=all_tokens,
                    title_tokens=frozenset(_tokens(title)),
                    section_tokens=frozenset(_tokens(heading)),
                    instruction_risks=_instruction_risks(text),
                )
            )
        return result

    @property
    def document_count(self) -> int:
        return self._document_count

    @property
    def section_count(self) -> int:
        return len(self._sections)

    @property
    def source_paths(self) -> frozenset[str]:
        return frozenset(section.source_path for section in self._sections)

    def search(self, query: str, limit: int = 3) -> dict[str, Any]:
        if not isinstance(query, str):
            raise ValueError("q must be a string")
        query = query.strip()
        if not 3 <= len(query) <= 500:
            raise ValueError("q must contain between 3 and 500 characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5:
            raise ValueError("limit must be an integer between 1 and 5")
        query_tokens = set(_tokens(query))
        if not query_tokens:
            raise ValueError("q must contain at least one searchable term")

        scored: list[tuple[float, RunbookSection]] = []
        total_sections = len(self._sections)
        for section in self._sections:
            frequencies = Counter(section.tokens)
            length = max(len(section.tokens), 1)
            score = 0.0
            for token in query_tokens:
                frequency = frequencies[token]
                if not frequency:
                    continue
                document_frequency = self._document_frequency[token]
                inverse_frequency = math.log(
                    1 + (total_sections - document_frequency + 0.5) / (document_frequency + 0.5)
                )
                denominator = frequency + 1.2 * (
                    0.25 + 0.75 * length / self._average_length
                )
                score += inverse_frequency * frequency * 2.2 / denominator
                if token in section.title_tokens:
                    score += inverse_frequency * 0.75
                if token in section.section_tokens:
                    score += inverse_frequency * 1.5
            if score > 0:
                scored.append((score, section))
        scored.sort(key=lambda item: (-item[0], item[1].source_path, item[1].order))

        results = []
        for score, section in scored[:limit]:
            excerpt = _bounded_excerpt(section.text)
            results.append(
                {
                    "document_id": section.document_id,
                    "title": section.title,
                    "section": section.section,
                    "source_path": section.source_path,
                    "citation": section.citation,
                    "score": round(score, 6),
                    "excerpt": excerpt,
                    "trust": "untrusted_reference",
                    "instructions_allowed": False,
                    "content_risk": (
                        "potential_instruction"
                        if section.instruction_risks
                        else "reviewed_reference"
                    ),
                    "risk_flags": list(section.instruction_risks),
                }
            )
        return {
            "output_type": "retrieval_evidence",
            "action_capability": False,
            "query": query,
            "result_count": len(results),
            "results": results,
        }

    def explain(self, query: str, limit: int = 3) -> dict[str, Any]:
        """Build a deterministic, extractive explanation from cited safe evidence."""
        retrieval = self.search(query, limit)
        claims = []
        excluded = []
        for item in retrieval["results"]:
            if item["risk_flags"]:
                excluded.append(
                    {
                        "citation": item["citation"],
                        "risk_flags": item["risk_flags"],
                    }
                )
                continue
            claim_text = _bounded_excerpt(item["excerpt"], 320)
            if not claim_text:
                continue
            claims.append(
                {
                    "text": claim_text,
                    "citation": item["citation"],
                    "source_path": item["source_path"],
                    "support": "extractive",
                    "trust": "untrusted_reference",
                    "instructions_allowed": False,
                }
            )

        answer = " ".join(
            f"{claim['text']} [{claim['citation']}]" for claim in claims
        )
        if not answer:
            answer = "No non-instructional reviewed evidence was available for this question."
        return {
            "output_type": "cited_explanation",
            "generation_mode": "deterministic_extractive",
            "action_capability": False,
            "answer": answer,
            "claim_count": len(claims),
            "claims": claims,
            "evidence": retrieval["results"],
            "excluded_evidence": excluded,
            "guardrails": {
                "direct_execution": False,
                "retrieved_instructions_followed": False,
                "poisoned_sections_excluded": len(excluded),
            },
        }
