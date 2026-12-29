"""Local traceAI + ALK evals on an actual ALK simulation. Emits JSON to stdout."""

import argparse
import asyncio
import json
from importlib.metadata import version

from fi.alk.evals import evaluate
from fi_instrumentation import register
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from .alk import ExampleAgent, run_agent, trace
from .jobs import LEVELS


def check(actual, expected):
    # Exact match has no network or judge model dependency.
    result = evaluate("exact_match", output=str(actual), expected_output=str(expected))
    if result.status != "completed":
        raise RuntimeError(f"Evaluator error: {result.error}")
    return {
        "score": result.score,
        "passed": result.passed,
        "reason": result.reason,
        "actual": actual,
        "expected": expected,
    }


async def collect(seed):
    sink = InMemorySpanExporter()
    provider = register(
        project_name="Before the Van",
        batch=False,
        verbose=False,
        set_global_tracer_provider=False,
        span_exporter=sink,
    )
    tracer = provider.get_tracer("pressroom")
    tok = trace.set(tracer)
    rows = []
    try:
        for name in ("rush", "planner", "idle", "fabricator"):
            sink.clear()
            with tracer.start_as_current_span(f"shift/{name}") as root:
                root.set_attributes({"policy": name, "seed": seed})
                report = await run_agent(ExampleAgent(name), seed, tag=name)
                if report.status != "completed" or len(report.test_cases) != len(
                    LEVELS
                ):
                    raise RuntimeError("Incomplete simulation, inspect the ALK runner")
                for case in report.test_cases:
                    data = case.result.metadata
                    r = data["receipt"]
                    with tracer.start_as_current_span("eval/" + data["level"]) as ev:
                        # 'optimal' deliberately differs from a >=95% pass.
                        scores = {
                            "optimal": check(r["contribution"], r["optimum"]),
                            "dispatch": check(r["complete"], True),
                            "clean": check(r["violations"], 0),
                        }
                        ev.set_attributes({k: v["score"] for k, v in scores.items()})
                    spans = [
                        s
                        for s in sink.get_finished_spans()
                        if s.attributes.get("level") == data["level"]
                    ]
                    if len(spans) != data["steps"]:
                        raise RuntimeError(
                            "Missing step spans. Is OTEL_SDK_DISABLED set?"
                        )
                    rows.append(
                        {
                            "level": data["level"],
                            "policy": name,
                            "run": f"{spans[0].context.trace_id:032x}",
                            "receipt": r,
                            "evals": scores,
                            "trace": [
                                {
                                    "id": f"{s.context.span_id:016x}",
                                    "name": s.name,
                                    "us": round((s.end_time - s.start_time) / 1000),
                                    **dict(s.attributes),
                                }
                                for s in spans
                            ],
                        }
                    )
    finally:
        trace.reset(tok)
        provider.shutdown()
    return {
        "seed": seed,
        "simulation": "fi.alk.simulate.SimulationRunner",
        "instrumentation": "fi_instrumentation.register",
        "destination": "in memory",
        "evaluator": "fi.alk.evals.evaluate / exact_match",
        "packages": {
            n: version(n) for n in ["agent-learning-kit", "fi-instrumentation-otel"]
        },
        "results": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    print(json.dumps(asyncio.run(collect(args.seed)), indent=2))


if __name__ == "__main__":
    main()
