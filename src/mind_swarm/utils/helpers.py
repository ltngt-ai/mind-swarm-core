"""
General helper utilities for Mind-Swarm.

This module provides various utility functions for file operations,
directory tree generation, and hash calculations.
"""

import fnmatch
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def calculate_sha256(file_path: str | Path) -> str:
    """
    Calculate the SHA-256 hash of a file's content.

    Args:
        file_path: The path to the file (as a string or Path object).

    Returns:
        The hexadecimal representation of the SHA-256 hash.

    Raises:
        FileNotFoundError: If the file does not exist.
        IOError: If there is an error reading the file.
    """
    path = Path(file_path)
    sha256_hash = hashlib.sha256()

    try:
        with open(path, "rb") as f:
            # Read and update hash string content in chunks of 4K
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except FileNotFoundError as e:
        raise FileNotFoundError(f"File not found: {file_path}") from e
    except OSError as e:
        raise OSError(f"Error reading file {file_path}: {e}") from e


def save_json_to_file(data: dict[str, Any], output_path: str | Path) -> Path:
    """
    Save a dictionary as a JSON file with indentation.

    Args:
        data: The dictionary to save.
        output_path: The path to the output JSON file.

    Returns:
        The Path object of the saved file.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)  # Ensure output directory exists

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    logger.debug(f"Saved JSON to: {path}")
    return path


def load_json_from_file(file_path: str | Path) -> dict[str, Any]:
    """
    Load a JSON file into a dictionary.

    Args:
        file_path: The path to the JSON file.

    Returns:
        The loaded dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """
    path = Path(file_path)

    with open(path, encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    logger.debug(f"Loaded JSON from: {path}")
    return data


def _parse_gitignore(gitignore_path: str | Path) -> list[tuple[str, str]]:
    """
    Parse a .gitignore file.

    Returns:
        List of tuples: (pattern_string, base_directory_of_this_gitignore_file).
        These patterns are relative to the directory containing the .gitignore file.
    """
    patterns: list[tuple[str, str]] = []
    gitignore_path = Path(gitignore_path)

    if not gitignore_path.is_file():
        return patterns

    # The base directory for patterns in this .gitignore file
    pattern_base_dir = str(gitignore_path.parent)

    try:
        with open(gitignore_path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):  # Ignore empty lines and comments
                    patterns.append((line, pattern_base_dir))
    except OSError:
        # Fail silently if .gitignore is unreadable
        logger.warning(f"Could not read gitignore file: {gitignore_path}")

    return patterns


def _is_item_ignored(
    full_item_path: str,
    is_item_dir: bool,
    item_name: str,
    active_ignore_rules: list[tuple[str, str]],
) -> bool:
    """
    Check if an item should be ignored based on active ignore rules.

    Args:
        full_item_path: Full path to the item
        is_item_dir: Whether the item is a directory
        item_name: Name of the item
        active_ignore_rules: List of (pattern, base_dir) tuples

    Returns:
        True if item should be ignored
    """
    # Always ignore .git and .gitignore
    if item_name in [".git", ".gitignore"]:
        return True

    ignored_status = False

    for pattern_str_original, pattern_base_dir in active_ignore_rules:
        pattern_str = pattern_str_original
        is_negation = False

        if pattern_str.startswith("!"):
            is_negation = True
            pattern_str = pattern_str[1:]

        # Patterns ending with '/' are for directories only
        is_dir_only_pattern = pattern_str.endswith("/")
        if is_dir_only_pattern:
            pattern_str = pattern_str[:-1]

        # Skip if pattern is for directories only but item is not a directory
        if is_dir_only_pattern and not is_item_dir:
            continue

        # Determine the path to test against the pattern
        if pattern_str_original.startswith("/") or (
            is_negation and pattern_str_original.startswith("!/")
        ):
            # Pattern anchored to root
            current_glob_pattern = (
                pattern_str[1:] if pattern_str.startswith("/") else pattern_str
            )
            path_to_test = os.path.relpath(full_item_path, pattern_base_dir).replace(
                os.sep, "/"
            )
        elif "/" in pattern_str:
            # Pattern contains path separator
            current_glob_pattern = pattern_str
            path_to_test = os.path.relpath(full_item_path, pattern_base_dir).replace(
                os.sep, "/"
            )
        else:
            # Pattern matches basename
            current_glob_pattern = pattern_str
            path_to_test = item_name

        if fnmatch.fnmatch(path_to_test, current_glob_pattern):
            ignored_status = not is_negation

    return ignored_status


def build_ascii_directory_tree(
    start_path: str | Path = ".", ignore: list[str] | None = None
) -> str:
    """
    Build an ASCII directory tree starting from the given directory.

    Recurses through subdirectories and respects .gitignore files and an explicit ignore list.

    Args:
        start_path: The path to the directory to start from. Defaults to current directory.
        ignore: List of file or directory names or relative paths to ignore.

    Returns:
        A string containing the ASCII representation of the directory tree.
        Returns an error message if start_path is not a valid directory.
    """
    abs_start_path = Path(start_path).expanduser().resolve()
    ignore_patterns = set(ignore) if ignore else set()

    if not abs_start_path.is_dir():
        return f"Error: Path '{start_path}' is not a valid directory."

    output_lines = [abs_start_path.name]  # Start with root directory name

    def _should_ignore(entry_path: Path, entry_name: str) -> bool:
        """Check if entry should be ignored based on explicit ignore patterns."""
        rel_path = os.path.relpath(entry_path, abs_start_path).replace(os.sep, "/")
        return (
            entry_name in ignore_patterns
            or rel_path in ignore_patterns
            or any(fnmatch.fnmatch(rel_path, pat) for pat in ignore_patterns)
        )

    def _build_tree_recursive(
        current_dir: Path, prefix: str, inherited_rules: list[tuple[str, str]]
    ) -> None:
        """Recursively build the directory tree."""
        # Combine inherited rules with current directory's .gitignore
        active_rules = list(inherited_rules)
        gitignore_path = current_dir / ".gitignore"
        active_rules.extend(_parse_gitignore(gitignore_path))

        try:
            # Get and sort entries
            entries = list(current_dir.iterdir())
            entries.sort(key=lambda e: (not e.is_dir(), e.name.lower()))
        except OSError as e:
            output_lines.append(
                f"{prefix}└── [Error reading: {current_dir.name} - {e}]"
            )
            return

        # Filter out ignored entries
        valid_entries = []
        for entry in entries:
            if _should_ignore(entry, entry.name):
                continue
            if not _is_item_ignored(
                str(entry), entry.is_dir(), entry.name, active_rules
            ):
                valid_entries.append(entry)

        # Display entries
        for i, entry in enumerate(valid_entries):
            is_last = i == len(valid_entries) - 1
            connector = "└── " if is_last else "├── "

            output_lines.append(f"{prefix}{connector}{entry.name}")

            if entry.is_dir():
                extension = "    " if is_last else "│   "
                _build_tree_recursive(entry, prefix + extension, active_rules)

    _build_tree_recursive(abs_start_path, "", [])

    return "\n".join(output_lines)
