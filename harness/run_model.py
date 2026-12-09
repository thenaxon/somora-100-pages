#!/usr/bin/env python3
"""Run one local model through the 100-HTML experiment.

Creates an isolated work directory per run/model, lets OpenCode write the
briefs and then every page, and records the raw event streams and a run.json.
"""

import argparse
import copy
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROMPTS_DIR = REPO / "protocol" / "v1"
OPENCODE_CONFIG = PROMPTS_DIR / "opencode.json"
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RUN_COMPONENT = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ms_to_iso(value):
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000.0).astimezone().isoformat(timespec="seconds")


def opencode_version():
    try:
        out = subprocess.run(
            ["opencode", "--version"], capture_output=True, text=True, timeout=30
        )
        return out.stdout.strip() or out.stderr.strip()
    except Exception as exc:  # pragma: no cover - best effort
        return f"unknown ({exc})"


def parse_events(path):
    """Parse one OpenCode JSON event stream.

    Returns wall-clock start/end/duration, token sums, generation time,
    final finish reason and collected error text.
    """
    events = []
    bad_lines = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    bad_lines.append(line[:200])
    except FileNotFoundError:
        pass

    timestamps = [
        ev.get("timestamp")
        for ev in events
        if isinstance(ev.get("timestamp"), (int, float))
    ]
    start = min(timestamps) if timestamps else None
    end = max(timestamps) if timestamps else None
    duration = (end - start) / 1000.0 if start is not None and end is not None else 0.0

    tokens_in = tokens_out = tokens_reasoning = 0
    generation_seconds = 0.0
    finish_reasons = []
    errors = []
    open_step_start = None

    for ev in events:
        etype = ev.get("type")
        ts = ev.get("timestamp")
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}

        if etype == "step_start":
            if isinstance(ts, (int, float)):
                open_step_start = ts
        elif etype == "step_finish":
            if isinstance(ts, (int, float)) and open_step_start is not None:
                generation_seconds += max(0.0, (ts - open_step_start) / 1000.0)
            open_step_start = None
            tok = part.get("tokens")
            if isinstance(tok, dict):
                tokens_in += int(tok.get("input") or 0)
                tokens_out += int(tok.get("output") or 0)
                tokens_reasoning += int(tok.get("reasoning") or 0)
            reason = part.get("reason")
            if reason:
                finish_reasons.append(str(reason))

        # Collect errors from the shapes OpenCode emits.
        if etype == "error":
            err = ev.get("error")
            errors.append(json.dumps(err, ensure_ascii=False)[:3000] if err else json.dumps(ev, ensure_ascii=False)[:3000])
        state = part.get("state")
        if isinstance(state, dict) and state.get("status") == "error":
            errors.append(str(state.get("error") or "tool error")[:3000])
        if isinstance(part.get("error"), (dict, str)):
            errors.append(str(part.get("error"))[:3000])
        if etype == "session.error" and ev.get("error"):
            errors.append(json.dumps(ev.get("error"), ensure_ascii=False)[:3000])

    if bad_lines:
        errors.append(f"{len(bad_lines)} unparseable event line(s)")

    finish_state = finish_reasons[-1] if finish_reasons else "no-finish"
    return {
        "start": start,
        "end": end,
        "duration_seconds": round(duration, 3),
        "tokens": {
            "input": tokens_in,
            "output": tokens_out,
            "reasoning": tokens_reasoning,
        },
        "generation_seconds": round(generation_seconds, 3),
        "finish_state": finish_state,
        "errors": errors,
    }


def run_call(cmd, env, log_path, timeout_seconds, cwd):
    """Run one OpenCode call, streaming its stdout straight into log_path."""
    started = time.time()
    timed_out = False
    stderr_text = ""
    returncode = None

    with open(log_path, "wb") as log_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=log_fh,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            _, stderr_bytes = proc.communicate(timeout=timeout_seconds)
            stderr_text = (stderr_bytes or b"").decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                _, stderr_bytes = proc.communicate(timeout=30)
                stderr_text = (stderr_bytes or b"").decode("utf-8", "replace")
            except subprocess.TimeoutExpired:
                pass
        returncode = proc.returncode

    parsed = parse_events(log_path)
    parsed["wall_seconds"] = round(time.time() - started, 3)
    parsed["returncode"] = returncode
    parsed["timed_out"] = timed_out
    if timed_out:
        parsed["errors"].append(f"timeout after {timeout_seconds}s, process killed")
    if returncode not in (0, None) and not timed_out:
        parsed["errors"].append(f"opencode exited with code {returncode}")
    if stderr_text.strip():
        parsed["errors"].append("stderr: " + stderr_text.strip()[:3000])
    parsed["stderr"] = stderr_text[:3000]
    return parsed


