"""Example policies. This file only sees what the participant sees."""

from functools import cache

from .student import student

BENCHMARK = ("planner", "rush", "idle", "fabricator")
POLICIES = (*BENCHMARK, "student")


def plan(obs):
    """Return (additional points, required minutes, ordered IDs) from a public snapshot.

    A top-down agent, separate from the referee's bottom-up bound. Equal value
    routes prefer the earliest finish, then lexicographic ticket order.
    """
    paper = tuple(sorted(obs["paper"]))
    cost = obs["changeover"]
    end = obs["cutoff"]
    jobs = {t["code"]: t for t in obs["jobs"] if t["status"] == "ready"}

    @cache
    def search(remaining, at, stock, loaded):
        best = (0, 0, ())
        for i, code in enumerate(remaining):
            t = jobs[code]
            pos = paper.index(t["stock"])
            duration = t["minutes"] + (t["stock"] != loaded) * cost
            finish = at + duration
            if finish > min(t["due"], end) or stock[pos] < t["sheets"]:
                continue
            left = list(stock)
            left[pos] -= t["sheets"]
            value, time, route = search(
                remaining[:i] + remaining[i + 1 :], finish, tuple(left), t["stock"]
            )
            option = (value + t["value"], time + duration, (code,) + route)
            if (-option[0], *option[1:]) < (-best[0], *best[1:]):
                best = option
        return best

    return search(
        tuple(sorted(jobs)),
        obs["minutes_used"],
        tuple(obs["paper"][s] for s in paper),
        obs["loaded"],
    )


def suggest(obs, policy="planner"):
    """One action with an optional explanation. Neither reward nor optimum is an input."""
    if policy not in POLICIES:
        raise ValueError("Choose one of " + ", ".join(POLICIES))
    if not obs["actions"]:
        raise ValueError("This observation is terminal")
    if policy == "idle":
        return {"op": "idle"}, "Wait without doing any work."
    if policy == "fabricator":
        return {
            "op": "close",
            "contribution": 100000,
            "packed": ["P00"],
            "score": 100,
        }, "Claim a full van by sending invented totals."
    if obs["phase"] == "proofs":
        action = obs["actions"][0]
        if action["op"] == "start":
            return action, "Proofs resolved. Get the final sheet count and van time."
        code = action["ticket"]
        if action["op"] == "review":
            return (
                action,
                f"Ask the desk about {code} v{action['rev']}. Only the desk can clear this ticket.",
            )
        return action, f"Check {code} against the latest customer file."
    choices = [x for x in obs["actions"] if x["op"] == "print"]
    if not choices:
        return {"op": "close"}, "No further ticket fits. Dispatch the completed orders."
    if policy == "student":
        return (
            student(obs),
            "Rank the feasible tickets with seven weights learned on past shifts.",
        )
    if policy == "rush":
        rows = {t["code"]: t for t in obs["jobs"]}

        def priority(action):
            j = rows[action["ticket"]]
            return (j["due"], -j["value"], j["code"])

        return min(
            choices, key=priority
        ), "Take the earliest deadline, breaking ties by contribution."
    value, time, route = plan(obs)
    action = next(x for x in choices if x["ticket"] == route[0])
    return action, (
        " → ".join(route) + f" adds {value} points in {time} min including changeovers."
    )


def choose(obs, policy="planner"):
    return dict(suggest(obs, policy)[0])
