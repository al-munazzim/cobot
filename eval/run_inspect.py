"""Optional offline Inspect adapter. Cobot alone calls the scripted endpoint."""
import asyncio
import tempfile

from inspect_ai import Task, eval as evaluate, task
from inspect_ai.dataset import Sample
from inspect_ai.scorer import Score, accuracy, scorer
from inspect_ai.solver import solver

from results import run_trial
from test_isolation import sender_isolation
from test_memory import restart_memory
from test_tools import recovery

CASES = {fn.__name__: fn for fn in (sender_isolation, restart_memory, recovery)}


@solver
def run_cobot():
    async def solve(state, generate):
        try:
            await asyncio.to_thread(run_trial, CASES[state.sample_id], 'inspect-ai')
        except AssertionError as error:
            state.metadata['failure'] = str(error) or 'Scenario assertion failed'
        except TimeoutError:
            state.metadata['failure'] = 'Timeout: missing FileDrop reply'
        else:
            state.metadata['passed'] = True
        return state
    return solve


@scorer(metrics=[accuracy()])
def host_checks():
    async def score(state, target):
        if state.metadata.get('passed'):
            return Score(value=1, explanation='Passed')
        return Score(value=0, explanation=state.metadata['failure'])
    return score


@task
def offline():
    return Task(dataset=[Sample(id=name, input=name) for name in CASES],
                solver=run_cobot(), scorer=host_checks())


def main():
    if not __debug__:
        raise RuntimeError('Scenario assertions require unoptimized Python')
    with tempfile.TemporaryDirectory() as logs:
        result, = evaluate(offline(), model='mockllm/model', max_samples=1,
                           log_dir=logs, display='none', fail_on_error=False)
        passed = []
        for sample in result.samples or []:
            if sample.error or not sample.scores:
                print(sample.id, 'Runner error')
                continue
            score = sample.scores['host_checks']
            print(sample.id, score.explanation)
            if score.value == 1:
                passed.append(sample.id)
        if result.status != 'success' or sorted(passed) != sorted(CASES):
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
