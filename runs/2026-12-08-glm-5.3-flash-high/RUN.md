# GLM 5.3 Flash

Configuration **high** · Protocol [v1](../../METHODOLOGY.md)

- Hardware · 2× ASUS Ascent GX10 (NVIDIA GB10)
- Engine · TensorFold recipe 1104 with DFlash2
- Recipe · glm-53-flash
- Weights and quantization · EXL3 4.0 bpw
- Context · 1048576 tokens
- Reasoning effort · high
- Response limit · 131072 tokens
- Thinking budget · No separate cap recorded
- Sampling · Unrecorded
- OpenCode · 1.19.6
- Parallel page sessions · 4
- Start · 2026-12-08T16:45:27+01:00
- End · 2026-12-09T05:31:15+01:00
- Wall time · 12h 45m
- Tokens · 3,376,648 input, 863,630 output, 2,012,052 reasoning
- HTML files · 97/100
- Pages OK · 91/100

[Public model card or weights](https://huggingface.co/zai-org/GLM-5.3-Flash)

TensorFold applied only the combined response limit in this run.

## Run notes

- GLM wrote the briefs in its first attempt. Two unescaped quotation marks in brief 67 made the JSON invalid. The team escaped those two marks before page generation.
- Page 064’s example email placeholder was redacted in the exported HTML. The screenshot and browser checks are from the original output.

## Pages with failures or retries

- [023-compare-convert-kitchen](details/023-compare-convert-kitchen.html) · Check failed
- [047-collision-music-balls](details/047-collision-music-balls.html) · Check failed
- [050-hopscotch-grid-game](details/050-hopscotch-grid-game.html) · HTML missing
- [052-clockwork-mechanism-exploded](details/052-clockwork-mechanism-exploded.html) · Check failed
- [071-speedrun-editorial-essay](details/071-speedrun-editorial-essay.html) · HTML missing
- [076-glass-armonica-bowls](details/076-glass-armonica-bowls.html) · Check failed
- [077-chess-problem-study](details/077-chess-problem-study.html) · HTML missing
- [083-sunset-gradient-lab](details/083-sunset-gradient-lab.html) · Check failed
- [087-island-biogeography-game](details/087-island-biogeography-game.html) · Check failed

[Gallery](index.html) · [Run data](run.json) · [Browser checks](checks.json)
