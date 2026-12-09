#!/usr/bin/env python3
"""Screenshot every page of a run offline in Chromium and record checks.

Usage:
    uv run --no-project --with playwright --with pillow harness/shots.py /path/to/private/runs/smoke
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

SYSTEM_CHROMIUM = Path("/usr/bin/chromium")


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def find_chromium():
    if SYSTEM_CHROMIUM.is_file():
        return str(SYSTEM_CHROMIUM)
    return None


def is_almost_uniform(image_path):
    try:
        with Image.open(image_path) as img:
            gray = img.convert("L")
            stat = ImageStat.Stat(gray)
            stddev = stat.stddev[0] if stat.stddev else 0.0
            lo, hi = gray.getextrema()
            return bool(stddev < 2.0 and (hi - lo) < 12)
    except Exception:
        return None


def check_page(context, page_path, shot_path):
    result = {
        "screenshot_ok": False,
        "console_errors": [],
        "page_errors": [],
        "blocked_requests": [],
        "body_empty": None,
        "document_title": None,
        "error": None,
        "screenshot_size_bytes": 0,
    }
    page = context.new_page()
    page.on("console", lambda msg: result["console_errors"].append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: result["page_errors"].append(str(exc)))
    page.on("dialog", lambda dialog: dialog.dismiss())

    def route_handler(route):
        url = route.request.url
        if url.startswith("file://"):
            route.continue_()
        else:
            result["blocked_requests"].append(url)
            route.abort()

    page.route("**/*", route_handler)

    try:
        uri = page_path.resolve().as_uri()
        page.goto(uri, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        result["document_title"] = page.title()
        page.screenshot(
            path=str(shot_path),
            type="jpeg",
            quality=80,
            full_page=True,
            timeout=30000,
        )
        result["screenshot_ok"] = True
        result["screenshot_size_bytes"] = shot_path.stat().st_size
        result["body_empty"] = is_almost_uniform(shot_path)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"[:2000]
    finally:
        try:
            page.close()
        except Exception:
            pass
    return result


def process_model(model_dir, with_playwright):
    run_path = model_dir / "run.json"
    if not run_path.is_file():
        return None
    run = json.loads(run_path.read_text(encoding="utf-8"))
    thumbs_dir = model_dir / "thumbs"
    thumbs_dir.mkdir(exist_ok=True)

    checks = {
        "model_id": run.get("model_id", model_dir.name),
        "generated_at": now_iso(),
        "pages": [],
    }

    context = with_playwright["context"]
    for entry in run.get("pages", []):
        n = entry["n"]
        slug = entry["slug"]
        name = f"{n:03d}-{slug}"
        html_path = model_dir / f"{name}.html"
        shot_path = thumbs_dir / f"{name}.jpg"
        print(f"[{run.get('model_id', model_dir.name)}] {name} ...", flush=True)

        if not html_path.is_file():
            checks["pages"].append({
                "n": n, "slug": slug, "title": entry.get("title"),
                "screenshot": f"thumbs/{name}.jpg",
                "screenshot_ok": False,
                "console_errors": [], "page_errors": [],
                "blocked_requests": [], "body_empty": None,
                "document_title": None,
                "error": "HTML file missing",
            })
            continue

        res = check_page(context, html_path, shot_path)
        res.update({
            "n": n,
            "slug": slug,
            "title": entry.get("title"),
            "screenshot": f"thumbs/{name}.jpg",
        })
        checks["pages"].append(res)

    (model_dir / "checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return checks


def main():
    ap = argparse.ArgumentParser(description="Screenshot run pages offline and record checks.")
    ap.add_argument("run_directory", type=Path, help="directory containing raw model runs")
    ap.add_argument("--model", help="only this model id (default: all in the run)")
    args = ap.parse_args()

    run_root = args.run_directory
    if not run_root.is_dir():
        raise SystemExit(f"No such run: {run_root}")

    if args.model:
        model_dirs = [run_root / args.model]
        if not model_dirs[0].is_dir():
            raise SystemExit(f"No such model directory: {model_dirs[0]}")
    else:
        model_dirs = sorted(p for p in run_root.iterdir() if p.is_dir())

    with sync_playwright() as pw:
        launch_kwargs = {"headless": True}
        chromium = find_chromium()
        if chromium:
            launch_kwargs["executable_path"] = chromium
        browser = pw.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            bypass_csp=True,
        service_workers="block",
            offline=True,
        )
        try:
            for model_dir in model_dirs:
                process_model(model_dir, {"context": context})
        finally:
            context.close()
            browser.close()
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
