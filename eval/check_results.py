"""Validate one offline invocation without echoing raw results."""
import argparse
import json
from pathlib import Path

from results import CONTROLS

PROFILES = {
    'normal': {},
    'negative': {
        'sender_isolation': (['CROSSED_REPLY'], 'fail', 'Crossed reply'),
        'restart_memory': (['MISSING_HISTORY'], 'fail', 'Missing restored history'),
        'recovery': (['BAD_CSV'], 'fail', 'Incorrect CSV'),
    },
    'missing-reply': {
        'restart_memory': (['MISSING_REPLY'], 'timeout', 'Trial deadline or reply timeout'),
    },
}


def check(lines, runner, profile):
    missing = set(CONTROLS)
    revision = None
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except ValueError:
            raise ValueError(f'line {number}: invalid JSON') from None
        name = row.get('scenario') if isinstance(row, dict) else None
        if not isinstance(name, str) or name not in CONTROLS:
            raise ValueError(f'line {number}: unknown scenario')
        if name not in missing:
            raise ValueError(f'{name}: duplicate trial')
        missing.remove(name)
        if row.get('runner') != runner or row.get('mode') != 'offline':
            raise ValueError(f'{name}: wrong runner or mode')
        if revision is None:
            revision = row.get('revision')
        if not isinstance(revision, str) or not revision or row.get('revision') != revision:
            raise ValueError(f'{name}: missing or mixed revision')
        if row.get('verdict') in ('skip', 'skipped'):
            raise ValueError(f'{name}: skipped trial')
        actual = (row.get('controls'), row.get('verdict'), row.get('diagnostic'))
        if actual != PROFILES[profile].get(name, ([], 'pass', 'Passed')):
            raise ValueError(f'{name}: unexpected controls or outcome')
    if missing:
        raise ValueError('missing trials: ' + ', '.join(sorted(missing)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runner', choices=('pytest', 'inspect-ai'))
    parser.add_argument('path', type=Path)
    parser.add_argument('--profile', choices=PROFILES, default='normal')
    args = parser.parse_args()
    try:
        with args.path.open(encoding='utf-8') as stream:
            check(stream, args.runner, args.profile)
    except (OSError, UnicodeError):
        parser.error('cannot read UTF-8 results')
    except ValueError as error:
        parser.error(str(error))
    print(f'{args.runner} {args.profile}: {len(CONTROLS)} expected outcomes')