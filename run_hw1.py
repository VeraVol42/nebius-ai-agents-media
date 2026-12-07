"""Homework 1: 10 assets in one run on a Nebius Sana Endpoint, timed and costed as in lesson 05.

Idea: cover art for "Drum n Harp" (celtic harp + drum covers), ten scenes in one style.

Usage (run it right after clicking Create on the Endpoint):
    $env:BASE_URL = "https://..."; $env:TOKEN = "..."   # never commit the token
    python run_hw1.py --gpu L40S --price-per-hour 1.xx [--created-at 2026-12-06T21:40:00Z]
or let it read the spot price:  --platform gpu-h100-sxm --region eu-north1

Stdlib only. Writes runs/<timestamp>/asset-XX.png and metrics.json.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
import ssl
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()

MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"
STYLE = (
    "album cover art, moody cinematic lighting, deep teal and amber palette, "
    "painterly digital illustration, highly detailed, no people, no text, no letters"
)
SCENES = [
    "an ornate celtic harp and a frame drum on a mossy stone circle at dawn, mist rolling over green hills",
    "a celtic harp with glowing circuit-board knotwork strings next to a frame drum in a dark server room",
    "a celtic harp and a bodhran drum on a cliff above a stormy sea, lightning on the horizon",
    "a celtic harp made of neon light and a frame drum floating in deep space among nebulae",
    "a wooden celtic harp and a drum in an ancient library, candles and floating holographic equations",
    "a celtic harp and a frame drum under the northern lights on a snowy fjord shore",
    "a celtic harp and a drum in a cyberpunk alley with rain and neon reflections",
    "a celtic harp entwined with oak roots and a frame drum in an enchanted forest with fireflies",
    "a celtic harp and a frame drum on a retro synthwave grid with a giant setting sun",
    "a celtic harp and a frame drum inside a stone castle hall lit by a roaring fireplace",
]
SEED, SIZE, STEPS, GUIDANCE = 7, "1024x1024", 20, 4.5


def call(base, token, route, body=None, timeout=300):
    headers = {"Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base.rstrip("/") + route, headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return json.load(r)


def wait_ready(base, token, deadline_s=1800):
    t0 = time.monotonic()
    while time.monotonic() - t0 < deadline_s:
        try:
            if call(base, token, "/v1/models", timeout=10).get("data"):
                return
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"HTTP {e.code}: wrong TOKEN")
            print(f"  not ready ({e.code}), {time.monotonic() - t0:.0f} s", flush=True)
        except (UnicodeError, ValueError) as e:  # bad URL/token: waiting won't help
            sys.exit(f"Bad BASE_URL or TOKEN: {e}")
        except Exception as e:  # DNS / connection refused while starting
            print(f"  not ready ({type(e).__name__}: {e}), {time.monotonic() - t0:.0f} s", flush=True)
        time.sleep(2)
    sys.exit("Endpoint not ready in time. STOP IT in the console.")


def spot_price(platform, region):
    with urllib.request.urlopen("https://api.nebius.cloud/billing/v1alpha1/spot-price", timeout=30, context=SSL_CTX) as r:
        for item in json.load(r)["items"]:
            if item["region"] == region and item["computeInstance"]["platform"] == platform:
                return float(item["price"]["value"]), item["effectiveTime"]
    sys.exit(f"No spot price for {platform} in {region}; pass --price-per-hour")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", required=True, help="L40S, H100, H200, RTX PRO 6000 ...")
    ap.add_argument("--price-per-hour", type=float, help="USD per hour the run paid")
    ap.add_argument("--platform", help="e.g. gpu-h100-sxm, to read the spot price")
    ap.add_argument("--region", help="e.g. eu-north1, to read the spot price")
    ap.add_argument("--created-at", help="Endpoint creation time, UTC ISO (from the console)")
    ap.add_argument("--url", help="Endpoint https URL (else BASE_URL env)")
    ap.add_argument("--prompt-file", help="One prompt for all 10 assets, seeds 1..10")
    a = ap.parse_args()

    import getpass
    base = a.url or os.environ.get("BASE_URL")
    token = os.environ.get("TOKEN") or input("Paste token and press Enter: ").strip()
    if not base or not token:
        sys.exit("Set BASE_URL and TOKEN environment variables")
    if not base.isascii() or not base.startswith("https://") or "ВАШ" in base:
        sys.exit(f"BASE_URL looks wrong: {base!r}. Paste the Endpoint's https URL from the console")
    if not token.isascii():
        sys.exit("TOKEN has non-ASCII characters; copy it again")
    if a.price_per_hour is not None:
        price, price_src = a.price_per_hour, "manual"
    elif a.platform and a.region:
        price, eff = spot_price(a.platform, a.region)
        price_src = f"spot API {a.platform} {a.region}, effective {eff}"
    else:
        sys.exit("Pass --price-per-hour, or --platform and --region")

    script_start = dt.datetime.now(dt.timezone.utc)
    t_ref = (dt.datetime.fromisoformat(a.created_at.replace("Z", "+00:00"))
             if a.created_at else script_start)
    print(f"Waiting for {base} ...")
    wait_ready(base, token)
    ready_at = dt.datetime.now(dt.timezone.utc)
    fixed_s = (ready_at - t_ref).total_seconds()  # startup + image pull + model load
    print(f"Ready after {fixed_s:.1f} s (from {'Create' if a.created_at else 'script start'})")

    out = Path(__file__).parent / "runs" / script_start.strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    latency, assets = [], []
    if a.prompt_file:
        one = Path(a.prompt_file).read_text(encoding="utf-8").strip()
        jobs = [(one, seed) for seed in range(1, 11)]
    else:
        jobs = [(f"{scene}, {STYLE}", SEED) for scene in SCENES]
    for i, (prompt, seed) in enumerate(jobs):
        body = {"model": MODEL, "prompt": prompt, "size": SIZE, "n": 1, "seed": seed,
                "response_format": "b64_json", "num_inference_steps": STEPS,
                "guidance_scale": GUIDANCE, "negative_prompt": ""}
        t0 = time.perf_counter()
        png = base64.b64decode(call(base, token, "/v1/images/generations", body)["data"][0]["b64_json"])
        latency.append(round(time.perf_counter() - t0, 4))
        path = out / f"asset-{i:02d}.png"
        path.write_bytes(png)
        assets.append({"file": path.name, "prompt": prompt, "seed": seed, "sha256": hashlib.sha256(png).hexdigest()})
        print(f"  asset {i}: {latency[-1]:.2f} s")
    end_at = dt.datetime.now(dt.timezone.utc)

    rate = price / 3600
    t_gen = statistics.median(latency)
    F, c = rate * fixed_s, rate * t_gen
    proj = {n: F / n + c for n in (1, 10, 100, 1000)}
    metrics = {
        "model": MODEL, "gpu": a.gpu, "mode": "endpoint",
        "settings": {"seed": SEED, "size": SIZE, "steps": STEPS, "guidance": GUIDANCE},
        "fixed_s_startup_plus_load": round(fixed_s, 1),
        "fixed_measured_from": "created_at" if a.created_at else "script start (lower bound)",
        "latency_s": latency, "median_s": round(t_gen, 3), "first_s": latency[0],
        "price_per_hour_usd": price, "price_source": price_src,
        "fixed_cost_F_usd": round(F, 5), "cost_per_asset_c_usd": round(c, 6),
        "projected_cost_per_asset_usd": {str(k): round(v, 6) for k, v in proj.items()},
        "created_at": t_ref.isoformat(), "ready_at": ready_at.isoformat(), "end_at": end_at.isoformat(),
        "assets": assets,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"\nFixed (startup+load): {fixed_s:.1f} s -> F = ${F:.4f}")
    print(f"Median per asset: {t_gen:.2f} s -> c = ${c:.6f}")
    for n, v in proj.items():
        print(f"  N={n:>4}: ${v:.6f} per asset")
    print(f"\nSaved to {out}\n>>> NOW STOP OR DELETE THE ENDPOINT IN THE CONSOLE <<<")


if __name__ == "__main__":
    main()
