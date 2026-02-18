"""Zero-checkout git operations using git grep and git show.

This module provides the GitLens class which enables searching and reading
files from any git tag/branch without performing a checkout. This is the
core innovation of the Knowledge Hub - treating .git as a queryable database.

Example:
    >>> lens = GitLens("/path/to/my-repo")
    >>> matches = lens.search("v1.0.0", "data-testid", "src/")
    >>> content = lens.read_file("v1.0.0", "src/App.tsx")
"""

__all__ = [
    "GitLens",
    "GitLensError",
    "SearchMatch",
]

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .constants import GIT_COMMAND_TIMEOUT, MAX_SEARCH_RESULTS


@dataclass
class SearchMatch:
    """A single search result from git grep."""

    file: str
    line: int
    content: str


class GitLensError(Exception):
    """Base exception for GitLens operations."""

    pass


class GitLens:
    """Search and read git repos without checkout.

    This class wraps git commands to provide read-only access to any version
    of a repository without modifying the working directory.

    Attributes:
        repo_path: Path to the git repository.
    """

    # Allowed git commands (read-only operations only)
    ALLOWED_COMMANDS = {"grep", "show", "ls-tree", "cat-file", "tag", "log"}

    def __init__(self, repo_path: str | Path):
        """Initialize GitLens for a repository.

        Args:
            repo_path: Path to the git repository (must contain .git directory).

        Raises:
            GitLensError: If the path is not a valid git repository.
        """
        self.repo_path = Path(repo_path)
        if not (self.repo_path / ".git").exists() and not (self.repo_path / "HEAD").exists():
            raise GitLensError(f"Not a git repository: {repo_path}")

    def _validate_input(self, value: str, field_name: str) -> str:
        """Validate input to prevent command injection.

        Args:
            value: The input value to validate.
            field_name: Name of the field (for error messages).

        Returns:
            The validated value.

        Raises:
            GitLensError: If the value contains dangerous characters.
        """
        # Reject shell metacharacters
        dangerous_chars = [";", "&", "|", "$", "`", "(", ")", "{", "}", "<", ">", "\n", "\r"]
        for char in dangerous_chars:
            if char in value:
                raise GitLensError(f"Invalid {field_name}: contains '{char}'")
        return value

    def _run(self, args: List[str]) -> str:
        """Run a git command safely.

        Args:
            args: Git command arguments (without 'git' prefix).

        Returns:
            Command stdout as string.

        Raises:
            GitLensError: If command fails (except for grep with no matches).
        """
        if not args:
            raise GitLensError("No command specified")

        # Validate command is allowed
        cmd = args[0]
        if cmd not in self.ALLOWED_COMMANDS:
            raise GitLensError(f"Command not allowed: {cmd}")

        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=True,
                timeout=GIT_COMMAND_TIMEOUT,
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            # grep returns exit code 1 when no matches found
            if cmd == "grep" and e.returncode == 1:
                return ""
            raise GitLensError(f"Git command failed: {e.stderr}")
        except subprocess.TimeoutExpired:
            raise GitLensError("Command timed out")

    def search(
        self,
        version_tag: str,
        pattern: str,
        path_filter: str = ".",
        ignore_case: bool = False,
        max_results: int = MAX_SEARCH_RESULTS,
    ) -> List[SearchMatch]:
        """Search code at a specific version using git grep.

        This searches the repository at a specific tag/branch without
        performing a checkout. The working directory is never modified.

        Security note: The pattern parameter is passed directly to git grep.
        This is safe because:
        1. We use subprocess with shell=False (argument list, not string)
        2. Git grep interprets the pattern as a regex, not a shell command
        3. Git's internal argument parsing prevents shell injection

        Args:
            version_tag: Git tag or branch to search (e.g., "v2.15.0").
            pattern: Regex pattern to search for (passed safely to git grep).
            path_filter: Path within repo to search (e.g., "frontend/src/").
            ignore_case: Whether to ignore case in search.
            max_results: Maximum number of results to return.

        Returns:
            List of SearchMatch objects with file, line, and content.

        Example:
            >>> matches = lens.search("v2.15.0", "data-testid.*project")
            >>> for m in matches:
            ...     print(f"{m.file}:{m.line}: {m.content}")
        """
        # Validate inputs
        version_tag = self._validate_input(version_tag, "version_tag")
        path_filter = self._validate_input(path_filter, "path_filter")

        args = ["grep", "-n", "-I"]  # -n for line numbers, -I skip binary
        if ignore_case:
            args.append("-i")
        args.extend([pattern, version_tag, "--", path_filter])

        output = self._run(args)
        if not output:
            return []

        results = []
        for line in output.splitlines():
            # Format: <tag>:<path>:<line>:<content>
            parts = line.split(":", 3)
            if len(parts) >= 4:
                try:
                    results.append(
                        SearchMatch(
                            file=parts[1],
                            line=int(parts[2]),
                            content=parts[3].strip(),
                        )
                    )
                except ValueError:
                    continue  # Skip malformed lines

                if len(results) >= max_results:
                    break

        return results

    def read_file(self, version_tag: str, file_path: str) -> str:
        """Read entire file at a specific version using git show.

        This reads a file from any tag/branch without checkout.

        Args:
            version_tag: Git tag or branch (e.g., "v2.15.0").
            file_path: Path to file within repository.

        Returns:
            File content as string.

        Raises:
            GitLensError: If file doesn't exist at that version.

        Example:
            >>> content = lens.read_file("v2.15.0", "frontend/src/App.tsx")
        """
        version_tag = self._validate_input(version_tag, "version_tag")
        file_path = self._validate_input(file_path, "file_path")

        return self._run(["show", f"{version_tag}:{file_path}"])

    def read_lines(
        self,
        version_tag: str,
        file_path: str,
        start: int,
        end: int,
    ) -> str:
        """Read specific line range from a file.

        Args:
            version_tag: Git tag or branch.
            file_path: Path to file within repository.
            start: Start line (1-based, inclusive).
            end: End line (1-based, inclusive).

        Returns:
            Content of specified lines.
        """
        content = self.read_file(version_tag, file_path)
        lines = content.splitlines()
        # Convert to 0-based indexing
        return "\n".join(lines[max(0, start - 1) : end])

    def list_files(self, version_tag: str, path: str = "") -> List[str]:
        """List files at a path in a specific version.

        Args:
            version_tag: Git tag or branch.
            path: Directory path within repository (empty for root).

        Returns:
            List of file paths.
        """
        version_tag = self._validate_input(version_tag, "version_tag")
        if path:
            path = self._validate_input(path, "path")

        args = ["ls-tree", "-r", "--name-only", version_tag]
        if path:
            args.append(path)

        output = self._run(args)
        return output.splitlines() if output else []

    def file_exists(self, version_tag: str, file_path: str) -> bool:
        """Check if a file exists at a specific version.

        Args:
            version_tag: Git tag or branch.
            file_path: Path to file within repository.

        Returns:
            True if file exists, False otherwise.
        """
        version_tag = self._validate_input(version_tag, "version_tag")
        file_path = self._validate_input(file_path, "file_path")

        try:
            self._run(["cat-file", "-e", f"{version_tag}:{file_path}"])
            return True
        except GitLensError:
            return False

    def list_tags(self, pattern: str = "*") -> List[str]:
        """List tags matching a pattern.

        Args:
            pattern: Glob pattern for tags (e.g., "v2.*").

        Returns:
            List of matching tag names.
        """
        pattern = self._validate_input(pattern, "pattern")
        output = self._run(["tag", "-l", pattern])
        return output.splitlines() if output else []

    def analyze_selector(self, content: str) -> dict:
        """Analyze if a selector is static or dynamic.

        Used to detect template-based selectors that need runtime values.

        Args:
            content: The selector content from source code.

        Returns:
            Dict with 'type' ('static' or 'dynamic') and optional 'hint'.
        """
        # Check for template literals or string interpolation
        if "${" in content or "{`" in content or "{{" in content:
            # Try to extract the pattern
            pattern_match = re.search(r'data-testid[=\{][`"\']?([^`"\'}>]+)', content)
            if pattern_match:
                template = pattern_match.group(1)
                return {
                    "type": "dynamic",
                    "template": template,
                    "hint": f"Selector is constructed dynamically. Pattern: {template}",
                }
            return {
                "type": "dynamic",
                "hint": "Selector uses template/interpolation",
            }
        return {"type": "static"}
