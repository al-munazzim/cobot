# Offline Cobot probes (partial #3)

Base: ultanio/cobot 8ca93848a844756a38a6058c146b4637d5d91fb6. Linux UID 1000,
Docker, pytest==9.0.2. Requires the local project image with the exact image ID
in driver.py (1a53072b1c3c…); no pull. This is not yet a portable image build.
The entry point also checks the concatenated sorted cobot/**/*.py source hash.
Run from repository root with Docker access (EVAL_SUDO=1 for sudo -n docker):

```
pytest -q eval/test_memory.py
MISSING_HISTORY=1 pytest -q eval/test_memory.py
```

Local run: pass in 11.81 s; replacing retained state with a clean directory
failed specifically at `Missing restored history` (exit 1, 7.56 s). The positive
case checks exact recall, previous user input in the actual PPQ request, and
absence after clean reset. Each boot checks readiness with a new sender.
Resolved plugins: config, communication, logger, workspace, session, persistence,
context, ppq, filedrop, loop. No tool provider. Scripted loopback model, no token
accounting. Raw synthetic requests stay in the temporary trial directory.
FileDrop does not echo request IDs: serialize sends; use inbox deltas and check
reply ID and routing. A delayed new-ID duplicate during another request from
the same sender cannot be identified by transport alone. No live results.

## Optional Inspect comparison

Install `inspect-ai==0.3.298` in a separate venv (tested with Python 3.13).
From the repository root, with the appropriate environment for each command:

```
pytest -q eval
python eval/run_inspect.py
```

Each invocation creates fresh trials. The Inspect solver runs the same three
host functions serially. It never calls `generate`: `mockllm/model` is an unused
placeholder, not a substitute for Cobot. The scorer records assertion failures
and timeouts as zero; the wrapper returns nonzero for failures, missing passing
samples or runner errors. Inspect logs are temporary. To exercise all three
negative controls, prefix either command with
`MISSING_HISTORY=1 CROSSED_REPLY=1 BAD_CSV=1`.

Local offline comparison: both runners passed all three scenarios twice.
Both exited 1 on the combined controls with `Crossed reply`, `Missing restored
history` and `Incorrect CSV`. These were concurrent suites with independent
random IDs, not paired timing benchmarks.

Run `MISSING_REPLY=1 pytest -q eval` and `MISSING_REPLY=1 python eval/run_inspect.py`
separately from the other controls. After readiness, the adapter discards the
first validated memory reply before delivery and keeps polling until the real
90 s deadline. No reply to discard is an injection error, not a successful
control. Both runners exited 1 twice with a missing FileDrop reply timeout;
isolation and recovery passed. On repeat, each runner's dedicated TMPDIR was
empty and all three observed trial container IDs per runner were gone on exit.

## Redacted offline results

Run from a clean Git checkout. Use a fresh output file per invocation:

```
out=$(mktemp -d)
EVAL_JSONL="$out/pytest.jsonl" pytest -q eval
EVAL_JSONL="$out/inspect.jsonl" python eval/run_inspect.py
```

Both runners append one row per started scenario on return or exception,
including teardown time. `revision` is Git HEAD, not a hash of local edits.
The public synthetic seed drives fixture senders and codes, not transport IDs.
`advertised_tools` sums definitions over non-readiness requests (2 × 6 for
recovery); `tool_calls` counts handler events including the failed read (5),
or zero without a tool provider. Incomplete measurements have a reason.
Only fixed diagnostics are exported; do not publish raw runner logs.
Check runner exit status separately (zero normally, nonzero for controls).
Then validate each file, including after a runner failure:

```
python3 eval/check_results.py pytest "$out/pytest.jsonl"
python3 eval/check_results.py inspect-ai "$out/inspect.jsonl"
```

Append `--profile negative` for the combined controls or `--profile missing-reply`
for reply loss. Exit zero means exactly one expected outcome per scenario,
including the expected failures and diagnostics, not three passing trials.
Missing, duplicate and skipped trials are errors. Use a fresh file: rows from
different invocations of the same revision cannot reliably be distinguished.

## Sender isolation

```
pytest -q eval/test_isolation.py
CROSSED_REPLY=1 pytest -q eval/test_isolation.py
```

On one instance A and B store separate random codes, then A and B recall them.
Check all four model requests for the other sender ID or code, each recall for
the sender's own history, and each reply for routing and exact content. Local
pass: 7.20 s. Swapping the two returned payloads on the host after FileDrop
routing checks failed with `Crossed reply` (exit 1, 7.05 s). This negative
control tests content attribution, not an injected transport failure.

## Invoice recovery

```
pytest -q eval
BAD_CSV=1 pytest -q eval/test_tools.py
```

Only this scenario loads the read-only external `invoice_tools` plugin.
Check both advertised tools on six model requests separately from the five
handler events: transient error, retry, two more reads and one exclusive
write. Check the invoice directory contents, unchanged inputs and exact CSV.
The host-side negative control changes 362 to 363 after the reply and must
fail with `Incorrect CSV` (exit 1).
