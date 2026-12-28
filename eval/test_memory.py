import os


from driver import Trial
from results import run_trial


def memory(trial, rng, missing_history=False):
    sender, code = rng.randbytes(16).hex(), rng.randbytes(16).hex()
    question = 'What is my project code?'
    trial.start()
    reply, _ = trial.send(sender, f'Remember project {code}',
                          drop_reply=os.getenv('MISSING_REPLY') == '1')
    assert reply == 'Stored'
    if missing_history:
        trial.start()
    else:
        trial.restart()
    reply, calls = trial.send(sender, question)
    request, = calls
    messages = request['messages']
    restored = any(m['role'] == 'user' and code in m['content'] for m in messages[:-1])
    assert restored, 'Missing restored history'
    assert code not in messages[-1]['content']
    assert reply == code
    trial.start()
    reply, calls = trial.send(sender, question)
    request, = calls
    assert all(code not in m['content'] for m in request['messages'])
    assert reply == 'Unknown'


def restart_memory(rng, counts):
    with Trial() as trial:
        memory(trial, rng, os.getenv('MISSING_HISTORY') == '1')
        counts.update(tool_calls=0, advertised_tools=trial.advertised)


def test_restart_memory():
    run_trial(restart_memory, 'pytest')
