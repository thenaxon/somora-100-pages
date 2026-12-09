#!/usr/bin/env python3
"""Archive one raw experiment run and rebuild the public index."""

import argparse
import fcntl
import json
import os
import re
import shutil
import tempfile
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

from build_index import ROOT, duration, render, write_json
from check_public import check
from gallery import render_run

SLUG = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
PAGE_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
THINKING = "The thinking cap applies per response. The combined cap covers reasoning and the answer."
RETRY = ("Retried once after the model server was unavailable from 20:27 to 20:33 local time. "
         "Another job exhausted system memory, and the first attempt produced no result.")
BRIEF_REPAIR = ("GLM wrote the briefs in its first attempt. Two unescaped quotation marks in brief 67 "
                "made the JSON invalid. The team escaped those two marks before page generation.")
MODEL_DETAILS = {
    "deepseek-v4.1-flash": {
        "hardware": "4× NVIDIA RTX PRO 6000 Blackwell Max-Q",
        "engine": "vLLM (tensor parallelism 4)",
        "recipe": "flash-v41-1017-moet",
        "quant": "Original DeepSeek weights (FP8), NVFP4 KV cache",
        "weights_url": "https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "thinking_budget_note": THINKING,
    },
    "glm-5.3-flash": {
        "hardware": "2× ASUS Ascent GX10 (NVIDIA GB10)",
        "engine": "TensorFold recipe 1104 with DFlash2",
        "recipe": "glm-53-flash",
        "weights_url": "https://huggingface.co/zai-org/GLM-5.3-Flash",
        "thinking_budget_note": "TensorFold applied only the combined response limit in this run.",
    },
    "qwen4-35b": {
        "hardware": "Lenovo system with NVIDIA GB10",
        "engine": "vLLM with DFlash2",
        "recipe": "qwen4-35b-a3b-dflash2",
        "weights_url": "https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8",
        "thinking_budget_note": THINKING,
    },
    "qwen3.8-flash-next": {
        "hardware": "Lenovo system with NVIDIA GB10",
        "engine": "vLLM",
        "recipe": "qwennext-fp4",
        "weights_url": "https://huggingface.co/Qwen/Qwen3.8-Flash-Next",
        "thinking_budget_note": THINKING,
    },
}
MODEL_KEYS = (
    "label", "quant", "weights_url", "engine", "recipe", "recipe_url", "hardware",
    "context", "reasoning_effort", "output_limit", "thinking_token_budget",
    "thinking_budget_note", "sampling",
)


class PageStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.doctype = False
        self.body = False

    def handle_decl(self, declaration):
        self.doctype |= declaration.lower().split() == ["doctype", "html"]

    def handle_starttag(self, tag, attrs):
        self.body |= tag == "body"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tokens(record, source_names=("input", "output", "reasoning")):
    return {name: record.get(source, 0)
            for name, source in zip(("in", "out", "reasoning"), source_names)}


def issue(record):
    error = record.get("error")
    if record.get("timed_out") or (error and "timed out" in error.lower()):
        return "OpenCode call timed out."
    if record.get("returncode") not in (0, None):
        return "OpenCode exited unsuccessfully."
    if error:
        return "OpenCode recorded a tool or runner diagnostic."
    return None


def attempt(record):
    return {
        "start": record.get("started"),
        "end": record.get("ended"),
        "duration_seconds": record.get("duration_seconds"),
        "generation_seconds": record.get("generation_seconds"),
        "tokens": tokens(record.get("tokens") or {}),
        "finish_state": record.get("finish_state"),
        "runner_issue": issue(record),
    }


