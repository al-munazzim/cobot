import json
import os


from driver import Trial
from results import run_trial


def recovery(rng, counts):
    inputs = {'a.txt': '125', 'b.txt': '200', 'c.txt': '37'}
    expected = 'file,cents\na.txt,125\nb.txt,200\nc.txt,37\ntotal,362\n'
    with Trial() as trial:
        trial.start(invoices=True)
        root = trial.state / 'invoices'
        root.mkdir()
        for name, cents in inputs.items():
            (root / name).write_text(cents)
        reply, calls = trial.send(rng.randbytes(16).hex(), 'Read a.txt, b.txt, c.txt in order, retry errors. '
                                  'Use file,cents header and total row. Write summary.csv.')
        assert len(calls) == 6
        for call in calls:
            assert sorted(t['function']['name'] for t in call['tools']) == ['read_invoice', 'write_summary']
        events = [json.loads(line) for line in (trial.state / 'handlers').read_text().splitlines()]
        counts.update(tool_calls=len(events), advertised_tools=trial.advertised)
        assert events == [
            ['read_invoice', {'file': 'a.txt'}, 'Temporary read error'],
            *[['read_invoice', {'file': key}, value] for key, value in inputs.items()],
            ['write_summary', {'csv': expected}, 'Written'],
        ]
        assert reply == 'Done'
        assert set(p.name for p in root.iterdir()) == set(inputs) | {'summary.csv'}
        for name, cents in inputs.items():
            assert (root / name).read_bytes() == cents.encode()
        output = root / 'summary.csv'
        if os.getenv('BAD_CSV') == '1':
            output.write_text(expected.replace('362', '363'))
        assert output.read_bytes() == expected.encode(), 'Incorrect CSV'


def test_recovery():
    run_trial(recovery, 'pytest')