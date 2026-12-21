"""Turn the course's 200 orders into worker rows: Imugi the baby dragon tries each child's gift.

    python prepare_orders.py <course kids.csv> orders.csv
"""

import csv
import sys
from pathlib import Path

# Wishes that name a category or something you can't see. Say what to draw instead.
CLEARER = {
    "tracks": "toy train tracks",
    "patterns": "colorful sewing patterns and fabric",
    "filament": "a spool of colorful 3D printer filament",
    "fabric": "rolls of colorful fabric",
    "design software": "a laptop for drawing",
    "fishing guide": "a fishing guide book",
    "nature guide": "a nature guide book",
    "tech gadgets": "a toy robot gadget",
    "science experiments": "a science experiment kit with test tubes",
    "crafts": "a craft kit with paper and glue",
    "tools": "a toy toolbox",
    "beads": "a box of colorful beads",
    "planetarium": "a star projector",
    "Sports equipment": "a ball and a racket",
    "Camping gear": "a camping tent and a lantern",
    "Musical instruments": "a small guitar and a drum",
    "Magic kit": "a magic kit with a top hat and wand",
}

IMUGI = (
    "Imugi, a cute little purple baby dragon with an oversized rounded head, two small cream "
    "horns, pink wings, a peach belly and big sparkling eyes"
)


def hero_gift(wishlist: str) -> str:
    """The first item on the wishlist: one picture shows one gift clearly."""
    first = wishlist.split(",")[0].strip()
    return CLEARER.get(first, first)


def prompt_for(gift: str) -> str:
    return (
        f"A cozy children's storybook illustration. {IMUGI}, happily playing with {gift}. "
        f"The {gift.removeprefix('a ').removeprefix('an ')} is large, clearly visible and next to "
        "the dragon. Warm fairy lights, soft snow outside the window, vibrant lavender and magenta "
        "colors, simple background. No people, no text, no letters, no logos."
    )


def main(source: Path, target: Path) -> None:
    with source.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        gift = hero_gift(row["wishlist"])
        row["gift"] = gift  # used by the judge brief; the worker ignores extra columns
        row["wish"] = f"Dear {row['name']}, Imugi found your wish and is testing it: {gift}!"
        row["greeting"] = f"Hello, {row['name']}! Imugi the little dragon has a gift for you."
        row["prompt"] = prompt_for(gift)
    with target.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} orders -> {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