def validate_briefs(briefs_path, count):
    errors = []
    try:
        with open(briefs_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return None, ["briefs.json missing"]
    except json.JSONDecodeError as exc:
        return None, [f"briefs.json is not valid JSON: {exc}"]

    if not isinstance(data, list):
        return None, ["briefs.json is not a JSON array"]
    if len(data) != count:
        errors.append(f"briefs.json has {len(data)} objects, expected {count}")

    seen_slugs = set()
    seen_ns = set()
    cleaned = []
    for idx, obj in enumerate(data):
        if not isinstance(obj, dict):
            errors.append(f"item {idx} is not an object")
            continue
        missing = [k for k in ("n", "slug", "title", "prompt") if k not in obj]
        if missing:
            errors.append(f"item {idx} missing fields: {', '.join(missing)}")
            continue
        n = obj.get("n")
        slug = obj.get("slug")
        title = obj.get("title")
        prompt = obj.get("prompt")
        if not isinstance(n, int):
            errors.append(f"item {idx}: n is not an integer")
            continue
        if not (1 <= n <= count):
            errors.append(f"item {idx}: n={n} outside 1..{count}")
        if n in seen_ns:
            errors.append(f"duplicate n={n}")
        seen_ns.add(n)
        if not isinstance(slug, str) or not slug:
            errors.append(f"item {n}: slug is not a non-empty string")
            continue
        if not SLUG_RE.fullmatch(slug):
            errors.append(f"item {n}: slug '{slug}' is not sanitised to [a-z0-9-]")
        if slug in seen_slugs:
            errors.append(f"duplicate slug '{slug}'")
        seen_slugs.add(slug)
        if not isinstance(title, str) or not title.strip():
            errors.append(f"item {n}: title is empty")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"item {n}: prompt is empty")
        cleaned.append({"n": n, "slug": slug, "title": title, "prompt": prompt})

    return (cleaned if not errors else None), errors


def build_page(brief, call, workdir, page_template, timeout, model_id):
    """Run the normal page step for one brief and return its record."""
    n = brief["n"]
    step = f"{n:03d}"
    name = f"{step}-{brief['slug']}"
    prompt = (
        page_template
        .replace("{NNN}", step)
        .replace("{SLUG}", brief["slug"])
        .replace("{TITLE}", brief["title"])
        .replace("{PROMPT}", brief["prompt"])
    )
    meta = call(step, prompt, timeout)
    html_path = workdir / f"{name}.html"
    txt_path = workdir / f"{name}.txt"
    record = {
        "n": n,
        "slug": brief["slug"],
        "title": brief["title"],
        "prompt": brief["prompt"],
        "files_present": {
            "html": html_path.is_file(),
            "txt": txt_path.is_file(),
        },
        "html_size_bytes": html_path.stat().st_size if html_path.is_file() else 0,
        "started": ms_to_iso(meta["start"]),
        "ended": ms_to_iso(meta["end"]),
        "duration_seconds": meta["wall_seconds"],
        "generation_seconds": meta["generation_seconds"],
        "tokens": meta["tokens"],
        "finish_state": meta["finish_state"],
        "timed_out": meta["timed_out"],
        "returncode": meta["returncode"],
        "error": "\n".join(meta["errors"]) if meta["errors"] else None,
    }
    out_per_sec = (
        meta["tokens"]["output"] / meta["generation_seconds"]
        if meta["generation_seconds"] > 0 else None
    )
    record["output_tokens_per_second"] = round(out_per_sec, 2) if out_per_sec is not None else None
    print(
        f"[{model_id}] {n:03d} {brief['slug']}: "
        f"html={record['files_present']['html']} txt={record['files_present']['txt']} "
        f"{record['duration_seconds']}s {record['finish_state']}",
        flush=True,
    )
    return record


