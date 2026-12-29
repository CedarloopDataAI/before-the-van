"""Local, stateless teaching console. All scoring is performed in Python."""

import argparse
import json
import mimetypes
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .agents import POLICIES, suggest
from .env import Press
from .jobs import make_shift

ROOT = Path(__file__).resolve().parent.parent
ASSETS = {
    "/": "ui/index.html",
    "/press.css": "ui/press.css",
    "/desk.js": "ui/desk.js",
    "/training.json": "reports/training.json",
    "/evidence.json": "reports/trace-42.json",
    "/results.json": "reports/baselines.json",
    "/icon.svg": "ui/icon.svg",
    "/sans.woff2": "ui/sans.woff2",
    "/mono.woff2": "ui/mono.woff2",
    "/type.txt": "ui/type.txt",
}


def simulate(req):
    if type(req) is not dict:
        raise ValueError("Choose a shift.")
    level = req.get("level", "hard")
    seed = req.get("seed", 42)
    policy = req.get("policy", "planner")
    mode = req.get("mode", "preview")
    moves = req.get("moves", [])
    if policy not in POLICIES or mode not in ("preview", "step", "finish", "proofs"):
        raise ValueError("Unknown policy or command.")
    if type(moves) is not list or len(moves) > 35:
        raise ValueError("Too many moves.")
    shift = make_shift(level, seed)
    extra = req.get("extra", 0)
    switch = req.get("switch", shift.switch)
    if (
        type(extra) is not int
        or type(switch) is not int
        or not -8 <= extra <= 8
        or not 0 <= switch <= 8
    ):
        raise ValueError("Invalid adjustment.")
    shift = replace(
        shift,
        length=shift.length + max(extra, 0),
        cutoff=shift.cutoff + extra,
        switch=switch,
    )
    env = Press(shift=shift)
    frames = []
    obs = env.observe()
    feedback = None
    index = 0
    while True:
        action, note = (
            suggest(obs, policy) if obs["actions"] else (None, obs["message"])
        )
        frame = {"obs": obs, "action": action, "note": note, "feedback": feedback}
        frames.append(frame)
        if not obs["actions"]:
            frame["receipt"] = env.result()
            break
        if index < len(moves):
            cmd = moves[index]
        elif (
            mode == "finish"
            or mode == "step"
            and index == len(moves)
            or (mode == "proofs" and obs["phase"] == "proofs")
        ):
            cmd = action
        else:
            break
        obs, r, _, info = env.step(cmd)
        feedback = {
            "move": cmd,
            "op": info["action"],
            "reward": round(r, 5),
            "applied": info["applied"],
        }
        index += 1
    if index < len(moves):
        raise ValueError("This run is already finished.")
    return {"frames": frames}


class Handler(BaseHTTPRequestHandler):
    def reply(self, contents, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(contents)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(contents)

    def send(self, data, status=200):
        self.reply(json.dumps(data).encode(), "application/json", status)

    def local(self):
        allowed = (
            "127.0.0.1:" + str(self.server.server_port),
            "localhost:" + str(self.server.server_port),
        )
        host = self.headers.get("Host")
        return host in allowed and self.headers.get("Origin") in (
            None,
            "http://" + host,
        )

    def do_GET(self):
        if not self.local():
            return self.send({"error": "Use the local address shown at startup."}, 403)
        file = ASSETS.get(self.path)
        if not file:
            return self.send({"error": "Unknown file."}, 404)
        path = ROOT / file
        self.reply(
            path.read_bytes(),
            mimetypes.guess_type(str(path))[0] or "application/octet-stream",
        )

    def do_POST(self):
        if (
            self.path != "/simulate"
            or not self.local()
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send({"error": "Use the local console."}, 403)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 1 <= n <= 16384:
                raise ValueError("Choose a shorter sequence.")
            req = json.loads(self.rfile.read(n))
            return self.send(simulate(req))
        except (TypeError, ValueError, RecursionError):
            return self.send(
                {
                    "error": "Invalid setup. Try a different seed or reduce the schedule changes."
                },
                400,
            )

    def log_message(self, *args):
        pass


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", default=8060, type=int)
    with ThreadingHTTPServer(("127.0.0.1", cli.parse_args().port), Handler) as http:
        print(
            f"Before the Van is open at http://127.0.0.1:{http.server_port}/",
            flush=True,
        )
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
