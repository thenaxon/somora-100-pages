#!/usr/bin/env python3
"""Render static overview, run and page galleries from public data."""

import argparse
import html
import json
from pathlib import Path

CSS = """
:root{color-scheme:dark;font:16px/1.55 system-ui,sans-serif;background:#141617;color:#eeefed}
*{box-sizing:border-box}body{margin:0}main{max-width:76rem;margin:auto;padding:2rem clamp(1rem,4vw,3rem) 4rem}
a{color:#abd2ff}a:focus-visible,summary:focus-visible{outline:2px solid #abd2ff;outline-offset:4px}
h1{font-size:clamp(2rem,5vw,3.8rem);line-height:1.04;margin:.7em 0 .35em;letter-spacing:-.04em}
h2{font-size:1.2rem;margin:.5rem 0}p{margin:.5rem 0 1rem}.muted{color:#b9bfbe}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:1rem}
.runs{grid-template-columns:repeat(auto-fit,minmax(min(100%,24rem),1fr))}
.card{background:#1d2121;border:1px solid #393e3d;border-radius:.75rem;overflow:hidden}
.card a{display:block;color:inherit;text-decoration:none;height:100%}.card a:hover h2{text-decoration:underline}
.copy{padding:1rem}.shot{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top;background:#272b2c}
.placeholder{display:grid;place-items:center;color:#b9bfbe}.status{color:#ffc991}.ok{color:#b9e2c6}
dl{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.3rem 1rem;margin:0}dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
iframe{width:100%;height:clamp(25rem,70vh,56rem);background:white;border:1px solid #393e3d;border-radius:.75rem}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#1d2121;padding:1rem;border-radius:.75rem}
footer{margin-top:2rem;color:#b9bfbe}li{overflow-wrap:anywhere}
"""


def esc(value):
    return html.escape(str(value))


def link(path, label):
    return f'<a href="{esc(path)}">{esc(label)}</a>'


def document(title, body):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title><style>{CSS}</style></head>
<body><main>{body}</main></body></html>
"""


def facts(pairs):
    return "<dl>" + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in pairs) + "</dl>"


def overview_html(rows, duration):
    cards = []
    for row in rows:
        href = f"runs/{row['run_id']}/index.html"
        tokens = row["tokens"]
        stats = facts([
            ("Pages OK", f"{row['pages_ok']}/{row['pages_total']}"),
            ("Console errors", row["console_errors"]),
            ("JavaScript exceptions", row["page_errors"]),
            ("Wall time", duration(row["duration_seconds"])),
            ("Input tokens", f"{tokens['in']:,}"),
            ("Output tokens", f"{tokens['out']:,}"),
            ("Reasoning tokens", f"{tokens['reasoning']:,}"),
        ])
        cards.append(f"""<article class="card"><a href="{esc(href)}"><div class="copy">
<h2>{esc(row['model'])}</h2><p class="muted">{esc(row['config'])} · {esc(row['protocol'])}</p>
{stats}</div></a></article>""")
    return document("Somora · 100 HTML Pages", f"""<h1>100 HTML Pages</h1>
<p class="muted">Each model writes its own briefs, then builds one standalone HTML page per brief.</p>
<div class="grid runs">{''.join(cards)}</div>
<footer>{link('leaderboard.json', 'Leaderboard data')} · {link('METHODOLOGY.md', 'Methodology')}</footer>""")


def detail_html(page, check, description):
    title = page["title"]
    preview = '<p class="status">HTML page missing.</p>'
    if page["html"]:
        preview = (f'<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" '
                   f'src="../{esc(page["html"])}" title="{esc(title)}"></iframe>')
    details = [
        ("HTML structure", "Pass" if page["valid"] else "Fail"),
        ("Screenshot", "Available" if check["screenshot_ok"] else "Unavailable"),
        ("Console errors", page["console_error_count"]),
        ("JavaScript exceptions", page["page_error_count"]),
        ("Network attempted", "Yes" if page["network_attempted"] else "No"),
        ("Blank screenshot", {True: "Yes", False: "No", None: "Unknown"}[check["body_empty"]]),
        ("HTML bytes", page["size_bytes"]),
        ("Retried", "Yes" if page["retried"] else "No"),
    ]
    messages = [*check["console_errors"], *check["page_errors"]]
    if check["error"]:
        messages.append(check["error"])
    if page["retry_note"]:
        messages.append(page["retry_note"])
    if page["runner_issue"]:
        messages.append(page["runner_issue"])
    diagnostics = "<ul>" + "".join(f"<li>{esc(message)}</li>" for message in messages) + "</ul>" if messages else ""
    return document(title, f"""<nav>{link('../index.html', '← Run gallery')}</nav>
<h1>{esc(title)}</h1>{preview}
<h2>Brief</h2><pre>{esc(page['prompt'])}</pre>
<h2>Model description</h2><pre>{esc(description or 'Description missing.')}</pre>
<h2>Checks</h2>{facts(details)}{diagnostics}""")


def render_run(directory, run, checks):
    details_dir = directory / "details"
    details_dir.mkdir(exist_ok=True)
    by_number = {item["n"]: item for item in checks["pages"]}
    cards = []
    for page in run["pages"]:
        name = f"{page['n']:03d}-{page['slug']}"
        description = (directory / page["description"]).read_text(encoding="utf-8") if page["description"] else None
        detail = detail_html(page, by_number[page["n"]], description)
        (details_dir / f"{name}.html").write_text(detail, encoding="utf-8")
        if page["thumbnail"]:
            shot = f'<img class="shot" loading="lazy" src="{esc(page["thumbnail"])}" alt="">'
        else:
            label = "Screenshot unavailable" if page["html"] else "Page missing"
            shot = f'<div class="shot placeholder">{label}</div>'
        status = "OK" if page["ok"] else "Check failed"
        cards.append(f"""<article class="card"><a href="details/{esc(name)}.html">{shot}
<div class="copy"><h2>{esc(page['title'])}</h2>
<p class="{'ok' if page['ok'] else 'status'}">{status}{' · Retried' if page['retried'] else ''}</p>
</div></a></article>""")
    label = run["model"]["label"]
    notes = "".join(f'<p class="muted">{esc(note)}</p>' for note in run["notes"])
    gallery = document(label, f"""<nav>{link('../../index.html', '← All runs')}</nav>
<h1>{esc(label)}</h1>
<p class="muted">{esc(run['config'])} · {esc(run['protocol'])} · {sum(p['ok'] for p in run['pages'])}/{len(cards)} pages OK</p>
{notes}<div class="grid">{''.join(cards)}</div>
<footer>{link('run.json', 'Run data')} · {link('checks.json', 'Checks data')} · {link('RUN.md', 'Run notes')}</footer>""")
    (directory / "index.html").write_text(gallery, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    directory = parser.parse_args().run
    render_run(directory, *[json.loads((directory / name).read_text(encoding="utf-8"))
                            for name in ("run.json", "checks.json")])
