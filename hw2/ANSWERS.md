# Homework 2 — answers

Run: 2026-12-14. Judge model: `zai-org/GLM-5.3-Flash` (MODEL_NAME), no fallback.

| Q | Answer | Source |
|---|---|---|
| Q1 | **3** — `start_endpoint` → `generate_image` → `stop_endpoint`; Endpoint run 265 s (RUNNING after 155 s) | `03-gpu-tools.ipynb`, section 1 |
| Q2 | **4** — the 6-prompt call got `ModelRetry`, the agent retried with 4, one Job (COMPLETED) | `03-gpu-tools.ipynb`, section 2 |
| Q3 | **$0.03** — Job 231 s × $2.07/h = $0.133, / 4 images = $0.0333 per image | `03-gpu-tools.ipynb`, section 2 |
| Q4 | **2** — `02-first-image.png` PASS, `h100_k01_illustration.png` PASS (the corner signature is no longer forbidden), `2b_gift_under_stars.webp` RETRY (person) | `04-judge-loop.ipynb`, Q4 cell |
| Q5 | **15** of 15 match the reference | `04-judge-loop.ipynb`, Q5 cell |
| Q6 | **2** reviews (both RETRY), `card.clips = None`: no video | `04-judge-loop.ipynb`, Q6 cell |

## Notes

- Section 2 comparison: GLM-5.3-Flash 3/3, Nemotron-3.5-Super-VL 3/3, MiniMax-M3.1-Flash `error` on all three (not available on Token Factory for this key).
- Q4 shows the judge only checks what the brief says: drop "no letters / no logos" and the signed image passes.
- Q6: after the batch cap, the agent tried a second batch, got "Stop", and correctly reported why there's no video.
