#!/usr/bin/env python3
"""Regenerate the public overview, leaderboard and README table."""

import json
from pathlib import Path

from gallery import overview_html

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- leaderboard:start -->"
END = "<!-- leaderboard:end -->"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def summary(run):
    pages = run["pages"]
    return {
        "run_id": run["run_id"],
        "protocol": run["protocol"],
        "model": run["model"]["label"],
        "model_id": run["model"]["id"],
        "config": run["config"],
        "pages_ok": sum(page["ok"] for page in pages),
        "pages_total": len(pages),
        "console_errors": sum(page["console_error_count"] for page in pages),
        "page_errors": sum(page["page_error_count"] for page in pages),
        "duration_seconds": run["duration_seconds"],
        "tokens": run["totals"]["tokens"],
    }


def duration(seconds):
    hours, seconds = divmod(round(seconds), 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m {seconds:02}s"


def render(root, extra_run=None):
    records = [json.loads(path.read_text(encoding="utf-8"))
               for path in root.glob("runs/*/run.json")]
    if extra_run is not None:
        records.append(extra_run)
    rows = sorted(map(summary, records), key=lambda row: row["run_id"])
    lines = [
        "| Run | Config | Pages OK | Console errors | JS exceptions | Wall time | Input | Output | Reasoning |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        label = row["model"].replace("|", "&#124;").replace("\n", " ")
        run_id = row["run_id"]
        tokens = row["tokens"]
        lines.append(
            f"| [{label}](runs/{run_id}/index.html) | `{row['config']}` | "
            f"{row['pages_ok']}/{row['pages_total']} | {row['console_errors']} | "
            f"{row['page_errors']} | {duration(row['duration_seconds'])} | "
            f"{tokens['in']:,} | {tokens['out']:,} | {tokens['reasoning']:,} |"
        )
    readme = (root / "README.md").read_text(encoding="utf-8")
    before, remainder = readme.split(START)
    _, after = remainder.split(END)
    return {
        "leaderboard.json": json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
        "index.html": overview_html(rows, duration),
        "README.md": before + START + "\n" + "\n".join(lines) + "\n" + END + after,
    }


def build(root=ROOT):
    for name, content in render(root).items():
        (root / name).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    build()
