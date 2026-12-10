# Amazon Ergo 1.1T

Configuration **default** · Protocol [v1](../../METHODOLOGY.md)

- Hardware · 4x NVIDIA RTX PRO 6000 Blackwell (Cerebro)
- Engine · vLLM (spark-ergo fork) with DSpark speculative decoding
- Recipe · somora-Ergo-1.1T-4x-RTX-PRO-6000
- Weights and quantization · EXL3 2.5 bpw (target) + DSpark 4-bit draft
- Context · 500000 tokens
- Reasoning effort · Unrecorded
- Response limit · 131072 tokens
- Thinking budget · No separate cap recorded
- Sampling · Unrecorded
- OpenCode · 1.19.6
- Parallel page sessions · 1
- Start · 2026-12-09T21:26:23+01:00
- End · 2026-12-10T11:10:54+01:00
- Wall time · 13h 44m
- Tokens · 373,951,205 input, 3,267,719 output, 2,296,214 reasoning
- HTML files · 95/100
- Pages OK · 85/100

[Public recipe](https://github.com/thenaxon/somora-Ergo-1.1T-4x-RTX-PRO-6000)

Thinking on (model default). No separate thinking cap; the combined cap covers reasoning and the answer.

## Run notes

- The run started on 2026-12-09 at 14:11 local time with 4 parallel page sessions through a LiteLLM proxy. Dropped streams left orphaned generations running on the model server, which starved the live sessions; the run was stopped after 36 pages had been attempted.
- The 19 pages that already had an HTML file from that first part were kept unchanged. Their timings and tokens come from the original OpenCode logs and reflect the slower, shared server.
- All other pages were built from 2026-12-09 21:26 one at a time (1 parallel session) directly against the vLLM server. This includes the 17 pages that had been attempted in the first part without producing an HTML file; they got a second attempt under the corrected setup. All remaining pages had exactly one attempt. The reported wall time covers this second part only.
- The briefs were written by the model once, at the start of the first part, and reused unchanged.

## Pages with failures or retries

- [006-recursive-cathedral](details/006-recursive-cathedral.html) · Check failed
- [019-seismotone](details/019-seismotone.html) · Check failed
- [028-deep-blue-postal](details/028-deep-blue-postal.html) · Check failed
- [030-concrete-botany](details/030-concrete-botany.html) · HTML missing
- [032-mirror-mines](details/032-mirror-mines.html) · HTML missing
- [038-puddle-parliament](details/038-puddle-parliament.html) · HTML missing
- [045-packrat](details/045-packrat.html) · Check failed
- [050-local-lens](details/050-local-lens.html) · Check failed
- [052-one-tree-nine-lives](details/052-one-tree-nine-lives.html) · Check failed
- [054-waggle](details/054-waggle.html) · HTML missing
- [061-slime-census](details/061-slime-census.html) · Check failed
- [075-ascii-estuary](details/075-ascii-estuary.html) · Check failed
- [076-punctuation-riot](details/076-punctuation-riot.html) · Check failed
- [083-hotel-mnemosyne](details/083-hotel-mnemosyne.html) · Check failed
- [095-dream-transit-map](details/095-dream-transit-map.html) · HTML missing

[Gallery](index.html) · [Run data](run.json) · [Browser checks](checks.json)
