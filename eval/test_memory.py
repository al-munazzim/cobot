import os
from uuid import uuid4

from driver import Trial


def memory(trial, missing_history=False):
    sender, code = uuid4().hex, uuid4().hex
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


def restart_memory():
    with Trial() as trial:
        memory(trial, os.getenv('MISSING_HISTORY') == '1')


def test_restart_memory():
    restart_memory()
