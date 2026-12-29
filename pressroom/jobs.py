"""Versioned paper tickets and the counter clerk's answers, all synthetic."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from random import Random

STOCKS = ("Ivory", "Kraft")
LABELS = (
    "Film club",
    "Bike repair",
    "Flower shop",
    "Soup menu",
    "Book launch",
    "Theatre night",
    "Jazz series",
    "Farm stand",
    "Studio tour",
    "Choir",
    "Produce box",
    "Art fair",
)
LEVELS = ("easy", "medium", "hard")


@dataclass(frozen=True, slots=True)
class Ticket:
    code: str
    label: str
    stock: str
    sheets: int
    minutes: int
    due: int
    value: int
    rev: int
    needs_ok: bool

    def public(self):
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Shift:
    level: str
    seed: int
    starting: tuple[Ticket, ...]
    current: tuple[Ticket, ...]
    declined: frozenset[str]
    trays: tuple[int, int]
    actual: tuple[int, int]
    length: int
    cutoff: int
    loaded: str
    switch: int

    def check(self):
        if self.level not in LEVELS or not 1 <= len(self.current) <= 10:
            raise ValueError("Use 1 to 10 jobs and a known difficulty")
        if any(type(t) is not int for t in (self.length, self.cutoff, self.switch)):
            raise ValueError("Use whole minutes")
        if not 1 <= self.cutoff <= self.length <= 180 or not 0 <= self.switch <= 15:
            raise ValueError("Invalid shift timing")
        if self.loaded not in STOCKS or len(self.trays) != 2 or len(self.actual) != 2:
            raise ValueError("Expected two paper trays")
        if any(
            type(x) is not int or not 0 <= x <= 5000 for x in self.trays + self.actual
        ):
            raise ValueError("Invalid number of sheets")
        if len({x.code for x in self.current}) != len(self.current):
            raise ValueError("Duplicate ticket")
        if tuple(x.code for x in self.starting) != tuple(x.code for x in self.current):
            raise ValueError("Tickets must keep their IDs")
        for prev, t in zip(self.starting, self.current):
            for q in (prev, t):
                if not q.code.isalnum() or not q.code.isascii() or len(q.code) > 10:
                    raise ValueError("Invalid ticket code")
                if q.stock not in STOCKS or type(q.needs_ok) is not bool:
                    raise ValueError("Invalid ticket fields")
                if any(
                    type(k) is not int or not 1 <= k <= 5000
                    for k in (q.sheets, q.minutes, q.due, q.value, q.rev)
                ):
                    raise ValueError(
                        "Time, paper, value and revision must be positive integers"
                    )
            if prev != t and t.rev <= prev.rev:
                raise ValueError("A changed job needs a new revision")
        if not self.declined <= {x.code for x in self.current if x.needs_ok}:
            raise ValueError("Only the clerk can reject proof requests")
        if not any(
            x.code not in self.declined
            and x.sheets <= self.actual[STOCKS.index(x.stock)]
            and x.minutes + (x.stock != self.loaded) * self.switch
            <= min(x.due, self.cutoff)
            for x in self.current
        ):
            raise ValueError("At least one authorized order must fit")
        return self


def make_shift(level: str = "medium", seed: int = 17) -> Shift:
    if level not in LEVELS or type(seed) is not int or not 0 <= seed <= 2**31 - 1:
        raise ValueError("Pick easy, medium or hard and a nonnegative 31-bit seed")
    n, minutes, switch = {"easy": (3, 22, 1), "medium": (6, 29, 2), "hard": (9, 37, 3)}[
        level
    ]
    r = Random(seed + LEVELS.index(level) * 2**32)
    first = r.choice(STOCKS)
    codes = r.sample(range(11, 99), n)
    titles = r.sample(LABELS, n)
    starts = []
    for i, (code, name) in enumerate(zip(codes, titles)):
        stock = first if not i else r.choice(STOCKS)
        sheets = r.randrange(3, 11) * 10
        minutes_needed = r.randint(3, 6) if level == "easy" else r.randint(4, 10)
        due = minutes if level == "easy" else r.randint(12, minutes)
        starts.append(
            Ticket(
                "P" + str(code),
                name,
                stock,
                sheets,
                minutes_needed,
                due,
                r.randrange(18, 76),
                r.randint(1, 6),
                False,
            )
        )
    current = list(starts)
    declined = set()
    trays = {"easy": (300, 300), "medium": (230, 210), "hard": (250, 250)}[level]
    actual = list(trays)
    cutoff = minutes
    if level != "easy":
        # The customer replaces artwork after the first quote.
        t = starts[1]
        current[1] = replace(
            t,
            rev=t.rev + 1,
            needs_ok=True,
            stock=STOCKS[1 - STOCKS.index(t.stock)],
            sheets=t.sheets + 10,
            minutes=t.minutes + 1,
            value=t.value + 15,
        )
        starts[2] = replace(starts[2], needs_ok=True)
        current[2] = starts[2]
        if level == "hard":
            # One attractive job is on hold. An order cannot be self-approved.
            i = r.choice([1, 2])
            declined.add(current[i].code)
            starts[4] = replace(starts[4], needs_ok=True)
            current[4] = starts[4]
            t = starts[6]
            current[6] = replace(t, rev=t.rev + 1, due=13, value=t.value + 55)
            cutoff -= r.randint(4, 9)
            j = r.randrange(2)
            actual[j] -= r.randint(8, 14) * 10
    order = r.sample(range(n), n)
    return Shift(
        level,
        seed,
        tuple(starts[i] for i in order),
        tuple(current[i] for i in order),
        frozenset(declined),
        trays,
        tuple(actual),
        minutes,
        cutoff,
        first,
        switch,
    ).check()
