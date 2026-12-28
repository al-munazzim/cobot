"""Offline trial boundary shared by pytest and Inspect. Never serialize exceptions."""
import json
import os
import random
import secrets
import subprocess
import time
from importlib.metadata import version
from pathlib import Path

from driver import IMAGE

CONTROLS = {
    'sender_isolation': ('CROSSED_REPLY',),
    'restart_memory': ('MISSING_HISTORY', 'MISSING_REPLY'),
    'recovery': ('BAD_CSV',),
}
DIAGNOSTICS = ('Crossed reply', 'Missing restored history', 'Incorrect CSV',
               'Foreign code in model input', 'Foreign sender in model input',
               'Missing sender history', 'Incorrect sender recall', 'Stale reply',
               'Duplicate reply', 'Misrouted reply', 'Duplicate or mismatched reply ID')


def run_trial(case, runner):
    name = case.__name__
    seed = secrets.token_hex(16)
    rng = random.Random(seed)
    path = os.getenv('EVAL_JSONL')
    counts = {}
    record: dict = {}
    if path:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True,
                                           cwd=Path(__file__).parent).strip()
        record.update(scenario=name, runner=runner, runner_version=version(runner),
                      revision=revision, image=IMAGE, mode='offline', seed=seed,
                      model='scripted', settings={'sampling': 'none'},
                      controls=[c for c in CONTROLS[name] if os.getenv(c) == '1'],
                      tokens=None, tokens_unavailable='stub reports no usage')
    verdict, diagnostic = 'infrastructure_error', 'Trial did not complete'
    start = time.monotonic()
    try:
        case(rng, counts)
    except AssertionError as error:
        # pytest assertion rewriting can append raw values after the first line.
        first = str(error).partition('\n')[0]
        verdict = 'fail'
        diagnostic = first if first in DIAGNOSTICS else 'Scenario assertion failed'
        raise
    except TimeoutError:
        verdict, diagnostic = 'timeout', 'Trial deadline or reply timeout'
        raise
    else:
        verdict, diagnostic = 'pass', 'Passed'
    finally:
        if path:
            record.update(elapsed_s=round(time.monotonic() - start, 3),
                          verdict=verdict, diagnostic=diagnostic)
            if counts:
                record.update(counts)
            else:
                record.update(tool_calls=None, advertised_tools=None,
                              tools_unavailable='Incomplete observations')
            with open(path, 'a', encoding='utf-8') as output:
                print(json.dumps(record, sort_keys=True), file=output)