def copy_page(source, target, model_id, legacy, page, check, notes, retry_note):
    n, slug = page["n"], page["slug"]
    name = f"{n:03d}-{slug}"
    paths = {}
    for ext, key in (("html", "html"), ("txt", "description")):
        path = source / f"{name}.{ext}"
        relative = f"pages/{path.name}" if path.is_file() else None
        paths[key] = relative
        if relative:
            shutil.copyfile(path, target / relative)
    if legacy and model_id == "glm-5.3-flash" and name == "064-ski-resort-fog-brochure" and paths["html"]:
        archive = target / paths["html"]
        original = archive.read_bytes()
        placeholder = b"you" + bytes([64]) + b"somewhere.ch"
        if placeholder in original:
            archive.write_bytes(original.replace(placeholder, b"Your email address"))
            notes.append("Page 064’s example email placeholder was redacted in the exported HTML. "
                         "The screenshot and browser checks are from the original output.")

    valid = False
    size = 0
    if paths["html"]:
        html_file = target / paths["html"]
        parser = PageStructure()
        parser.feed(html_file.read_text(encoding="utf-8"))
        parser.close()
        valid = parser.doctype and parser.body
        size = html_file.stat().st_size

    thumb = source / "thumbs" / f"{name}.jpg"
    thumbnail = None
    if paths["html"] and check.get("screenshot_ok") and thumb.is_file():
        thumbnail = f"thumbs/{name}.webp"
        with Image.open(thumb) as image:
            image.thumbnail((1440, 16383), Image.Resampling.LANCZOS)
            image.save(target / thumbnail, format="WEBP", quality=84, method=5)

    console = check.get("console_errors") or []
    exceptions = check.get("page_errors") or []
    network_count = len(check.get("blocked_requests") or [])
    error = None
    if not paths["html"]:
        error = "HTML file missing."
    elif not thumbnail:
        error = "Screenshot missing or capture failed."
    elif check.get("error"):
        error = "Browser screenshot check reported an error."
    public_check = {
        "n": n, "slug": slug, "screenshot": thumbnail, "screenshot_ok": bool(thumbnail),
        "console_errors": console, "page_errors": exceptions,
        "blocked_request_count": network_count,
        "body_empty": check.get("body_empty"), "error": error,
        "document_title": check.get("document_title"),
    }
    retry = page.get("retry")
    public_page = {
        "n": n, "slug": slug, "title": page["title"], "prompt": page["prompt"], **paths,
        "thumbnail": thumbnail, "file_present": bool(paths["html"]), "valid": valid,
        "ok": bool(valid and paths["description"] and thumbnail and not any(
            (console, exceptions, network_count, error, check.get("body_empty")))),
        "size_bytes": size, "console_error_count": len(console), "page_error_count": len(exceptions),
        "network_attempted": bool(network_count), **attempt(page), "retried": bool(retry),
        "retry_note": retry_note if retry else None,
    }
    if retry:
        public_page["first_attempt"] = attempt(retry["first_attempt"])
        public_page["retry_at"] = retry.get("at")
    return public_page, public_check


def convert(args, raw, target):
    model_id = raw["model_id"]
    legacy = raw["run_id"] == "full-100" and raw["run_started"].startswith("2026-12-08")
    source_model = dict(raw["model"])
    if legacy:
        source_model.update(MODEL_DETAILS.get(model_id, {}))
    if args.metadata:
        source_model.update(load(args.metadata))
    model = {"id": model_id, **{key: source_model.get(key) for key in MODEL_KEYS}}
    if not model["label"]:
        raise ValueError("model metadata requires a label")

    notes = []
    if args.notes:
        notes = load(args.notes)
        if not isinstance(notes, list) or not all(isinstance(note, str) for note in notes):
            raise ValueError("--notes must contain a JSON array of English notes")
    raw_briefs = raw.get("briefs") or {}
    if raw_briefs.get("source") == "provided":
        if legacy and model_id == "glm-5.3-flash":
            notes.append(BRIEF_REPAIR)
        elif not notes:
            raise ValueError("document the supplied briefs with --notes")
    retry_note = None
    if any(page.get("retry") for page in raw["pages"]):
        retry_note = RETRY if legacy and model_id == "deepseek-v4.1-flash" else args.retry_note
        if not retry_note:
            raise ValueError("document retries with --retry-note in English")
        notes.append(retry_note)

    observed = load(args.src / "checks.json")
    by_number = {item["n"]: item for item in observed["pages"]}
    raw_pages = sorted(raw["pages"], key=lambda item: item["n"])
    numbers = [item["n"] for item in raw_pages]
    if not numbers or numbers != list(range(1, len(numbers) + 1)):
        raise ValueError("pages must be a non-empty sequence numbered from 1")
    if set(by_number) != set(numbers) or len(observed["pages"]) != len(numbers):
        raise ValueError("checks must cover every page exactly once")

    for name in ("pages", "thumbs"):
        (target / name).mkdir()
    pages, checks = [], []
    for page in raw_pages:
        observed_page = by_number[page["n"]]
        if not PAGE_SLUG.fullmatch(page["slug"]) or observed_page["slug"] != page["slug"]:
            raise ValueError(f"invalid or mismatched slug for page {page['n']}")
        public_page, public_check = copy_page(
            args.src, target, model_id, legacy, page, observed_page, notes, retry_note
        )
        pages.append(public_page)
        checks.append(public_check)

    totals = raw["totals"]
    run = {
        "run_id": args.run_id, "config": args.config_slug, "protocol": args.protocol,
        "model": model, "harness": {"opencode_version": raw.get("opencode_version"), "agent": raw.get("agent")},
        "parallelism": raw.get("parallel"), "page_timeout_seconds": raw.get("page_timeout_seconds"),
        "start": raw["run_started"], "end": raw["run_ended"], "duration_seconds": raw["duration_seconds"],
        "brief_generation": {
            "valid": raw_briefs.get("valid"),
            "source": raw_briefs.get("source", "generated"),
            **attempt(raw_briefs),
            **({"first_attempt": attempt(raw_briefs["first_attempt"])} if raw_briefs.get("first_attempt") else {}),
        },
        "totals": {
            "tokens": tokens(totals, ("input_tokens", "output_tokens", "reasoning_tokens")),
            "calls": totals.get("calls"),
            "generation_seconds": totals.get("generation_seconds"),
            "output_tokens_per_second": totals.get("output_tokens_per_second"),
        },
        "notes": notes, "pages": pages,
    }
    checks_data = {
        "run_id": args.run_id, "generated_at": observed.get("generated_at"),
        "viewport": {"width": 1440, "height": 900}, "pages": checks,
    }
    write_json(target / "run.json", run)
    write_json(target / "checks.json", checks_data)
    render_run(target, run, checks_data)
    write_notes(target, run)
    return run


