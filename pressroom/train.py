"""Train on scalar rewards only. Check the frozen policy on disjoint shifts."""

from __future__ import annotations

import argparse
import json
from random import Random
from statistics import fmean, pstdev

from .env import Press
from .student import FEATURES, START, rank


def rollout(weights, level, seed):
    shop = Press(level, seed)
    state = shop.observe()
    total = 0.0
    while True:
        move = rank(state, weights)
        state, reward, done, _ = shop.step(move)
        total += reward
        if done:
            return total


def train(seed, rounds=12, population=24, batch=32):
    rng = Random(seed)
    center = START
    scale = [0.85] * len(center)
    history = []
    stop = set()
    for gen in range(rounds):
        # Common random numbers within each generation. Nobody sees a score
        # from another candidate, an answer file or any future resource state.
        shifts = []
        while len(shifts) < batch:
            case = rng.randrange(100000, 2**31)
            if case not in stop:
                shifts.append((("hard", "medium")[len(shifts) % 2], case))
                stop.add(case)
        candidates = [center] + [
            tuple(rng.gauss(x, s) for x, s in zip(center, scale))
            for i in range(population - 1)
        ]
        scores = [fmean(rollout(w, l, k) for l, k in shifts) for w in candidates]
        elite = [
            candidates[i]
            for i in sorted(range(population), key=lambda i: -scores[i])[
                : population // 4
            ]
        ]
        center = tuple(
            0.25 * x + 0.75 * fmean(col) for x, col in zip(center, zip(*elite))
        )
        scale = [
            max(0.07, 0.35 * s + 0.65 * pstdev(col))
            for s, col in zip(scale, zip(*elite))
        ]
        history.append(
            {
                "generation": gen + 1,
                "mean_return": round(fmean(scores), 5),
                "best_return": round(max(scores), 5),
                "center": [round(x, 6) for x in center],
            }
        )
    return {
        "features": FEATURES,
        "start_weights": START,
        "final_weights": center,
        "seed": seed,
        "generations": rounds,
        "population": population,
        "per_candidate": batch,
        "unique_training_shifts": len(stop),
        "rollouts": rounds * population * batch,
        "generations_log": history,
    }


def test(w, level, first=8000, n=250):
    from .run import episode

    results = [
        episode(level, i, lambda obs: rank(obs, w)) for i in range(first, first + n)
    ]
    return {
        "level": level,
        "first": first,
        "n": n,
        "passed": sum(x["pass"] for x in results),
        "mean_score": round(fmean(x["score"] for x in results), 2),
        "blocked": sum(x["violations"] for x in results),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=20261229)
    arg = p.parse_args()
    result = train(arg.seed)
    # Only now access the held-out set. No checkpoint selection.
    result["heldout"] = {
        label: [test(result[label + "_weights"], lv) for lv in ("medium", "hard")]
        for label in ("start", "final")
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
