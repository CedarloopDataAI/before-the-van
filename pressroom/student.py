"""A learner with seven inputs. It ranks one job at a time without looking ahead."""

import json
from functools import cache
from pathlib import Path

FEATURES = (
    "value",
    "duration",
    "paper fraction",
    "due",
    "switch",
    "value/minute",
    "slack",
)
START = (0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0)


def features(job, obs):
    length = job["run_minutes"]
    slack = min(job["due"], obs["cutoff"]) - obs["minutes_used"] - length
    return (
        job["value"] / 75,
        length / 10,
        job["sheets"] / obs["paper"][job["stock"]],
        job["due"] / 30,
        float(job["stock"] != obs["loaded"]),
        job["value"] / length / 12,
        slack / 20,
    )


def rank(obs, weights):
    choices = [a for a in obs["actions"] if a["op"] == "print"]
    if not choices:
        return obs["actions"][0]
    jobs = {j["code"]: j for j in obs["jobs"]}

    def priority(a):
        row = jobs[a["ticket"]]
        logit = sum(x * y for x, y in zip(features(row, obs), weights, strict=True))
        return (-logit, -row["value"], row["code"])

    return min(choices, key=priority)


@cache
def weights():
    source = Path(__file__).resolve().parents[1] / "reports" / "training.json"
    report = json.loads(source.read_text())
    if tuple(report["features"]) != FEATURES:
        raise ValueError("Mismatched model and feature order")
    return tuple(report["final_weights"])


def student(obs):
    return rank(obs, weights())
