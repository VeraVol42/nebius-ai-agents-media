# Homework 1 — answers (Imugi)

Run: 2026-12-07, `runs/20261207T202324Z/` (10 PNG + metrics.json + contact_sheet.png)
Prompt: `imugi_prompt.txt`, the same prompt for all 10 assets, seeds 1–10.

**Q1.** Imugi is a mascot: a cute purple baby dragon in kawaii chibi pixel-art style, made for a cozy fantasy RPG look. I chose it because a mascot needs to look the same in every scene, so it's a good test of how consistent an open model can be. I want to keep the same character for Homework 3.

**Q2.** Sana 1.6B — `Efficient-Large-Model/Sana_1600M_1024px_diffusers` (Nebius cookbook template), 1024×1024, 20 steps, guidance 4.5

**Q3.** Image

**Q4.** Endpoint

**Q5.** L40S (`gpu-l40s-a`, 1gpu-8vcpu-32gb, preemptible, eu-north1)

**Q6.** 2.46 s (median of 10, measured from the laptop, network included; first asset 6.3 s warm-up)

**Q7.** $0.00056 per asset at N = 1000

## Cost breakdown (lesson 05 method)

| | Value |
|---|---|
| Price | $0.76/h compute, preemptible L40S (console estimate; disk $0.05/h excluded) |
| Startup (provisioning → server started, from endpoint logs) | 135.9 s |
| Model load ("ready in 48.4s" in logs) | 48.4 s |
| Fixed time per run | 184.3 s → F = $0.0389 |
| Median generation | 2.46 s → c = $0.000519 |
| Cost per asset, N = 1 / 10 / 100 / 1000 | $0.0394 / $0.0044 / $0.00091 / **$0.00056** |

## Observations

- Same prompt, different seed → a different dragon each time: horn colour, horn shape, wing size and tail change. A prompt describes a character; it doesn't fix it.
- Sana mostly draws smooth vector-cartoon style; real pixel-art edges show up in only 2 of 10.
- Closest to the description: seeds 3, 5, 6, 8 (cream horns, pink wings, peach belly, rosy cheeks).

## LinkedIn post

```text
Completed Module 1 of Production AI Agents for Generative Media!

I ran Sana 1.6B on Nebius Serverless AI (preemptible L40S Endpoint) and generated 10 versions of Imugi, a kawaii baby-dragon mascot (attached).
It takes 2.46 s to generate one 1024×1024 image (median of 10).
At 1000 assets, one costs about $0.00056.

The idea: a mascot has to look the same everywhere, so I used one prompt with 10 seeds to see how consistent an open model is. Answer: not very! Every seed gives a different dragon (horns, wings, tail), and the "pixel art" mostly comes out as smooth cartoon. Next step: reference images or a LoRA to lock the character in.

Cost lesson: startup (136 s) + model load (48 s) cost as much as 75 generations, so batching is everything.

My code: https://github.com/VeraVol42/nebius-ai-agents-media/tree/main/hw1

@DataTalksClub @Nebius
```

## How to run

1. Create a Sana Endpoint from the [Nebius Serverless AI cookbook template](https://console.nebius.com/serverless/endpoint/create?template=sana) with bearer-token auth.
2. Right after you start it:
   ```
   python run_hw1.py --url https://<your-endpoint-url> --gpu L40S --price-per-hour 0.76 --prompt-file imugi_prompt.txt
   ```
   Paste the token when asked. Stdlib only (uses `certifi` if installed).
3. Stop the Endpoint when the script says so.

![Imugi, 10 seeds](runs/20261207T202324Z/contact_sheet.png)
