#!/usr/bin/env python3
"""Check publishable files for private infrastructure, credentials and logs."""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", ".agents", ".aws", ".codex", ".venv", "__pycache__"}
RULES = {
    "private IP": r"(?<![\d.])(?:192[.]168[.]|(?:10[.]\d{1,3}|172[.](?:1[6-9]|2\d|3[01]))[.]\d{1,3}[.]\d{1,3}(?![\d.]))",
    "internal hostname": r"[.]blackcorner[.]at|\bcerebro[.]\w|\bspark0\d\b",
    "home path": r"(?:file://)?(?:/home/|/Users/)[\w.-]+",
    "email address": r"[\w.%+-]+(?:@|&#64;|&#x40;)[\w.-]+[.][a-z]{2,}\b",
    "credential": (
        r"\b(?:sk-(?:proj-)?[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9]{20,}|"
        r"github_pat_[a-z0-9_]{20,}|hf_[a-z0-9]{20,}|AKIA[A-Z0-9]{16}|"
        r"Bearer[ \t]+[a-z0-9._~+/-]{16,})\b|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    ),
    "raw OpenCode event": r'(?m)^\s*[{]\s*"type"\s*:\s*"(?:step_start|step_finish|tool_use|session[.]error)"\s*,',
    "literal credential assignment": (
        r"""\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)["']?\s*[:=]\s*["'][a-z0-9_+./=-]{12,}["']"""
    ),
}

# The scanner's regex definitions are patterns, so they do not contain matching examples.
PATTERNS = {label: re.compile(pattern, re.I) for label, pattern in RULES.items()}


def scan(root):
    findings = []
    count = 0

    def visit(directory):
        nonlocal count
        for path in sorted(directory.iterdir()):
            if path.name in SKIP or path.name.startswith(".public-run-"):
                continue
            relative = path.relative_to(root)
            if path.is_symlink():
                findings.append(f"{relative} — symlink")
                continue
            if (path.name.lower() in {"work", "logs", "log"} or
                path.suffix.lower() in {".log", ".jsonl", ".ndjson", ".pem", ".key"} or
                (path.name.startswith(".env") and path.name != ".env.example")):
                findings.append(f"{relative} — private artifact")
                continue
            if path.is_dir():
                visit(path)
                continue
            count += 1
            if path.suffix.lower() == ".webp":
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeError:
                findings.append(f"{relative} — unexpected binary file")
                continue
            for label, pattern in PATTERNS.items():
                for match in pattern.finditer(content):
                    line = content.count("\n", 0, match.start()) + 1
                    findings.append(f"{relative}:{line} — {label}")

    visit(root)
    return count, findings


def check(root):
    count, findings = scan(root)
    for finding in findings:
        print(finding)
    result = "FAIL" if findings else "PASS"
    print(f"Public hygiene: {result} ({count} files checked, {len(findings)} findings)")
    return not findings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    raise SystemExit(0 if check(parser.parse_args().root) else 1)
