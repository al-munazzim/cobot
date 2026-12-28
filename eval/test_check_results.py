import json

import pytest

from check_results import check


@pytest.fixture
def rows():
    return [dict(scenario=name, runner='pytest', mode='offline', revision='abc',
                 controls=[], verdict='pass', diagnostic='Passed')
            for name in ('recovery', 'restart_memory', 'sender_isolation')]


def test_complete(rows):
    check(map(json.dumps, rows), 'pytest', 'normal')
    rows[1].update(controls=['MISSING_REPLY'], verdict='timeout',
                   diagnostic='Trial deadline or reply timeout')
    check(map(json.dumps, rows), 'pytest', 'missing-reply')


def test_incomplete(rows):
    with pytest.raises(ValueError, match='missing trials: recovery'):
        check(map(json.dumps, rows[1:]), 'pytest', 'normal')
    with pytest.raises(ValueError, match='duplicate'):
        check(map(json.dumps, [rows[0], rows[0], rows[2]]), 'pytest', 'normal')
    with pytest.raises(ValueError, match='invalid JSON'):
        check([*map(json.dumps, rows), '{'], 'pytest', 'normal')


@pytest.mark.parametrize('change,reason', [
    ({'verdict': 'skipped'}, 'skipped'),
    ({'verdict': 'infrastructure_error'}, 'outcome'),
    ({'controls': ['BAD_CSV']}, 'controls'),
    ({'scenario': 'unknown'}, 'unknown'),
    ({'revision': 'def'}, 'revision'),
    ({'runner': 'inspect-ai'}, 'runner'),
    ({'mode': 'live'}, 'mode'),
])
def test_unexpected(rows, change, reason):
    rows[1].update(change)
    with pytest.raises(ValueError, match=reason):
        check(map(json.dumps, rows), 'pytest', 'normal')