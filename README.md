# Somora · 100 HTML Pages

Four local models each wrote 100 creative briefs from the same frame prompt, then built one self-contained HTML file per brief. Each page got a fresh OpenCode session and one scheduled attempt. We made no manual fixes to the page implementations. Broken or missing pages remain visible and count toward the total. The [methodology](METHODOLOGY.md) records the historical exceptions and includes both frame prompts verbatim.

Chromium opened each available page offline at a 1440 × 900 viewport, captured a screenshot, and recorded console errors and uncaught JavaScript exceptions. Open [index.html](index.html) directly in a browser to browse the runs. Each gallery links to the original brief, the model’s description, the checks, and an interactive sandboxed preview.

## Leaderboard

<!-- leaderboard:start -->
| Run | Config | Pages OK | Console errors | JS exceptions | Wall time | Input | Output | Reasoning |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [DeepSeek V4.1 Flash](runs/2026-12-08-deepseek-v4.1-flash-high/index.html) | `high` | 99/100 | 0 | 2 | 5h 52m | 2,657,283 | 1,885,334 | 7,068,444 |
| [GLM 5.3 Flash](runs/2026-12-08-glm-5.3-flash-high/index.html) | `high` | 91/100 | 0 | 6 | 12h 45m | 3,376,648 | 863,630 | 2,012,052 |
| [Qwen3.8 Flash Next](runs/2026-12-08-qwen3.8-flash-next-xhigh/index.html) | `xhigh` | 93/100 | 0 | 8 | 16h 23m | 71,490,839 | 1,582,766 | 1,730,944 |
| [Qwen4 35B-A3B](runs/2026-12-08-qwen4-35b-high/index.html) | `high` | 97/100 | 0 | 3 | 7h 05m | 15,516,736 | 925,997 | 1,935,464 |
| [Amazon Ergo 1.1T](runs/2026-12-09-amazon-ergo-default/index.html) | `default` | 85/100 | 117 | 9 | 13h 44m | 373,951,205 | 3,267,719 | 2,296,214 |
<!-- leaderboard:end -->

The table reports execution checks by run date and ID. It contains no scores for design quality or creativity.

## Add a run

Use an existing raw run directory containing `run.json`, `checks.json`, and its generated files and JPEG screenshots. The run ID must use `<date>-<model-id>-<config-slug>`, with the date taken from the run start. Use a distinct configuration slug when settings change.

```sh
uv run --no-project --with pillow harness/export_run.py \
  --src ../100-htmls/runs/full-100/deepseek-v4.1-flash \
  --run-id 2026-12-08-deepseek-v4.1-flash-high --config-slug high
```

The example shows the source format and names an already archived run. Export to a new run ID to add data. The exporter copies the outputs, converts screenshots to WebP, cleans the run data, checks publication hygiene, and regenerates the overview, leaderboard and this table. It accepts known legacy model metadata and forward-compatible sources with English metadata. Use `--metadata` for English model details, `--notes` for an English JSON array documenting source exceptions, and `--retry-note` to explain retries. Unknown provenance fields are kept as JSON null when unavailable.

To collect new raw results, run `python3 harness/run_model.py --help` and use the pinned protocol in `protocol/v1/`. The runner reads the endpoint and optional credential from `EXPERIMENT_BASE_URL` and `EXPERIMENT_API_KEY`, and writes raw material outside this checkout. Supply a model metadata JSON object keyed by model ID. Entries use the same fields as the public `model` object, with the provider’s configured model ID as the key. Use `--opencode-config` for a configuration outside the four pinned model settings. Run `uv run --no-project --with playwright --with pillow harness/shots.py PATH_TO_PRIVATE_RUN_DIRECTORY` to collect screenshots and browser checks before exporting. Use `python3 harness/build_index.py` to rebuild the global index from existing public run data.

## Credits

Inspired by [Mia’s 100 HTML Files experiment](https://mia-ai.net/lab/experiments/100-htmls). The run harness code is MIT-licensed. The galleries credit each model for its generated pages.
