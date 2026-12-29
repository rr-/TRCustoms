#!/usr/bin/env python3
"""Enforce module-prefixed commit messages locally and in CI.

Use `module: imperative description`, at most 50 characters, without a
Conventional Commits type or final period. Separate the body with a blank
line, wrap it at 72 characters, and omit trailers.
"""

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

MAX_SUBJECT = 50
MAX_BODY = 72
SUBJECT_RE = re.compile(r"^(?P<scope>[a-z0-9][a-z0-9_+./]*): \S")
CHANGE_TYPES = frozenset(
    {
        "build",
        "chore",
        "ci",
        "docs",
        "feat",
        "fix",
        "perf",
        "refactor",
        "revert",
        "style",
        "test",
    }
)
EXEMPT_PREFIXES = ("Merge ", "Revert ", "fixup! ", "squash! ", "amend! ")
TRAILER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*:\s*\S")
ATTRIBUTION_RE = re.compile(r"^[A-Za-z]+(?:-[A-Za-z]+)*-by:", re.IGNORECASE)


def message_lines(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#") and ">8" in line:
            break
        if not line.startswith("#"):
            lines.append(line)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def check_subject(subject: str) -> list[str]:
    if subject.startswith(EXEMPT_PREFIXES):
        return []
    errors: list[str] = []
    if len(subject) > MAX_SUBJECT:
        errors.append(f"subject is {len(subject)} chars (max {MAX_SUBJECT})")
    head = subject.split(":")[0]
    scopes = re.split(r"[+/]", head.split("(")[0].lower())
    if any(scope in CHANGE_TYPES for scope in scopes):
        errors.append(
            f"prefix `{head}` is a change type, not a module; name the"
            " area touched, as in `levels: add labels`"
        )
    elif not SUBJECT_RE.match(subject):
        if "," in head:
            errors.append("join module prefixes with `+`, not a comma")
        elif "-" in head:
            errors.append(
                "spell module prefixes as files: use underscores,"
                " not dashes"
            )
        else:
            errors.append(
                "subject must open with a lowercase module prefix,"
                " as in `levels: add labels`"
            )
    if subject.endswith("."):
        errors.append("subject must not end with a period")
    return errors


def check(text: str) -> list[str]:
    """Return violations without modifying the message."""
    lines = message_lines(text)
    if not lines:
        return []

    errors = check_subject(lines[0])
    if len(lines) > 1 and lines[1].strip():
        errors.append("second line must be blank (subject, blank, body)")
    for number, line in enumerate(lines[2:], start=3):
        if len(line) > MAX_BODY:
            errors.append(
                f"body line {number} is {len(line)} chars (max {MAX_BODY})"
            )
        if ATTRIBUTION_RE.match(line):
            errors.append(f"body line {number} is a trailer; drop it")

    # Recognize arbitrary key/value trailers in the final paragraph, including
    # folded values, without rejecting colons within normal body paragraphs.
    footer_start = len(lines)
    while footer_start > 2 and lines[footer_start - 1].strip():
        footer_start -= 1
    footer = lines[footer_start:]
    if (
        footer
        and TRAILER_RE.match(footer[0])
        and all(
            TRAILER_RE.match(line) or line[:1].isspace() for line in footer
        )
    ):
        for number, line in enumerate(footer, start=footer_start + 1):
            if TRAILER_RE.match(line) and not ATTRIBUTION_RE.match(line):
                errors.append(f"body line {number} is a trailer; drop it")
    return errors


def git_output(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog=argv[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("message", nargs="?", help="the message file")
    source.add_argument("--rev", help="check an existing commit")
    source.add_argument(
        "--range", dest="rev_range", help="check a commit range"
    )
    args = parser.parse_args(argv[1:])

    if args.message:
        messages = [
            (args.message, Path(args.message).read_text(encoding="utf-8"))
        ]
    else:
        revisions = (
            git_output(
                "rev-list", "--reverse", "--no-merges", args.rev_range, "--"
            ).splitlines()
            if args.rev_range
            else [args.rev]
        )
        messages = [
            (rev, git_output("log", "-1", "--format=%B", rev, "--"))
            for rev in revisions
        ]

    failed = False
    for where, text in messages:
        errors = check(text)
        if errors:
            failed = True
            sys.stderr.write(f"{where} breaks commit message conventions:\n")
            for error in errors:
                sys.stderr.write(f"  - {error}\n")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
