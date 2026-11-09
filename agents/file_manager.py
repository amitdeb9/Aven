#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     FILE MANAGER — Voice-Controlled File Operations          ║
║     Create, read, edit, move, delete, search files           ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import shutil
import logging
import subprocess
import mimetypes
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, List, Dict, Tuple
from pathlib import Path

logger = logging.getLogger("jarvis")

try:
    from llm_provider import get_llm
except ImportError:
    import sys
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from llm_provider import get_llm


@dataclass
class FileInfo:
    name: str
    path: str
    size: int
    is_dir: bool
    modified: str
    file_type: str

    @property
    def human_size(self) -> str:
        for unit in ["B", "KB", "MB", "GB"]:
            if self.size < 1024:
                return f"{self.size:.1f} {unit}"
            self.size /= 1024
        return f"{self.size:.1f} TB"


@dataclass
class FileOpResult:
    success: bool
    operation: str
    path: str
    message: str
    content: str = ""


class FileManager:
    """
    Voice-controlled file operations with safety checks.
    All paths are resolved relative to the home directory by default.
    """

    SAFE_ROOTS = [
        os.path.expanduser("~"),
        "/tmp",
    ]

    # Directories that should NEVER be modified
    PROTECTED_DIRS = [
        "/System", "/usr", "/bin", "/sbin", "/etc",
        "/Library", "/private", "/var",
    ]

    # Max file size to read/display (10MB)
    MAX_READ_SIZE = 10 * 1024 * 1024

    # Max lines to read aloud
    MAX_VOICE_LINES = 20

    def __init__(self, api_key: str = "", base_dir: str = None):
        self._base_dir = base_dir or os.path.expanduser("~")
        self._api_key = api_key
        self._llm = get_llm()

    # ── Safety & Smart Path Resolution ────────────────────────

    FOLDER_ALIASES = {
        "desktop": "~/Desktop",
        "the desktop": "~/Desktop",
        "my desktop": "~/Desktop",
        "downloads": "~/Downloads",
        "the downloads": "~/Downloads",
        "my downloads": "~/Downloads",
        "documents": "~/Documents",
        "the documents": "~/Documents",
        "my documents": "~/Documents",
        "home": "~",
        "home directory": "~",
        "project": ".",
        "current": ".",
        "current directory": ".",
        "current folder": ".",
        "here": ".",
    }

    @classmethod
    def normalize_spoken_filename(cls, raw: str) -> str:
        """Convert spoken file names ('notes dot txt on desktop') into clean paths."""
        s = raw.strip().strip("'\"")
        # Convert spoken extensions: "notes dot txt" -> "notes.txt"
        s = re.sub(r'\s+dot\s+(py|txt|md|json|js|ts|html|css|sh|csv|yaml|yml|log)\b', r'.\1', s, flags=re.IGNORECASE)
        # Check for trailing location ("on desktop", "in downloads", "in documents")
        loc_m = re.search(r'\s+(?:on|in|inside|at|from)\s+(?:the\s+|my\s+)?(desktop|downloads|documents|home|project|current\s+directory|current\s+folder)$', s, flags=re.IGNORECASE)
        folder_prefix = ""
        if loc_m:
            loc_key = loc_m.group(1).lower()
            folder_prefix = os.path.expanduser(cls.FOLDER_ALIASES.get(loc_key, "~"))
            s = s[:loc_m.start()].strip()

        # Strip conversational prefixes ("a file called", "file named", "the file", etc.)
        s = re.sub(
            r'^(?:a\s+|an\s+|the\s+)?(?:new\s+)?(?:file|folder|directory|document)\s+(?:called|named|with\s+name)?\s*',
            '', s, flags=re.IGNORECASE
        ).strip()
        s = re.sub(r'^(?:called|named)\s+', '', s, flags=re.IGNORECASE).strip()

        if s.lower() in cls.FOLDER_ALIASES:
            return os.path.expanduser(cls.FOLDER_ALIASES[s.lower()])

        if folder_prefix and s and not os.path.isabs(s):
            return os.path.join(folder_prefix, s)
        return s

    def _resolve_path(self, path: str) -> str:
        """Resolve path, expanding spoken folder aliases, ~, and relative paths."""
        path = self.normalize_spoken_filename(path)
        if not path or path == ".":
            return os.path.realpath(os.getcwd())
        if path.lower() in self.FOLDER_ALIASES:
            path = self.FOLDER_ALIASES[path.lower()]
        if path.startswith("~"):
            path = os.path.expanduser(path)
        elif not os.path.isabs(path):
            # Default relative file paths to current working directory if inside project, else base_dir
            cwd = os.getcwd()
            cand_cwd = os.path.join(cwd, path)
            cand_base = os.path.join(self._base_dir, path)
            if os.path.exists(cand_cwd):
                path = cand_cwd
            elif os.path.exists(cand_base):
                path = cand_base
            else:
                path = cand_cwd
        return os.path.realpath(path)

    def _is_safe_path(self, path: str) -> bool:
        """Check if path is within safe boundaries."""
        resolved = self._resolve_path(path)
        if resolved.startswith("/private/tmp") or resolved.startswith("/tmp"):
            return True
        # Block protected directories
        for protected in self.PROTECTED_DIRS:
            if resolved.startswith(protected):
                return False
        return True

    def _classify_risk(self, operation: str, path: str) -> str:
        """Classify file operation risk."""
        resolved = self._resolve_path(path)

        if operation in ("delete", "delete_dir"):
            if any(resolved.startswith(p) for p in self.PROTECTED_DIRS):
                return "red"
            return "red"  # All deletes are high risk

        if operation in ("move", "rename"):
            return "yellow"

        if operation in ("create", "write", "append"):
            if os.path.exists(resolved):
                return "yellow"  # Overwriting existing file
            return "green"

        if operation in ("read", "list", "search", "info"):
            return "green"

        return "yellow"

    # ── File Operations ───────────────────────────────────────

    def create_file(self, path: str, content: str = "") -> FileOpResult:
        """Create a new file with optional content."""
        resolved = self._resolve_path(path)

        if not self._is_safe_path(resolved):
            return FileOpResult(False, "create", resolved, "Path is in a protected directory")

        try:
            os.makedirs(os.path.dirname(resolved), exist_ok=True)
            with open(resolved, "w", encoding="utf-8") as f:
                f.write(content)
            logger.info(f"📄 Created: {resolved}")
            return FileOpResult(True, "create", resolved, f"Created {os.path.basename(resolved)}")
        except Exception as e:
            return FileOpResult(False, "create", resolved, str(e))

    def read_file(self, path: str) -> FileOpResult:
        """Read file contents."""
        resolved = self._resolve_path(path)

        if not os.path.exists(resolved):
            return FileOpResult(False, "read", resolved, "File not found")

        if os.path.getsize(resolved) > self.MAX_READ_SIZE:
            return FileOpResult(False, "read", resolved, "File is too large to read")

        try:
            mime = mimetypes.guess_type(resolved)[0] or ""
            if mime.startswith("image/") or mime.startswith("video/") or mime.startswith("audio/"):
                return FileOpResult(True, "read", resolved,
                                    f"This is a {mime} file, can't read it as text",
                                    content=f"[Binary: {mime}]")

            with open(resolved, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

            logger.info(f"📖 Read: {resolved} ({len(content)} chars)")
            return FileOpResult(True, "read", resolved,
                                f"Read {os.path.basename(resolved)}: {len(content)} characters",
                                content=content)
        except Exception as e:
            return FileOpResult(False, "read", resolved, str(e))

    def append_file(self, path: str, content: str) -> FileOpResult:
        """Append content to a file."""
        resolved = self._resolve_path(path)

        if not self._is_safe_path(resolved):
            return FileOpResult(False, "append", resolved, "Protected path")

        try:
            with open(resolved, "a", encoding="utf-8") as f:
                f.write(content)
            return FileOpResult(True, "append", resolved, f"Appended to {os.path.basename(resolved)}")
        except Exception as e:
            return FileOpResult(False, "append", resolved, str(e))

    def delete_file(self, path: str) -> FileOpResult:
        """Delete a file."""
        resolved = self._resolve_path(path)

        if not self._is_safe_path(resolved):
            return FileOpResult(False, "delete", resolved, "Cannot delete files in protected directories")

        if not os.path.exists(resolved):
            return FileOpResult(False, "delete", resolved, "File not found")

        try:
            if os.path.isdir(resolved):
                shutil.rmtree(resolved)
                logger.info(f"🗑️  Deleted directory: {resolved}")
            else:
                os.remove(resolved)
                logger.info(f"🗑️  Deleted: {resolved}")
            return FileOpResult(True, "delete", resolved, f"Deleted {os.path.basename(resolved)}")
        except Exception as e:
            return FileOpResult(False, "delete", resolved, str(e))

    def move_file(self, src: str, dst: str) -> FileOpResult:
        """Move/rename a file or directory."""
        src_resolved = self._resolve_path(src)
        dst_resolved = self._resolve_path(dst)

        if not self._is_safe_path(src_resolved) or not self._is_safe_path(dst_resolved):
            return FileOpResult(False, "move", src_resolved, "Protected path")

        if not os.path.exists(src_resolved):
            return FileOpResult(False, "move", src_resolved, "Source not found")

        try:
            shutil.move(src_resolved, dst_resolved)
            logger.info(f"📦 Moved: {src_resolved} → {dst_resolved}")
            return FileOpResult(True, "move", dst_resolved,
                                f"Moved {os.path.basename(src_resolved)} to {os.path.basename(dst_resolved)}")
        except Exception as e:
            return FileOpResult(False, "move", src_resolved, str(e))

    def copy_file(self, src: str, dst: str) -> FileOpResult:
        """Copy a file or directory."""
        src_resolved = self._resolve_path(src)
        dst_resolved = self._resolve_path(dst)

        if not os.path.exists(src_resolved):
            return FileOpResult(False, "copy", src_resolved, "Source not found")

        try:
            if os.path.isdir(src_resolved):
                shutil.copytree(src_resolved, dst_resolved)
            else:
                os.makedirs(os.path.dirname(dst_resolved), exist_ok=True)
                shutil.copy2(src_resolved, dst_resolved)
            logger.info(f"📋 Copied: {src_resolved} → {dst_resolved}")
            return FileOpResult(True, "copy", dst_resolved,
                                f"Copied {os.path.basename(src_resolved)}")
        except Exception as e:
            return FileOpResult(False, "copy", src_resolved, str(e))

    def list_dir(self, path: str = ".", show_hidden: bool = False) -> FileOpResult:
        """List directory contents."""
        resolved = self._resolve_path(path)

        if not os.path.isdir(resolved):
            return FileOpResult(False, "list", resolved, "Not a directory")

        try:
            entries = sorted(os.listdir(resolved))
            if not show_hidden:
                entries = [e for e in entries if not e.startswith(".")]

            items = []
            for name in entries[:50]:  # Limit to 50 items
                full = os.path.join(resolved, name)
                is_dir = os.path.isdir(full)
                size = os.path.getsize(full) if not is_dir else 0
                icon = "📁" if is_dir else "📄"
                items.append(f"{icon} {name}")

            content = "\n".join(items)
            count = len(entries)
            msg = f"{count} items in {os.path.basename(resolved) or resolved}"
            if count > 50:
                msg += f" (showing first 50)"

            return FileOpResult(True, "list", resolved, msg, content=content)
        except Exception as e:
            return FileOpResult(False, "list", resolved, str(e))

    def search_files(self, pattern: str, path: str = ".", max_results: int = 20) -> FileOpResult:
        """Search for files by name pattern using Spotlight (mdfind) first, then find."""
        clean_pat = self.normalize_spoken_filename(pattern)
        clean_pat = re.sub(r'^(?:find|search|look\s+for)\s+(?:file|files)?\s*', '', clean_pat, flags=re.IGNORECASE).strip()
        resolved = self._resolve_path(path)

        try:
            files = []
            # 1. Fast macOS Spotlight search (<0.04s)
            try:
                md_cmd = ["mdfind", "-onlyin", resolved, f"kMDItemFSName == '*{clean_pat}*'cd"]
                md_res = subprocess.run(md_cmd, capture_output=True, text=True, timeout=2.0)
                if md_res.returncode == 0 and md_res.stdout.strip():
                    files = [f.strip() for f in md_res.stdout.strip().split("\n")
                             if f.strip() and "/." not in f][:max_results]
            except Exception:
                pass

            # 2. Fallback to find if Spotlight didn't return matches
            if not files:
                cmd = ["find", resolved, "-maxdepth", "4", "-iname", f"*{clean_pat}*",
                       "-not", "-path", "*/.*"]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=4.0)
                files = [f.strip() for f in result.stdout.strip().split("\n") if f.strip()][:max_results]

            if not files:
                return FileOpResult(True, "search", resolved,
                                    f"No files found matching '{clean_pat}'")

            content = "\n".join(f"📄 {os.path.relpath(f, resolved)}" for f in files)
            return FileOpResult(True, "search", resolved,
                                f"Found {len(files)} file{'s' if len(files) != 1 else ''} matching '{clean_pat}'",
                                content=content)
        except Exception as e:
            return FileOpResult(False, "search", resolved, str(e))

    def file_info(self, path: str) -> FileOpResult:
        """Get detailed info about a file."""
        resolved = self._resolve_path(path)

        if not os.path.exists(resolved):
            return FileOpResult(False, "info", resolved, "File not found")

        try:
            stat = os.stat(resolved)
            is_dir = os.path.isdir(resolved)
            mime = mimetypes.guess_type(resolved)[0] or "unknown"

            info = FileInfo(
                name=os.path.basename(resolved),
                path=resolved,
                size=stat.st_size,
                is_dir=is_dir,
                modified=datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                file_type="directory" if is_dir else mime,
            )

            content = (
                f"Name: {info.name}\n"
                f"Path: {info.path}\n"
                f"Type: {info.file_type}\n"
                f"Size: {info.human_size}\n"
                f"Modified: {info.modified}"
            )

            return FileOpResult(True, "info", resolved, content, content=content)
        except Exception as e:
            return FileOpResult(False, "info", resolved, str(e))

    # ── AI-Powered File Content Generation ────────────────────

    def generate_content(self, description: str, filename: str) -> FileOpResult:
        """Use AI to generate file content based on a description, or create directly offline."""
        if not self._llm or not self._llm.is_available:
            default_body = "" if description in ("", "empty file") else f"{description}\n"
            return self.create_file(filename, default_body)

        try:
            ext = os.path.splitext(filename)[1].lower()
            system_prompt = "Generate only the raw content for the requested file. Do not include markdown code block formatting or explanations unless asked."
            prompt = (
                f"Generate the content for a file named '{filename}'.\n"
                f"Description: {description}\n"
                f"File extension: {ext}\n\n"
                f"Return ONLY the file content."
            )
            content = self._llm.generate(prompt=prompt, system_prompt=system_prompt, max_tokens=1000)
            if not content:
                return FileOpResult(False, "generate", filename, "AI returned empty content")

            # Strip markdown code fences if present
            content = re.sub(r'^```\w*\n?', '', content)
            content = re.sub(r'\n?```$', '', content)

            return self.create_file(filename, content)
        except Exception as e:
            return FileOpResult(False, "generate", filename, str(e))

    # ── Voice-Friendly Summaries ──────────────────────────────

    def summarize_for_voice(self, result: FileOpResult) -> str:
        """Create a voice-friendly summary of a file operation."""
        if not result.success:
            return f"Sorry Boss, {result.operation} failed: {result.message}"

        if result.operation == "read":
            lines = result.content.split("\n")
            if len(lines) <= self.MAX_VOICE_LINES:
                return f"Here's the content of {os.path.basename(result.path)}: {result.content[:500]}"
            else:
                return (f"The file has {len(lines)} lines. "
                        f"First few lines: {' '.join(lines[:5])}")

        if result.operation == "list":
            return result.message

        if result.operation == "search":
            return result.message

        return f"Done, Boss. {result.message}"

