import json
import os
from uuid import uuid4

from driver import Trial


def isolation(trial, crossed_reply=False):
    senders = [uuid4().hex for _ in range(2)]
    codes = [uuid4().hex for _ in range(2)]
    assert len(set(senders + codes)) == 4
    trial.start()
    answers = []
    for recall in (False, True):
        for i, sender in enumerate(senders):
            remember = f'Remember project {codes[i]}'
            prompt = 'What is my project code?' if recall else remember
            reply, calls = trial.send(sender, prompt)
            request, = calls
            raw = json.dumps(request)
            assert codes[1-i] not in raw, 'Foreign code in model input'
            assert senders[1-i] not in raw, 'Foreign sender in model input'
            messages = request['messages']
            current = messages[-1]
            assert current['role'] == 'user' and current['content'].strip().endswith(prompt)
            if recall:
                assert codes[i] not in current['content']
                assert any(m['role'] == 'user' and m['content'].strip().endswith(remember)
                           for m in messages[:-1]), 'Missing sender history'
                answers.append(reply)
            else:
                assert reply == 'Stored'

    # Fault injection after the driver's independent inbox/envelope checks.
    if crossed_reply:
        answers.reverse()
    for i, answer in enumerate(answers):
        assert answer != codes[1-i], 'Crossed reply'
        assert answer == codes[i], 'Incorrect sender recall'


def sender_isolation():
    with Trial() as trial:
        isolation(trial, os.getenv('CROSSED_REPLY') == '1')


def test_sender_isolation():
    sender_isolation()
