"""Replay a saved shift. Treat the client's receipt only as a claim to compare."""

import argparse
import json
from pathlib import Path

from .studio import simulate


def verify(record):
    if (
        not isinstance(record, dict)
        or not {"level", "seed", "policy", "moves"} <= record.keys()
    ):
        raise ValueError("Expected a run exported by the console")
    if set(record) - {"level", "seed", "policy", "moves", "receipt", "switch", "extra"}:
        raise ValueError("Unexpected fields in run file")
    # No mode in the input. Playing out remaining decisions would give credit
    # for work that the submitted action list did not do.
    final = simulate(record)["frames"][-1]
    truth = final.get("receipt")
    mismatch = truth is not None and record.get("receipt") != truth
    return {
        "dispatched": bool(truth and truth["complete"]),
        "receipt_matches": bool(truth and not mismatch),
        "pass": bool(truth and truth["pass"] and not mismatch),
        "audited": truth,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    path = cli.parse_args().file
    try:
        if path.stat().st_size > 32768:
            raise ValueError("File exceeds 32 KiB.")
        out = verify(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, TypeError, RecursionError, OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(out, indent=2))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
