"""Small JSON-lines client. Launch from any directory with a checkout on disk."""

import json
import subprocess
import sys
from pathlib import Path


def act(state):
    # A simple policy for illustrating the protocol. Change this function to
    # experiment. It has access only to the current observation.
    if state["phase"] == "proofs":
        return state["actions"][0]
    jobs = {t["code"]: t for t in state["jobs"]}
    feasible = [cmd for cmd in state["actions"] if cmd["op"] == "print"]
    if not feasible:
        return {"op": "close"}
    return max(feasible, key=lambda cmd: jobs[cmd["ticket"]]["value"])


def main():
    root = Path(__file__).resolve().parents[1]
    args = [
        sys.executable,
        "-m",
        "pressroom.run",
        "stdio",
        "--seed",
        "9381",
        "--level",
        "hard",
    ]
    with subprocess.Popen(
        args, cwd=root, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as env:
        while True:
            line = env.stdout.readline()
            if not line:
                raise RuntimeError("Environment closed early")
            state = json.loads(line)
            if state["done"]:
                print(json.dumps(state["info"]["receipt"], indent=2))
                break
            cmd = act(state["observation"])
            print(json.dumps(cmd), file=env.stdin, flush=True)
        if env.wait(timeout=5):
            raise RuntimeError("Environment exited with an error")


if __name__ == "__main__":
    main()
