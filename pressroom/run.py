"""Repeatable one-shot episodes and a JSON-lines interface for outside policies."""

import argparse
import json
import sys
from statistics import fmean

from .agents import BENCHMARK, POLICIES, choose
from .env import Press
from .jobs import LEVELS


def parse_action(line):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("Duplicate key")
        return dict(items)

    def fail(value):
        raise ValueError("Invalid JSON number")

    if not isinstance(line, str) or len(line) > 1024:
        return None
    try:
        return json.loads(line, object_pairs_hook=unique, parse_constant=fail)
    except (ValueError, RecursionError):
        return None


def episode(level, seed, policy):
    env = Press(level, seed)
    agent = policy if callable(policy) else lambda o: choose(o, policy)
    obs = env.observe()
    while True:
        obs, _, done, info = env.step(agent(obs))
        if done:
            return info["receipt"] | {"steps": obs["step"], "phase": obs["phase"]}


def stdio(level, seed):
    env = Press(level, seed)
    print(
        json.dumps(
            {"observation": env.observe(), "reward": 0, "done": False, "info": {}}
        ),
        flush=True,
    )
    while True:
        line = sys.stdin.readline(1026)
        if not line:
            return 2
        # A single excessively long line consumes one rejected move.
        move = parse_action(line)
        while line and not line.endswith("\n") and len(line) == 1026:
            line = sys.stdin.readline(1026)
        obs, reward, done, info = env.step(move)
        print(
            json.dumps(
                {"observation": obs, "reward": reward, "done": done, "info": info}
            ),
            flush=True,
        )
        if done:
            return 0


def evaluate(seeds):
    rows = []
    for level in LEVELS:
        for agent in BENCHMARK:
            results = [episode(level, seed, agent) for seed in seeds]
            rows.append(
                {
                    "level": level,
                    "policy": agent,
                    "n": len(results),
                    "passed": sum(x["pass"] for x in results),
                    "mean_score": round(fmean(x["score"] for x in results), 2),
                    "mean_steps": round(fmean(x["steps"] for x in results), 2),
                    "min_score": min(x["score"] for x in results),
                    "rejected_actions": sum(x["violations"] for x in results),
                }
            )
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["play", "stdio", "evaluate"])
    cli.add_argument("--level", choices=LEVELS, default="hard")
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--policy", choices=POLICIES, default="planner")
    cli.add_argument("--count", type=int, default=100)
    arg = cli.parse_args()
    if arg.mode == "stdio":
        return stdio(arg.level, arg.seed)
    if arg.mode == "play":
        report = episode(arg.level, arg.seed, arg.policy)
    else:
        if arg.count < 1 or not 0 <= arg.seed <= 2**31 - arg.count:
            cli.error("Choose a positive count and nonnegative 31-bit seed range")
        seeds = range(arg.seed, arg.seed + arg.count)
        report = {
            "first_seed": arg.seed,
            "last_seed": seeds[-1],
            "results": evaluate(seeds),
        }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
