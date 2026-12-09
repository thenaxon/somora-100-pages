# DeepSeek V4.1 Flash

Configuration **high** · Protocol [v1](../../METHODOLOGY.md)

- Hardware · 4× NVIDIA RTX PRO 6000 Blackwell Max-Q
- Engine · vLLM (tensor parallelism 4)
- Recipe · flash-v41-1017-moet
- Weights and quantization · Original DeepSeek weights (FP8), NVFP4 KV cache
- Context · 700000 tokens
- Reasoning effort · high
- Response limit · 131072 tokens
- Thinking budget · 65536
- Sampling · Unrecorded
- OpenCode · 1.19.6
- Parallel page sessions · 2
- Start · 2026-12-08T15:05:36+01:00
- End · 2026-12-08T20:58:11+01:00
- Wall time · 5h 52m
- Tokens · 2,657,283 input, 1,885,334 output, 7,068,444 reasoning
- HTML files · 100/100
- Pages OK · 99/100

[Public model card or weights](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017)

The thinking cap applies per response. The combined cap covers reasoning and the answer.

## Run notes

- Retried once after the model server was unavailable from 20:27 to 20:33 local time. Another job exhausted system memory, and the first attempt produced no result.

## Pages with failures or retries

- [051-population-peaks](details/051-population-peaks.html) · Check failed
- [087-nocturne-watches](details/087-nocturne-watches.html) · Retried
- [088-cloudseed](details/088-cloudseed.html) · Retried
- [089-specimen-9](details/089-specimen-9.html) · Retried
- [090-breathing-room](details/090-breathing-room.html) · Retried
- [091-window-seat](details/091-window-seat.html) · Retried
- [092-static-garden](details/092-static-garden.html) · Retried

[Gallery](index.html) · [Run data](run.json) · [Browser checks](checks.json)
