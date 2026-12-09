# Methodology

## Protocol v1

1. Ask each model for 100 creative briefs using the same frame prompt and count.
2. Submit each brief to the same model using a fresh OpenCode session and the page frame prompt. The model writes one standalone HTML5 file and one text description. The shared agent configuration denies shell, web fetch and external directory access.
3. Allow one scheduled attempt per page. Archive incomplete work and failed attempts in the results. The historical infrastructure exception and the GLM brief-file repair are recorded in the affected run notes.
4. Open each available HTML file using offline Chromium at 1440 × 900. Wait for the load event and three seconds, capture a full-page screenshot, and record console errors, uncaught JavaScript exceptions and intercepted non-file requests. The screenshot heuristic flags almost uniform luminance. Archived thumbnails are resized to at most 1,440 pixels wide and stored as WebP.

## Success criteria

A page counts as OK when HTML and its text description exist, the HTML passes the exporter's structural check, the screenshot exists and is not flagged as blank, and the browser recorded zero console errors, uncaught JavaScript exceptions, intercepted network attempts or screenshot errors. The structural check requires an HTML doctype and a body element, with no external validator involved. Browser checks cover loading and the observation window. Runtime behavior after interaction and responsive layout are outside this metric.

The leaderboard counts console error events and uncaught JavaScript exceptions separately. Generation and token totals come from OpenCode. Wall time uses each source run’s recorded start and end interval. DeepSeek’s retry tokens are included in totals and its retries happened after the recorded wall interval. GLM’s original brief-generation tokens appear separately in its run data because the source totals start with the page-generation run.

## Initial run settings

All initial runs used OpenCode 1.19.6, a 5,400-second page time limit and a 131,072-token combined response limit. Devices, engines, quantization and context are recorded in each run. Sampling values were not recorded for these runs.

| Model | Reasoning effort | Thinking cap | Parallel page sessions |
| --- | --- | ---: | ---: |
| DeepSeek V4.1 Flash | high | 65,536 | 2 |
| GLM 5.3 Flash | high | No separate cap | 4 |
| Qwen4 35B-A3B | high | 65,536 | 2 |
| Qwen3.8 Flash Next | xhigh | 65,536 | 2 |

## Brief-generation frame prompt

```text
You are taking part in an experiment called "100 HTML Files".

Your task in this step: invent {COUNT} creative briefs for single-page web experiences. You will build them later, one by one, each as a single self-contained HTML file. Do not build any page now.

Make the collection as varied as you can. Mix genres: generative art, physics toys, editorial and magazine layouts, small games, useful little tools, data visualisations, interactive instruments, typographic pieces, simulations, fictional product or museum pages, and anything else you find worth building. Avoid repeating a concept, a palette or a layout idea. Choose subjects you find genuinely interesting, not the first idea that comes to mind.

Every brief must be complete and specific enough that a developer could build the page from it alone: concept, mood, palette with hex colours, typography (system font stacks only), layout, interaction and one signature effect.

Hard constraints that apply to every page, and that every brief must respect:
- one standalone HTML5 file, all CSS in one <style>, all JavaScript in one <script>
- no external resources of any kind: no CDN, no libraries, no web fonts, no external images, no network requests
- runs by double-click from the file system
- responsive from 320 px wide phones to large desktop screens

Write the result to a file named briefs.json in the current directory. It must be valid JSON: an array of exactly {COUNT} objects with these fields:
- "n": number from 1 to {COUNT}
- "slug": short kebab-case name, at most four words, lowercase ASCII
- "title": the title of the piece
- "prompt": the full creative brief as plain text

Write only briefs.json. When the file is written, you are done.
```

## Page-generation frame prompt

```text
You are taking part in an experiment called "100 HTML Files". This is piece {NNN} of your collection. You wrote the brief yourself earlier. Build it now.

TITLE: {TITLE}

BRIEF:
{PROMPT}

Requirements that apply to every page of the collection:
- one standalone HTML5 file, all CSS in one <style>, all JavaScript in one <script>
- no external resources of any kind: no CDN, no libraries, no web fonts, no external images, no network requests
- runs by double-click from the file system
- responsive from 320 px wide phones to large desktop screens
- aim high: distinctive art direction, real motion or interaction, careful detail

Write exactly two files in the current directory:
1. {NNN}-{SLUG}.html — the page
2. {NNN}-{SLUG}.txt — plain text with these sections: TITLE, DESCRIPTION (two to four sentences on what you built), TECHNIQUES (the main visual and technical means), INTERACTION (how to use it)

Do not read or change any other file. You have one attempt. When both files are written, you are done.
```
