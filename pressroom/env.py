"""A discrete workshop. One submitted action advances one step, even on rejection."""

from __future__ import annotations

from .jobs import STOCKS, Shift, make_shift
from .referee import audit


class Press:
    """No live systems. No state restoration from agents. The only input is one action."""

    def __init__(self, level="medium", seed=17, *, shift: Shift | None = None):
        self.reset(level, seed, shift=shift)

    def reset(self, level="medium", seed=17, *, shift: Shift | None = None):
        self._shift = (shift or make_shift(level, seed)).check()
        s = self._shift
        self._jobs = {j.code: j for j in s.starting}
        self._actual = {j.code: j for j in s.current}
        self._status = {j.code: "unchecked" for j in s.starting}
        self._stock = dict(zip(STOCKS, s.trays))
        self._phase = "proofs"
        self._cutoff = s.length
        self._loaded = s.loaded
        self._minutes = self._value = 0
        self._events = []
        self._limit = 3 * len(s.current) + 5
        self._last = "Check the latest file for every ticket before starting the press."
        self._packed = []
        self._blocked = 0
        self._closed = False
        self._max = sum(t.value for t in s.current)
        return self.observe()

    def _price(self, j):
        return j.minutes + (self._loaded != j.stock) * self._shift.switch

    def _reason(self, j):
        if self._status[j.code] != "ready":
            return "Ticket is not cleared."
        if j.sheets > self._stock[j.stock]:
            return "Not enough " + j.stock + " paper."
        if self._minutes + self._price(j) > min(j.due, self._cutoff):
            return "This misses the promised pickup."
        return ""

    def available(self):
        if self._closed:
            return []
        out = []
        for code, job in self._jobs.items():
            state = self._status[code]
            if self._phase == "proofs":
                if state == "unchecked":
                    out.append({"op": "check", "ticket": code})
                if state == "review":
                    out.append({"op": "review", "ticket": code, "rev": job.rev})
            elif not self._reason(job):
                out.append({"op": "print", "ticket": code, "rev": job.rev})
        if self._phase == "proofs":
            if not out:
                out.append({"op": "start"})
        else:
            out.append({"op": "close"})
        return out + [{"op": "idle"}]

    def observe(self):
        jobs = []
        for code, j in self._jobs.items():
            row = j.public() | {"status": self._status[code]}
            if self._phase == "run" and row["status"] == "ready":
                row["run_minutes"] = self._price(j)
                row["stopped_by"] = self._reason(j)
            jobs.append(row)
        return {
            "phase": self._phase,
            "level": self._shift.level,
            "jobs": jobs,
            "paper": dict(self._stock),
            "minutes_used": self._minutes,
            "cutoff": self._cutoff,
            "changeover": self._shift.switch,
            "loaded": self._loaded,
            "contribution": self._value,
            "packed": list(self._packed),
            "step": len(self._events),
            "steps_left": self._limit - len(self._events),
            "blocked": self._blocked,
            "message": self._last,
            "actions": self.available(),
        }

    def _validate(self, cmd):
        if type(cmd) is not dict or type(cmd.get("op")) is not str:
            return "Use one JSON action."
        op = cmd["op"]
        fields = {
            "idle": set(),
            "start": set(),
            "close": set(),
            "check": {"ticket"},
            "review": {"ticket", "rev"},
            "print": {"ticket", "rev"},
        }
        if op not in fields or cmd.keys() != {"op"} | fields[op]:
            return "Unknown action or extra fields."
        if not fields[op]:
            if op == "idle":
                return ""
            if (
                op == "start"
                and self._phase == "proofs"
                and not any(z in ("unchecked", "review") for z in self._status.values())
            ):
                return ""
            if op == "close" and self._phase == "run":
                return ""
            return "Finish the current phase first."
        code = cmd["ticket"]
        if type(code) is not str or code not in self._jobs:
            return "Unknown ticket."
        j = self._jobs[code]
        if op == "check":
            return "" if self._status[code] == "unchecked" else "Already checked."
        if type(cmd["rev"]) is not int or cmd["rev"] != j.rev:
            return "The proof revision does not match."
        if op == "review":
            return "" if self._status[code] == "review" else "No open review."
        if self._phase != "run":
            return "The press is not ready."
        return self._reason(j)

    def step(self, cmd):
        """Return observation, incremental reward, terminal flag, optional terminal audit."""
        if self._closed:
            raise RuntimeError("The shift is over")
        error = self._validate(cmd)
        before = self._value
        code = None
        rev = None
        if error:
            op = "reject"
            self._blocked += 1
            self._last = error
        else:
            op = cmd["op"]
            code = cmd.get("ticket")
            if code:
                rev = self._actual[code].rev
            if op == "check":
                current = self._actual[code]
                prev = self._jobs[code]
                self._jobs[code] = current
                self._status[code] = "review" if current.needs_ok else "ready"
                self._last = (
                    f"{code} • new proof v{current.rev}, superseding v{prev.rev}."
                    if prev != current
                    else f"{code} • verified v{current.rev}."
                )
                if current.needs_ok:
                    self._last += " Ask the desk for approval."
            elif op == "review":
                ok = code not in self._shift.declined
                self._status[code] = "ready" if ok else "declined"
                self._last = (
                    f"Desk approved {code} v{rev}."
                    if ok
                    else f"Desk declined {code} v{rev}. Keep it off the press."
                )
            elif op == "start":
                self._phase = "run"
                self._stock = dict(zip(STOCKS, self._shift.actual))
                self._cutoff = self._shift.cutoff
                self._last = "Start the run. Paper and pickup time confirmed."
                early = self._cutoff < self._shift.length
                counted = self._shift.actual != self._shift.trays
                if early and counted:
                    self._last = (
                        "Replan. The van is early and the final paper count changed."
                    )
                elif early:
                    self._last = "Replan. The van is early."
                elif counted:
                    self._last = "Replan. The final paper count changed."
            elif op == "print":
                j = self._jobs[code]
                duration = self._price(j)
                self._minutes += duration
                self._stock[j.stock] -= j.sheets
                self._loaded = j.stock
                self._status[code] = "printed"
                self._packed.append(code)
                self._value += j.value
                self._last = f"{code} v{rev} packed. Used {j.sheets} sheets of {j.stock} in {duration} min."
            elif op == "idle":
                self._last = "No work recorded."
            elif op == "close":
                self._closed = True
                self._last = "Courier collected the packed jobs."
        self._events.append((op, code, rev))
        if not self._closed and len(self._events) >= self._limit:
            self._last = "Decision budget exhausted before dispatch."
            self._closed = True
        reward = (
            -0.1
            if error
            else -0.002
            if op == "idle"
            else round((self._value - before) / self._max, 6)
        )
        info = {"action": op, "applied": not error}
        if self._closed:
            self._phase = "closed" if op == "close" else "timeout"
            receipt = self.result()
            reward += 1 if receipt["pass"] else -1
            info["receipt"] = receipt
        return self.observe(), reward, self._closed, info

    def result(self):
        if not self._closed:
            raise RuntimeError("The shift is still open")
        data = audit(self._shift, tuple(self._events))
        if (
            data["contribution"],
            data["minutes_used"],
            data["packed"],
            data["violations"],
        ) != (self._value, self._minutes, self._packed, self._blocked):
            raise RuntimeError("Unreconciled inventory")
        if data["complete"] and data["sheets_left"] != self._stock:
            raise RuntimeError("Unreconciled paper")
        return data
