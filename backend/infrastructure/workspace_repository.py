"""Filesystem adapter for generated project workspaces."""

from __future__ import annotations

from pathlib import Path

from backend.domain.workspace import extract_code_blocks, is_context_file, should_include_file


class WorkspaceRepository:
    """Owns workspace paths and file IO for a session."""

    def __init__(self, project_dir: Path):
        self.project_dir = project_dir

    def workspace_for(self, session_id: str | None) -> Path:
        workspace = self.project_dir / "workspace" / (session_id or "default")
        workspace.mkdir(parents=True, exist_ok=True)
        return workspace

    def save_code_blocks(self, session_id: str | None, text: str) -> list[str]:
        saved = []
        workspace = self.workspace_for(session_id)
        workspace_root = workspace.resolve()
        for block in extract_code_blocks(text):
            path = (workspace / block.filename).resolve()
            if not str(path).startswith(str(workspace_root)):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(block.content, encoding="utf-8")
            saved.append(block.filename)
        return saved

    def build_files_summary(
        self,
        session_id: str | None,
        max_file_size: int = 8000,
        max_total_size: int = 40000,
    ) -> str:
        workspace = self.workspace_for(session_id)
        if not workspace.exists():
            return ""

        file_list = []
        file_contents = []
        total_size = 0

        for path in sorted(workspace.rglob("*")):
            if not should_include_file(path, workspace):
                continue
            rel = str(path.relative_to(workspace)).replace("\\", "/")
            size = path.stat().st_size
            file_list.append(f"  {rel} ({size}B)")
            if is_context_file(path, size, max_file_size, total_size, max_total_size):
                try:
                    content = path.read_text(encoding="utf-8")
                except Exception:
                    continue
                file_contents.append(f"--- {rel} ---\n{content}")
                total_size += size

        if not file_list:
            return ""

        result = "[현재 프로젝트 파일]\n" + "\n".join(file_list)
        if file_contents:
            result += "\n\n[파일 내용]\n" + "\n\n".join(file_contents)
        return result

    def read_file(self, session_id: str | None, filename: str) -> str:
        path = self.workspace_for(session_id) / filename
        if path.exists():
            return path.read_text(encoding="utf-8")
        return ""

