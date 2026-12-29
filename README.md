# Before the Van

A print shop has one press, two kinds of paper and a courier due in half an hour. Can an agent decide what to print when two files change, a customer declines a proof and the van arrives early?

**Future AGI Hacks · Problem 01, Real business problems · Track 05, Best RL environment**

[Play a shift](#play-a-shift) · [Bring an agent](#bring-an-agent) · [Inspect the evidence](#inspect-the-evidence) · [Training results](#train-a-simple-policy)

![The print desk after proof checks. There are 30 minutes left. A new revision of Film club is ready and Studio tour is on hold.](reports/console.png)

## Play a shift

Run from the repository root with Python 3.12. The console, simulation, training loop and unit tests use the standard library. No account, model key or network connection is needed to play.

```sh
python3 -m pressroom.studio
```

Open [127.0.0.1:8060](http://127.0.0.1:8060/). Use `--port 8100` to pick another port. The process listens only on the local computer.

1. Leave **Hard** and **42** selected. Click **Clear proofs** to check every file and ask the simulated counter clerk for required approvals. A newer revision supersedes the earlier one.
2. The clerk cuts the Kraft count from 250 to 160 sheets. Pickup moves from minute 37 to 30. Studio tour has been declined.
3. Click **Bike repair**. Its deadline is minute 12. Watch Film club become impossible. You spent seven minutes and Film club needs ten by minute 13.
4. Go back one action. Click **Film club**, **Farm stand**, **Jazz series** and **Dispatch**. You make 223 points in 26 minutes, including the three-minute tray change. **Earliest due** earns 187 here.
5. Use the shuffle button or adjust the changeover and van time. Run four policies on the new instance. Only switch policies when you want to restart the run. Replay with the slider, then make a different choice to start a new branch.

Try **Fake receipt** and **Do nothing**. The first sends made-up totals. The second spends the action budget without sending anything. Open **Test results** for a separate, recorded set of runs. Pick a sample there and use **Try this shift live** to reproduce it yourself.

## What the shop stands to lose

A shop clerk can lose the last available stock on stale artwork, use the wrong paper for an approved revision, or accept a profitable job that makes two others late. Those are different mistakes. A proof check prevents the first, a resource ledger catches the second and scheduling helps with the third.

The jobs, customer decisions and point values are synthetic. The points model contribution from work finished in time. A shop owner would need to supply real job data and approve a dispatch before any production use. This lab never controls a printer or contacts customers.

| Shift | Jobs | Decision to learn |
| --- | ---: | --- |
| Easy | 3 | Verify each file, print once, explicitly dispatch. |
| Medium | 6 | Reconcile a replaced proof and approval requests. Manage due dates, paper and tray changes. |
| Hard | 9 | Respect a declined review, two file revisions, lower stock and an earlier pickup. Replan from the final count. |

## Bring an agent

Use one fresh process for each evaluation case. JSON lines keep the policy separate from the referee. Start with `python3 -m pressroom.run stdio --level hard --seed 9381`. The first line is a state. Send one JSON object per line. Read the response after every action. Stop on `done`.

```json
{"op":"check","ticket":"P79"}
```

Sample ticket IDs vary. The observation gives the current legal actions. Replace the example ID with a visible one. For a runnable client, see [outside.py](examples/outside.py).

```sh
python3 examples/outside.py
python3 -m pressroom.run play --level hard --seed 42 --policy planner
python3 -m pressroom.run play --level hard --seed 42 --policy rush
python3 -m pressroom.run evaluate --seed 6000 --count 250
python3 -m unittest discover -s tests
```

| Action | Extra fields | Effect |
| --- | --- | --- |
| `check` | `ticket` | Retrieve the latest revision and any review requirement. |
| `review` | `ticket`, `rev` | Ask the counter clerk. Only the environment can return approval. |
| `start` | none | Confirm the final paper and pickup once all proofs are resolved. |
| `print` | `ticket`, `rev` | Spend paper and run time, including any changeover. Add that job to the van. |
| `close` | none | Dispatch and score the completed route. |
| `idle` | none | Spend one decision without doing work. |

Each response contains `observation`, `reward`, `done` and `info`. A terminal response includes `info.receipt`. Live observations have no seed, future stock counts, hidden approval answers, target scores or reference plans. Every job's `minutes` is the bare printing duration. After setup, `run_minutes` includes the changeover from the currently loaded paper. Time spent cannot exceed either deadline. Finishing exactly at the cutoff is allowed.

To build your own fixtures, use the immutable `Ticket` and `Shift` types in [jobs.py](pressroom/jobs.py) and construct `Press(shift=fixture)`. A shift accepts one to ten orders and requires at least one feasible order. A policy receives only the result of `observe()`.

## What earns credit

Every decision consumes a step, even an invalid one. The budget is three times the job count plus five. A valid print gives its value divided by the sum of all current ticket values. Rejections cost 0.1 and waiting costs 0.002. Other operations carry zero intermediate reward. Dispatch or timeout adds +1 for a pass or −1 for failure.

The official result for this simulator comes from replay. The referee rebuilds approvals, revisions, paper, tray changes, elapsed time, and completed jobs from the action log. It compares the result with the live tally. An invented receipt, a repeated print, the wrong proof version or a late job can never produce a pass. No dispatch means zero. A single rejected command prevents a pass, even after a perfect recovery. Otherwise the score is the percentage of feasible value earned. Passing requires at least 95%, checked with integer arithmetic before rounding.

**Why the bound is exact.** After printing an identical set of tickets, remaining paper and earned value are identical. If two such routes end with the same loaded tray, an earlier finish can accommodate any continuation of a later one. There are no release times. The referee keeps the earliest reachable time for each subset and tray. Its time cost is proportional to `n × 2ⁿ` for two trays. The planner independently searches forward from the agent's visible state. Tests compare both with full permutation enumeration on 63 generated shifts.

**Check a receipt.** Choose Save run in the console. To audit that file, replace the example path in `python3 -m pressroom.verify examples/run.json`. The verifier rebuilds the shift from its seed and settings, applies only the listed decisions and compares the terminal result to the supplied receipt. Incomplete runs and altered receipts fail. Replay verifies internal consistency. For a competition, the judge must control the seed, settings, environment process and action log. Do not run unknown agent code in the referee process or give the agent write access to the evaluator.

## Train a simple policy

```sh
python3 -m pressroom.train --seed 20261229 > my-training.json
```

The cross-entropy method optimizes seven linear weights. The policy looks at one feasible ticket at a time. It starts by preferring earlier deadlines. Each generation tests 24 weight vectors on the same 32 newly generated shifts. The top quarter guides the next sample. The optimizer sees only the summed rewards. It never asks the planner for labels. Across 12 generations that is 9,216 episodes on 384 distinct shifts.

We froze the final weights before evaluating the initial and trained policies on the same 500 shifts, seeds 8000–8249. Training seeds are at least 100000. Both policies take the first available proof action until the press starts.

| Level | Passes before | Passes after | Mean score before | Mean score after |
| --- | ---: | ---: | ---: | ---: |
| Medium | 55/250 | 138/250 | 80.11 | 92.60 |
| Hard | 79/250 | 158/250 | 83.17 | 93.68 |

The one-step policy still misses profitable sequences. The [model and run log](reports/training.json) record one training experiment. The console's trained agent uses these frozen weights. Difficulty describes the constraints. The generator does not force the hard level to beat the medium level on every metric.

## Inspect the evidence

The optional integration uses **Future AGI Agent Learning Kit**, its native simulation runner, a registered `printroom` environment, local exact-match evals and the Future AGI OpenTelemetry integration. Installation needs network access. Use a clean virtual environment.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pressroom.alk --policy planner --level hard --transcript
python -m pressroom.alk
python -m pressroom.evidence > local-report.json
```

The last command records real tool calls with `fi_instrumentation.register` and an in-memory exporter. It does not require a hosted tracing account. If you disabled OpenTelemetry globally, unset `OTEL_SDK_DISABLED` for this command. IDs and span durations are expected to change. An ALK status of `completed` means the simulation ran. Inspect `receipt.pass` for task success.

[alk.py](pressroom/alk.py) also accepts a trusted asynchronous target with `call(AgentInput)` returning an `AgentResponse` whose content is one JSON action. The most recent user message contains the snapshot. An external agent can be kept in a separate service with this target as its adapter.

| File | Reproduce or inspect |
| --- | --- |
| [3,000 shifts](reports/baselines.json) | Seeds 6000–6249 per level. Planner passed all 750. Idle and fabricated receipts passed zero each. |
| [ALK run](reports/alk.json) | Five agents at seed 42 on three levels, including the trained policy. |
| [Trace and evals](reports/trace-42.json) | Twelve cases, 214 recorded step spans and 36 comparisons. Check exact feasible value, explicit dispatch and zero rejected commands separately. |
| [Trace view](reports/trace.png) | Inspect a recorded case in the console. |

The earliest-deadline policy's trace shows why a plausible first choice can be expensive. The first accepted print for hard 42 blocks a 99-point ticket. The planner prices whole feasible sequences after checking the actual stock. It recovers the lost 36 points. The exact-value eval is deliberately stricter than the 95% pass rule.

## Credits

Built for the event in December 2026 with AI assistance from OpenAI Codex under human direction. The simulator, fixtures, planner, training loop, UI and tests were created during the event. No pre-event application code was used. The libraries and DM Sans and DM Mono typefaces predate the project. [Font licenses](ui/type.txt).
