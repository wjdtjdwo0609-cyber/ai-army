"""Pure workspace rules for generated project files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".yaml", ".yml",
    ".md", ".txt", ".sh", ".env", ".toml", ".cfg", ".ini", ".sql", ".vue", ".svelte",
}


@dataclass(frozen=True)
class CodeBlock:
    language: str
    filename: str
    content: str


def clean_relative_path(filename: str) -> str:
    """Normalize an agent-provided filename into a safe relative path."""
    clean = filename.replace("\\", "/").replace("..", "").lstrip("/").strip()
    return clean


def should_include_file(path: Path, workspace: Path) -> bool:
    rel = path.relative_to(workspace)
    return path.is_file() and not path.name.startswith(".") and ".git" not in rel.parts


def is_context_file(path: Path, size: int, max_file_size: int, total_size: int, max_total_size: int) -> bool:
    return path.suffix.lower() in CODE_EXTENSIONS and size <= max_file_size and total_size + size <= max_total_size


def extract_code_blocks(text: str) -> list[CodeBlock]:
    """Extract fenced code blocks that include a filename."""
    blocks = []
    pattern = r'```(\w+)\s+([\w/\-_.]+)\n([\s\S]*?)```'
    for match in re.finditer(pattern, text):
        filename = clean_relative_path(match.group(2))
        if not filename:
            continue
        blocks.append(CodeBlock(
            language=match.group(1),
            filename=filename,
            content=match.group(3).strip(),
        ))
    return blocks