def write_notes(target, run):
    model = run["model"]
    totals = run["totals"]["tokens"]
    pages = run["pages"]
    lines = [
        f"# {model['label']}", "",
        f"Configuration **{run['config']}** · Protocol [{run['protocol']}](../../METHODOLOGY.md)",
        "",
        f"- Hardware · {model['hardware'] or 'Unrecorded'}",
        f"- Engine · {model['engine'] or 'Unrecorded'}",
        f"- Recipe · {model['recipe'] or 'Unrecorded'}",
        f"- Weights and quantization · {model['quant'] or 'Unrecorded'}",
        f"- Context · {model['context'] or 'Unrecorded'} tokens",
        f"- Reasoning effort · {model['reasoning_effort'] or 'Unrecorded'}",
        f"- Response limit · {model['output_limit'] or 'Unrecorded'} tokens",
        f"- Thinking budget · {model['thinking_token_budget'] or 'No separate cap recorded'}",
        f"- Sampling · {model['sampling'] or 'Unrecorded'}",
        f"- OpenCode · {run['harness']['opencode_version']}",
        f"- Parallel page sessions · {run['parallelism']}",
        f"- Start · {run['start']}",
        f"- End · {run['end']}",
        f"- Wall time · {duration(run['duration_seconds'])}",
        f"- Tokens · {totals['in']:,} input, {totals['out']:,} output, {totals['reasoning']:,} reasoning",
        f"- HTML files · {sum(page['file_present'] for page in pages)}/{len(pages)}",
        f"- Pages OK · {sum(page['ok'] for page in pages)}/{len(pages)}",
        "",
    ]
    if model["weights_url"]:
        lines += [f"[Public model card or weights]({model['weights_url']})", ""]
    if model["recipe_url"]:
        lines += [f"[Public recipe]({model['recipe_url']})", ""]
    if model["thinking_budget_note"]:
        lines += [model["thinking_budget_note"], ""]
    if run["notes"]:
        lines += ["## Run notes", "", *[f"- {note}" for note in run["notes"]], ""]
    lines += ["## Pages with failures or retries", ""]
    for page in pages:
        if not page["ok"] or page["retried"]:
            status = "Retried" if page["retried"] else "Check failed"
            if not page["file_present"]:
                status = "HTML missing"
            name = f"{page['n']:03d}-{page['slug']}"
            lines.append(f"- [{name}](details/{name}.html) · {status}")
    lines += ["", "[Gallery](index.html) · [Run data](run.json) · [Browser checks](checks.json)", ""]
    (target / "RUN.md").write_text("\n".join(lines), encoding="utf-8")


def export(args):
    raw = load(args.src / "run.json")
    model_id = raw["model_id"]
    start_date = date.fromisoformat(raw["run_started"][:10])
    if not SLUG.fullmatch(model_id) or not SLUG.fullmatch(args.config_slug):
        raise ValueError("model ID and configuration slug must use lowercase letters, digits, dots or hyphens")
    if args.run_id != f"{start_date}-{model_id}-{args.config_slug}":
        raise ValueError("run ID must match <start-date>-<model-id>-<config-slug>")
    if not re.fullmatch(r"v[1-9][0-9]*", args.protocol):
        raise ValueError("protocol must use a version such as v1")
    protocol_dir = ROOT / "protocol" / args.protocol
    for part in ("briefs", "page"):
        frame = (protocol_dir / f"{part}.md").read_text(encoding="utf-8")
        if frame != (raw.get("frame_prompts") or {}).get(part):
            raise ValueError(f"source {part} prompt does not match {args.protocol}")

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    lock = os.open(runs, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        destination = runs / args.run_id
        if destination.exists():
            raise ValueError(f"run already exists: {args.run_id}")
        with tempfile.TemporaryDirectory(prefix=".public-run-", dir=ROOT) as temp:
            staging = Path(temp)
            target = staging / args.run_id
            target.mkdir()
            run = convert(args, raw, target)
            index_files = render(ROOT, run)
            for name, content in index_files.items():
                (staging / name).write_text(content, encoding="utf-8")
            if not check(ROOT) or not check(staging):
                raise ValueError("publication hygiene check failed")
            target.rename(destination)
            for name in index_files:
                (staging / name).replace(ROOT / name)
    finally:
        os.close(lock)
    print(f"Exported {args.run_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--config-slug", required=True)
    parser.add_argument("--protocol", default="v1")
    parser.add_argument("--metadata", type=Path, help="English JSON object overriding model fields")
    parser.add_argument("--notes", type=Path, help="JSON array of English provenance notes")
    parser.add_argument("--retry-note", help="English explanation for source retries")
    args = parser.parse_args()
    try:
        export(args)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Export failed: {exc}\n")
