# Homework 3 — Factory Scale Challenge (Imugi)

Imugi, the purple baby dragon from [Homework 1](../hw1/), tries out a gift from each of the 200 orders.
Sana 1.6B, 512×512, Spot H100 Jobs in eu-north1. Run: 2026-12-21, `hw3-imugi-200`.

![Accepted pictures](accepted_sample.png)

## Answers

| Q | Answer | Source |
|---|---|---|
| Q1 | **22.19** minutes, first submission to last review | `summary.json` → `actual_wall_min` |
| Q2 | **4** Spot Jobs at the same time | `peak_parallel_jobs`, confirmed by the Jobs' start and finish times |
| Q3 | **$2.29** = $2.27 GPU + $0.013 judge | `total_cost_usd`; $1.90 per H100-hour, the live Spot price at launch |
| Q4 | **0** pictures drawn again | `regenerated_count` |

## Limits, chosen before launch

| Limit | Value | Result |
|---|---|---|
| Budget | $3.50 | $2.29 |
| Deadline | 60 min | 22 min |
| Judge pass rate | at least 25%, checked after each group | 101 of 200 (50.5%) |

The 25% floor comes from an 8-picture pilot, where 3 passed (38%). It should stop a broken prompt, not a weak one.

## What happened

- **Planned interruption.** `g1-first` drew k01–k05, then waited (the course's `pause_worker.py`) until it was cancelled.
  `g1-resume` got only the other 20 IDs and drew exactly those. The five original PNGs kept their SHA-256.
- **A real one too.** Nebius preempted `g4` while Sana was loading, before any picture. `g4-retry1` redid all 25 orders.
  Its lost time is in the cost.
- 10 Jobs in total: 8 groups and 2 replacements. All 200 PNGs were downloaded again and decoded after the run.

## What I'd change

- **200 orders gave only 102 different pictures.** The prompt used just the first item on each wishlist, and the worker
  has one fixed seed, so two children who want a tiara got the same file. The 101 passes are 51 different pictures.
  Using the whole wishlist or a seed per order would fix it.
- **Fake signatures.** Many rejections mention words, logos or signatures: Sana scribbles one in the corner even though the prompt says "no text".
- Small or unusual gifts (jump rope, tackle box) often come out as something else.

## Not in the $2.29

The pilot Job (about $0.22), disks, storage and any discounts. The cost is an estimate from Job creation to finish; check Billing → Usage.

## Files

- `prepare_orders.py` → `orders.csv`: the course's 200 orders with wish, greeting and prompt
- `run_hw3.py`: queue, limits, interruption, recovery, judge
- `summary.json`: the homework template; `evidence.json`: Job times, fingerprints and every verdict
- `contact_sheet.png`: all 200 pictures

`run_hw3.py` needs a checkout of the [course repo](https://github.com/DataTalksClub/production-ai-agents-for-media-generation),
the Nebius CLI and S3 credentials:

```bash
COURSE_REPO=... BUCKET=... NEBIUS_API_KEY=... SPOT_RATE=1.90 python run_hw3.py
```

## LinkedIn post

```text
Completed Module 3 of Production AI Agents for Generative Media!

I generated 200 illustrations of Imugi, my baby dragon, on Nebius Serverless AI, with 4 Spot Jobs running at once.
The run took 22 minutes and cost about $2.29, including recovery.
I interrupted one Job. Its replacement drew 20 missing pictures and redrew 0 previously saved pictures. Then Nebius preempted another Job for real, and the queue recovered that one too.

Lesson learned: 200 orders gave only 102 different pictures. Same gift + same seed = same dragon. Next time, a seed per order.

My code: https://github.com/VeraVol42/nebius-ai-agents-media/tree/main/hw3

@DataTalksClub @Nebius
```
