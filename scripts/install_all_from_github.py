#!/usr/bin/env python3
"""Install every public skill from a GitHub skills repository."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

DEFAULT_REPO = "CBZ199671/Skills"
DEFAULT_REF = "master"


class InstallError(Exception):
    pass


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install all public skills from a GitHub repo.")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub repo in owner/repo format")
    parser.add_argument("--ref", default=DEFAULT_REF, help="Git ref to install from")
    parser.add_argument(
        "--dest",
        default=None,
        help="Destination skills directory (defaults to $CODEX_HOME/skills or ~/.codex/skills)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing local skill directories instead of skipping them",
    )
    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="Also install hidden directories such as .system",
    )
    return parser.parse_args(argv)


def codex_home() -> Path:
    raw = os.environ.get("CODEX_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".codex"


def destination_root(args: argparse.Namespace) -> Path:
    if args.dest:
        return Path(args.dest).expanduser()
    return codex_home() / "skills"


def parse_repo(repo: str) -> tuple[str, str]:
    parts = [part for part in repo.split("/") if part]
    if len(parts) != 2:
        raise InstallError("--repo must be in owner/repo format.")
    return parts[0], parts[1]


def safe_extract_zip(zip_file: zipfile.ZipFile, dest_dir: Path) -> None:
    dest_root = dest_dir.resolve()
    for info in zip_file.infolist():
        extracted_path = (dest_dir / info.filename).resolve()
        if extracted_path == dest_root or str(extracted_path).startswith(str(dest_root) + os.sep):
            continue
        raise InstallError("Archive contains files outside the destination.")
    zip_file.extractall(dest_dir)


def download_repo(owner: str, repo: str, ref: str, tmp_dir: Path) -> Path:
    url = f"https://codeload.github.com/{owner}/{repo}/zip/{ref}"
    archive_path = tmp_dir / "repo.zip"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "codex-skill-install-all"})
        with urllib.request.urlopen(request) as response:
            archive_path.write_bytes(response.read())
    except urllib.error.URLError as exc:
        raise InstallError(f"Failed to download {url}: {exc}") from exc

    with zipfile.ZipFile(archive_path, "r") as zip_file:
        safe_extract_zip(zip_file, tmp_dir)
        top_levels = {name.split("/")[0] for name in zip_file.namelist() if name}

    if len(top_levels) != 1:
        raise InstallError("Unexpected repository archive layout.")
    return tmp_dir / next(iter(top_levels))


def iter_skills(repo_root: Path, include_hidden: bool) -> list[Path]:
    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        raise InstallError("Downloaded repo does not contain a skills/ directory.")

    selected: list[Path] = []
    for path in sorted(skills_root.iterdir()):
        if not path.is_dir():
            continue
        if not include_hidden and path.name.startswith("."):
            continue
        if not (path / "SKILL.md").is_file():
            continue
        selected.append(path)
    return selected


def install_skill(src: Path, dest_root: Path, overwrite: bool) -> str:
    dest = dest_root / src.name
    if dest.exists():
        if not overwrite:
            return "skipped"
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    return "installed"


def main(argv: list[str]) -> int:
    try:
        args = parse_args(argv)
        owner, repo = parse_repo(args.repo)
        dest_root = destination_root(args)
        dest_root.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="codex-skills-") as tmp:
            repo_root = download_repo(owner, repo, args.ref, Path(tmp))
            skills = iter_skills(repo_root, args.include_hidden)

            installed: list[str] = []
            skipped: list[str] = []
            for skill_dir in skills:
                result = install_skill(skill_dir, dest_root, overwrite=args.overwrite)
                if result == "installed":
                    installed.append(skill_dir.name)
                else:
                    skipped.append(skill_dir.name)

        print(f"Installed {len(installed)} skill(s) from {owner}/{repo}@{args.ref}.")
        if installed:
            print("New skills:")
            for name in installed:
                print(f"- {name}")
        if skipped:
            print("Skipped existing skills:")
            for name in skipped:
                print(f"- {name}")
        print("Restart Codex to pick up new skills.")
        return 0
    except InstallError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
