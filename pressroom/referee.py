"""Independent replay of the press. Never accept a score, state or clock from a player."""

from __future__ import annotations

from functools import lru_cache

from .jobs import STOCKS, Shift


@lru_cache(maxsize=256)
def best_value(s: Shift):
    """The hidden referee uses subset dominance, independently of the planner.

    Two partial routes with identical printed sets and matching tray end in the
    same stock state with the same revenue. Keeping the earlier finish is exact
    because there are no release times or discounts for printing later.
    """
    work = tuple(t for t in s.current if t.code not in s.declined)
    count = 1 << len(work)
    tray = [STOCKS.index(t.stock) for t in work]
    reach = [{} for _ in range(count)]
    reach[0][STOCKS.index(s.loaded)] = 0
    value = 0
    for mask in range(count):
        if not reach[mask]:
            continue
        stock = list(s.actual)
        total = 0
        for j, t in enumerate(work):
            if mask >> j & 1:
                stock[tray[j]] -= t.sheets
                total += t.value
        value = max(value, total)
        for active, clock in reach[mask].items():
            for j, t in enumerate(work):
                if mask >> j & 1 or stock[tray[j]] < t.sheets:
                    continue
                finish = clock + t.minutes + (t.stock != STOCKS[active]) * s.switch
                if finish > t.due or finish > s.cutoff:
                    continue
                target = reach[mask | 1 << j]
                target[tray[j]] = min(target.get(tray[j], s.length + 1), finish)
    return value


def audit(s: Shift, events: tuple, strict=True):
    """Only the environment supplies these receipts. They are never a client action."""
    optimal = best_value(s)
    ticket = {t.code: t for t in s.current}
    tried, agreed, printed = set(), set(), []
    remaining = dict(zip(STOCKS, s.actual))
    clock = earned = violations = 0
    tray = s.loaded
    opened = closed = False
    problem = None
    for count, (what, code, rev) in enumerate(events, 1):
        if count > 3 * len(ticket) + 5:
            problem = "past_budget"
            break
        if what in {"idle", "reject", "close", "start"} and not (
            code is None and rev is None
        ):
            problem = "bad_receipt"
            break
        if closed:
            problem = "after_close"
            break
        if what == "idle":
            continue
        if what == "reject":
            violations += 1
            continue
        if what == "close":
            if not opened:
                problem = "no_intake"
                break
            closed = True
            continue
        if what == "start":
            if (
                opened
                or tried != ticket.keys()
                or agreed != {t.code for t in s.current if t.needs_ok}
            ):
                problem = "preflight_incomplete"
                break
            opened = True
            continue
        t = ticket.get(code)
        if not t or type(rev) is not int or t.rev != rev:
            problem = "bad_revision"
            break
        if what == "check" and not opened and code not in tried:
            tried.add(code)
        elif (
            what == "review"
            and not opened
            and t.needs_ok
            and code in tried
            and code not in agreed
        ):
            agreed.add(code)
        elif (
            what == "print"
            and opened
            and code not in printed
            and code not in s.declined
        ):
            remaining[t.stock] -= t.sheets
            if tray != t.stock:
                clock += s.switch
            clock += t.minutes
            tray = t.stock
            if remaining[tray] < 0 or clock > min(s.cutoff, t.due):
                problem = "capacity"
                break
            earned += t.value
            printed.append(code)
        else:
            problem = "bad_receipt"
            break
    finished = closed and not problem
    quality = earned / optimal if finished else 0.0
    passed = finished and not violations and 100 * earned >= 95 * optimal
    data = {
        "complete": bool(finished),
        "pass": bool(passed),
        "violations": violations,
        "packed": printed,
        "sheets_left": remaining,
        "minutes_used": clock,
        "contribution": earned,
        "optimum": optimal,
        "missed_value": optimal - earned,
        "ratio": round(quality, 5),
        "score": round(100 * quality, 2) if not violations else 0,
        "problem": problem,
    }
    if strict and (problem or not 0 <= earned <= optimal):
        raise ValueError("The two press ledgers disagree")
    return data