def parse_retry_pages(value):
    pages = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            n = int(part)
        except ValueError:
            raise SystemExit(f"--retry-pages: '{part}' is not a page number")
        if n < 1:
            raise SystemExit(f"--retry-pages: page {n} is not positive")
        if n not in pages:
            pages.append(n)
    if not pages:
        raise SystemExit("--retry-pages must list at least one page")
    return pages


def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def acquire_retry_lock(lock_path):
    payload = json.dumps(
        {"pid": os.getpid(), "started": now_iso(), "mode": "retry"}
    ) + "\n"
    for _ in range(2):
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, payload.encode("utf-8"))
            os.close(fd)
            return True
        except FileExistsError:
            pid = None
            try:
                pid = int(json.loads(lock_path.read_text(encoding="utf-8")).get("pid"))
            except Exception:
                pid = None
            if pid_alive(pid):
                raise SystemExit(
                    f"Refusing: another run_model.py (pid {pid}) is still running "
                    f"for this model and run-id"
                )
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass
    raise SystemExit("Refusing: could not acquire the retry lock")


def run_retry(args):
    if not args.retry_note or not args.retry_note.strip():
        raise SystemExit("--retry-note is required and must be non-empty with --retry-pages")
    if args.count is not None:
        raise SystemExit(
            "--count is not used with --retry-pages; the page list comes from the run's briefs.json"
        )
    if args.briefs_file:
        raise SystemExit("--briefs-file cannot be combined with --retry-pages")
    if args.parallel < 1:
        raise SystemExit("--parallel must be >= 1")

    models = json.loads(args.model_metadata.read_text(encoding="utf-8"))
    if args.model not in models:
        raise SystemExit(f"Unknown model '{args.model}'. Known: {', '.join(models)}")
    model_meta = models[args.model]

    retry_ns = parse_retry_pages(args.retry_pages)

    run_dir = RUNS_ROOT / args.run_id / args.model
    run_path = run_dir / "run.json"
    if not run_dir.is_dir():
        raise SystemExit(f"Refusing: run dir does not exist: {run_dir}")
    if not run_path.is_file():
        raise SystemExit(f"Refusing: run.json does not exist: {run_path}")
    try:
        run_data = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Refusing: run.json is not valid JSON: {exc}")

    status = run_data.get("status")
    if not status or status in ("running", "in_progress", "started", "pending"):
        raise SystemExit(
            f"Refusing: run.json has no final status (status={status!r}); "
            f"the run may still be in progress"
        )

    workdir = WORK_ROOT / args.run_id / args.model
    briefs_path = workdir / "briefs.json"
    if not briefs_path.is_file():
        raise SystemExit(f"Refusing: work dir briefs.json does not exist: {briefs_path}")
    try:
        briefs = json.loads(briefs_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Refusing: work briefs.json is not valid JSON: {exc}")
    if not isinstance(briefs, list):
        raise SystemExit("Refusing: work briefs.json is not a JSON array")
    brief_map = {
        b["n"]: b for b in briefs if isinstance(b, dict) and isinstance(b.get("n"), int)
    }

    pages = run_data.get("pages")
    if not isinstance(pages, list):
        raise SystemExit("Refusing: run.json has no pages list")
    page_index = {
        p["n"]: i for i, p in enumerate(pages) if isinstance(p, dict) and isinstance(p.get("n"), int)
    }
    existing_retry_pages = set((run_data.get("retries") or {}).get("pages") or [])

    problems = []
    for n in retry_ns:
        if n not in brief_map:
            problems.append(f"page {n:03d} is not in the work briefs.json")
            continue
        if n not in page_index:
            problems.append(f"page {n:03d} is not recorded in run.json")
            continue
        entry = pages[page_index[n]]
        if isinstance(entry.get("retry"), dict) or n in existing_retry_pages:
            problems.append(f"page {n:03d} was already retried once (no second retry)")
            continue
        recorded_built = bool((entry.get("files_present") or {}).get("html"))
        name = f"{n:03d}-{entry.get('slug')}"
        html_present = (
            (run_dir / f"{name}.html").is_file()
            or (workdir / f"{name}.html").is_file()
        )
        if recorded_built and html_present:
            problems.append(
                f"page {n:03d} already has a successful result (html present and recorded as built)"
            )
    if problems:
        raise SystemExit("Refusing to retry:\n  - " + "\n  - ".join(problems))

    lock_path = workdir / ".run_model.lock"
    acquired = acquire_retry_lock(lock_path)
    try:
        return do_retry(args, model_meta, retry_ns, run_data, run_path, run_dir, workdir)
    finally:
        if acquired:
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass


def do_retry(args, model_meta, retry_ns, run_data, run_path, run_dir, workdir):
    logs_dir = workdir / "logs"
    logs_dir.mkdir(exist_ok=True)

    for n in retry_ns:
        step = f"{n:03d}"
        old_log = logs_dir / f"{step}.jsonl"
        kept_log = logs_dir / f"{step}.attempt-1.jsonl"
        if kept_log.exists():
            raise SystemExit(
                f"Refusing: {kept_log} already exists; page {n:03d} was already retried"
            )
        if old_log.exists():
            shutil.move(str(old_log), str(kept_log))

    env = dict(os.environ)
    env["OPENCODE_CONFIG"] = str(args.opencode_config.resolve())
    env["OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"] = "131072"
    env.setdefault("EXPERIMENT_API_KEY", "unused")

    page_template = (PROMPTS_DIR / "page.md").read_text(encoding="utf-8")
    briefs = json.loads((workdir / "briefs.json").read_text(encoding="utf-8"))
    brief_map = {
        b["n"]: b for b in briefs if isinstance(b, dict) and isinstance(b.get("n"), int)
    }

    def call(step, prompt, timeout):
        cmd = [
            "opencode", "run", "--agent", "page",
            "-m", f"local/{args.model}",
            "--format", "json",
            "--dir", str(workdir),
            prompt,
        ]
        return run_call(cmd, env, logs_dir / f"{step}.jsonl", timeout, workdir)

    retry_briefs = [brief_map[n] for n in retry_ns]
    print(
        f"[{args.model}] retrying {len(retry_briefs)} page(s), parallel={args.parallel} ...",
        flush=True,
    )
    results = {}
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = {
            pool.submit(
                build_page, b, call, workdir, page_template, args.page_timeout, args.model
            ): b
            for b in retry_briefs
        }
        for fut in as_completed(futures):
            brief = futures[fut]
            try:
                rec = fut.result()
            except Exception as exc:  # pragma: no cover - defensive
                rec = {
                    "n": brief["n"], "slug": brief["slug"], "title": brief["title"],
                    "prompt": brief["prompt"],
                    "files_present": {"html": False, "txt": False},
                    "html_size_bytes": 0, "duration_seconds": 0,
                    "generation_seconds": 0,
                    "tokens": {"input": 0, "output": 0, "reasoning": 0},
                    "finish_state": "runner-error", "timed_out": False,
                    "returncode": None, "error": str(exc),
                    "output_tokens_per_second": None,
                }
            results[rec["n"]] = rec

    at = now_iso()
    page_index = {
        p["n"]: i for i, p in enumerate(run_data["pages"])
        if isinstance(p, dict) and isinstance(p.get("n"), int)
    }
    retry_tokens = {"input": 0, "output": 0, "reasoning": 0}
    first_tokens = {"input": 0, "output": 0, "reasoning": 0}
    retry_gen = 0.0

    for n in retry_ns:
        idx = page_index[n]
        old_entry = copy.deepcopy(run_data["pages"][idx])
        rec = dict(results[n])
        rec["retry"] = {"note": args.retry_note, "at": at, "first_attempt": old_entry}
        run_data["pages"][idx] = rec
        for key in retry_tokens:
            retry_tokens[key] += int((rec.get("tokens") or {}).get(key) or 0)
            first_tokens[key] += int((old_entry.get("tokens") or {}).get(key) or 0)
        retry_gen += float(rec.get("generation_seconds") or 0)

        name = f"{n:03d}-{rec['slug']}"
        for ext in ("html", "txt"):
            src = workdir / f"{name}.{ext}"
            if src.is_file():
                shutil.copy2(src, run_dir / f"{name}.{ext}")

    run_data["retries"] = {"note": args.retry_note, "pages": list(retry_ns), "at": at}

    totals = run_data.get("totals") or {}
    for key, total_key in (
        ("input", "input_tokens"),
        ("output", "output_tokens"),
        ("reasoning", "reasoning_tokens"),
    ):
        totals[total_key] = int(totals.get(total_key) or 0) + retry_tokens[key]
    totals["generation_seconds"] = round(
        float(totals.get("generation_seconds") or 0) + retry_gen, 3
    )
    totals["calls"] = int(totals.get("calls") or 0) + len(retry_ns)
    gen = float(totals.get("generation_seconds") or 0)
    totals["output_tokens_per_second"] = (
        round(int(totals["output_tokens"]) / gen, 2) if gen else None
    )
    built_pages = sum(
        1 for p in run_data["pages"] if (p.get("files_present") or {}).get("html")
    )
    totals["pages_total"] = len(run_data["pages"])
    totals["built_pages"] = built_pages
    totals["failed_pages"] = len(run_data["pages"]) - built_pages
    totals["retry_tokens"] = retry_tokens
    totals["first_attempt_tokens_of_retried_pages"] = first_tokens
    totals["retry_generation_seconds"] = round(retry_gen, 3)
    run_data["totals"] = totals

    backup = run_dir / "run.before-retry.json"
    if not backup.exists():
        shutil.copy2(run_path, backup)
    tmp_path = run_dir / "run.json.tmp"
    tmp_path.write_text(
        json.dumps(run_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp_path, run_path)

    print(f"[{args.model}] retry done -> {run_dir}", flush=True)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Run one model through the 100-HTML experiment.")
    ap.add_argument("--model", required=True, help="model id (key in --model-metadata)")
    ap.add_argument("--count", type=int, default=None,
                    help="number of briefs/pages (required unless --retry-pages is used)")
    ap.add_argument("--run-id", required=True, help="run identifier")
    ap.add_argument("--parallel", type=int, default=2, help="parallel page calls (default 2)")
    ap.add_argument("--page-timeout", type=float, default=1800, help="seconds per page call (default 1800)")
    ap.add_argument("--briefs-file", default=None,
                    help="use an existing briefs JSON instead of generating one (requires --briefs-note)")
    ap.add_argument("--briefs-note", default=None,
                    help="free-text note describing where the provided briefs list comes from")
    ap.add_argument("--retry-pages", default=None,
                    help="comma-separated page numbers to repeat once on a finished run")
    ap.add_argument("--retry-note", default=None,
                    help="free-text note explaining the repetition (required with --retry-pages)")
    ap.add_argument("--private-root", required=True, type=Path,
                    help="directory outside this checkout for work files and raw results")
    ap.add_argument("--model-metadata", required=True, type=Path,
                    help="JSON object mapping model IDs to English run metadata")
    ap.add_argument("--opencode-config", type=Path, default=OPENCODE_CONFIG,
                    help="OpenCode configuration for the selected provider and model")
    args = ap.parse_args()
    if not RUN_COMPONENT.fullmatch(args.model) or not RUN_COMPONENT.fullmatch(args.run_id):
        ap.error("model and run ID must use lowercase letters, digits, dots or hyphens")
    private_root = args.private_root.resolve()
    if private_root.is_relative_to(REPO):
        ap.error("--private-root must be outside this checkout")
    if not os.environ.get("EXPERIMENT_BASE_URL"):
        ap.error("Set EXPERIMENT_BASE_URL to your model endpoint")
    global WORK_ROOT, RUNS_ROOT
    WORK_ROOT = private_root / "work"
    RUNS_ROOT = private_root / "runs"

    if args.retry_pages is not None:
        return run_retry(args)
    if args.count is None:
        raise SystemExit("--count is required unless --retry-pages is used")
    if args.retry_note:
        raise SystemExit("--retry-note can only be used together with --retry-pages")
    if args.count < 1:
        raise SystemExit("--count must be >= 1")
    if args.parallel < 1:
        raise SystemExit("--parallel must be >= 1")
    if args.briefs_file and not args.briefs_note:
        raise SystemExit("--briefs-note is required together with --briefs-file")

    provided_path = None
    provided_rel = None
    if args.briefs_file:
        provided_path = Path(args.briefs_file)
        if not provided_path.is_absolute():
            provided_path = provided_path.resolve()
        else:
            provided_path = provided_path.resolve()
        try:
            provided_rel = str(provided_path.relative_to(private_root))
        except ValueError:
            provided_rel = provided_path.name
        try:
            provided_data = json.loads(provided_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            provided_data = None
        if isinstance(provided_data, list) and len(provided_data) != args.count:
            raise SystemExit(
                f"--count {args.count} does not match {len(provided_data)} briefs in {provided_rel}"
            )

    models = json.loads(args.model_metadata.read_text(encoding="utf-8"))
    if args.model not in models:
        raise SystemExit(f"Unknown model '{args.model}'. Known: {', '.join(models)}")
    model_meta = models[args.model]

    run_dir = RUNS_ROOT / args.run_id / args.model
    first_attempt = None
    first_attempt_tokens = None
    if run_dir.exists():
        can_retry = False
        if args.briefs_file and run_dir.is_dir():
            entries = {p.name for p in run_dir.iterdir()}
            if entries and entries.issubset({"run.json", "briefs.json"}) and "run.json" in entries:
                try:
                    existing_run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                    can_retry = existing_run.get("status") == "briefs_invalid"
                    if can_retry:
                        first_attempt = existing_run.get("briefs")
                except (OSError, json.JSONDecodeError):
                    can_retry = False
        if not can_retry:
            raise SystemExit(f"Refusing to start: {run_dir} already exists")
        (run_dir / "run.json").rename(run_dir / "run.briefs-attempt-1.json")
        if (run_dir / "briefs.json").is_file():
            (run_dir / "briefs.json").rename(run_dir / "briefs.original-invalid.json")
        if isinstance(first_attempt, dict):
            first_attempt_tokens = first_attempt.get("tokens")

    workdir = WORK_ROOT / args.run_id / args.model
    workdir_original = None
    if args.briefs_file:
        workdir.mkdir(parents=True, exist_ok=True)
        if not (workdir / ".git").exists():
            subprocess.run(["git", "init", "-q"], cwd=str(workdir), check=True)
        logs_dir = workdir / "logs"
        logs_dir.mkdir(exist_ok=True)
        if (workdir / "briefs.json").is_file():
            workdir_original = workdir / "briefs.original-invalid.json"
            shutil.copy2(workdir / "briefs.json", workdir_original)
    else:
        if workdir.exists():
            raise SystemExit(f"Working directory already exists: {workdir}")
        workdir.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=str(workdir), check=True)
        logs_dir = workdir / "logs"
        logs_dir.mkdir()

    env = dict(os.environ)
    env["OPENCODE_CONFIG"] = str(args.opencode_config.resolve())
    env["OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"] = "131072"
    env.setdefault("EXPERIMENT_API_KEY", "unused")

    briefs_template = (PROMPTS_DIR / "briefs.md").read_text(encoding="utf-8")
    page_template = (PROMPTS_DIR / "page.md").read_text(encoding="utf-8")

    version = opencode_version()
    run_started_iso = now_iso()
    run_started = time.time()

    def call(step, prompt, timeout):
        cmd = [
            "opencode", "run", "--agent", "page",
            "-m", f"local/{args.model}",
            "--format", "json",
            "--dir", str(workdir),
            prompt,
        ]
        return run_call(cmd, env, logs_dir / f"{step}.jsonl", timeout, workdir)

    briefs_path = workdir / "briefs.json"
    briefs_meta = None
    if args.briefs_file:
        print(f"[{args.model}] using provided briefs from {provided_rel} ...", flush=True)
        briefs, brief_errors = validate_briefs(provided_path, args.count)
        if brief_errors:
            briefs = None
            print(f"[{args.model}] briefs invalid:", "; ".join(brief_errors), flush=True)
        else:
            shutil.copy2(provided_path, briefs_path)
    else:
        print(f"[{args.model}] briefs step ...", flush=True)
        briefs_prompt = briefs_template.replace("{COUNT}", str(args.count))
        briefs_meta = call("briefs", briefs_prompt, args.page_timeout)
        briefs, brief_errors = validate_briefs(briefs_path, args.count)
        if brief_errors:
            briefs = None
            briefs_meta["errors"].extend(brief_errors)
            print(f"[{args.model}] briefs invalid:", "; ".join(brief_errors), flush=True)

    pages = []
    model_ok = briefs is not None

    if model_ok:
        print(f"[{args.model}] building {len(briefs)} page(s), parallel={args.parallel} ...", flush=True)

        def build_page_local(brief):
            return build_page(
                brief, call, workdir, page_template, args.page_timeout, args.model
            )

        results = {}
        with ThreadPoolExecutor(max_workers=args.parallel) as pool:
            futures = {pool.submit(build_page_local, b): b for b in briefs}
            for fut in as_completed(futures):
                try:
                    rec = fut.result()
                except Exception as exc:  # pragma: no cover - defensive
                    brief = futures[fut]
                    rec = {
                        "n": brief["n"], "slug": brief["slug"], "title": brief["title"],
                        "prompt": brief["prompt"],
                        "files_present": {"html": False, "txt": False},
                        "html_size_bytes": 0, "duration_seconds": 0,
                        "generation_seconds": 0,
                        "tokens": {"input": 0, "output": 0, "reasoning": 0},
                        "finish_state": "runner-error", "timed_out": False,
                        "returncode": None, "error": str(exc),
                        "output_tokens_per_second": None,
                    }
                results[rec["n"]] = rec
        pages = [results[b["n"]] for b in briefs]

    run_finished = time.time()
    run_ended_iso = now_iso()

    all_calls = ([briefs_meta] if briefs_meta is not None else []) + [
        {
            "tokens": p["tokens"],
            "generation_seconds": p["generation_seconds"],
        }
        for p in pages
    ]
    total_in = sum(c["tokens"]["input"] for c in all_calls)
    total_out = sum(c["tokens"]["output"] for c in all_calls)
    total_reason = sum(c["tokens"]["reasoning"] for c in all_calls)
    total_gen = sum(c["generation_seconds"] for c in all_calls)
    total_sec = round(time.time() - run_started, 3)

    if args.briefs_file:
        briefs_record = {
            "source": "provided",
            "provided_file": provided_rel,
            "note": args.briefs_note,
            "first_attempt": first_attempt,
            "valid": model_ok,
            "error": "\n".join(brief_errors) if brief_errors else None,
        }
    else:
        briefs_record = {
            "valid": model_ok,
            "error": "\n".join(briefs_meta["errors"]) if briefs_meta["errors"] else None,
            "started": ms_to_iso(briefs_meta["start"]),
            "ended": ms_to_iso(briefs_meta["end"]),
            "duration_seconds": briefs_meta["wall_seconds"],
            "generation_seconds": briefs_meta["generation_seconds"],
            "tokens": briefs_meta["tokens"],
            "finish_state": briefs_meta["finish_state"],
            "timed_out": briefs_meta["timed_out"],
        }

    totals_record = {
        "input_tokens": total_in,
        "output_tokens": total_out,
        "reasoning_tokens": total_reason,
        "generation_seconds": round(total_gen, 3),
        "output_tokens_per_second": round(total_out / total_gen, 2) if total_gen else None,
        "calls": len(all_calls),
    }
    if args.briefs_file:
        totals_record["briefs_first_attempt_tokens"] = first_attempt_tokens

    run_data = {
        "run_id": args.run_id,
        "model_id": args.model,
        "model": model_meta,
        "opencode_version": version,
        "agent": "page",
        "parallel": args.parallel,
        "page_timeout_seconds": args.page_timeout,
        "frame_prompts": {
            "briefs": briefs_template,
            "page": page_template,
        },
        "run_started": run_started_iso,
        "run_ended": run_ended_iso,
        "duration_seconds": total_sec,
        "status": "ok" if model_ok else "briefs_invalid",
        "briefs": briefs_record,
        "totals": totals_record,
        "pages": pages,
    }

    # Copy deliverables out of the isolated work directory.
    run_dir.mkdir(parents=True, exist_ok=True)
    if args.briefs_file:
        if model_ok and briefs_path.is_file():
            shutil.copy2(briefs_path, run_dir / "briefs.json")
        if workdir_original is not None and workdir_original.is_file():
            shutil.copy2(workdir_original, run_dir / "briefs.original-invalid.json")
    elif briefs_path.is_file():
        shutil.copy2(briefs_path, run_dir / "briefs.json")
    for p in pages:
        name = f"{p['n']:03d}-{p['slug']}"
        for ext in ("html", "txt"):
            src = workdir / f"{name}.{ext}"
            if src.is_file():
                shutil.copy2(src, run_dir / f"{name}.{ext}")

    (run_dir / "run.json").write_text(
        json.dumps(run_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if not model_ok:
        print(f"[{args.model}] stopped after invalid briefs. run.json written.", flush=True)
        return 1
    print(f"[{args.model}] done -> {run_dir}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
