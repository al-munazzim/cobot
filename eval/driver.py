"""Synchronous FileDrop adapter. Only one request in flight across all senders."""
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from uuid import uuid4

IMAGE = 'sha256:1a53072b1c3cf74278a8215cc557dced898880ea621502730881b1bb3c86926b'
CONFIG = '''
provider: ppq
ppq: {api_base: 'http://127.0.0.1:8080/v1', api_key: offline, model: scripted}
polling: {interval_seconds: 1}
plugins:
  policy: disable
  enabled: [workspace, persistence, communication, session, context, filedrop, ppq, loop]
filedrop: {base_dir: /trial/drop, identity: bot}
'''


def docker(*args, timeout=10):
    cmd = ['sudo', '-n', 'docker'] if os.getenv('EVAL_SUDO') == '1' else ['docker']
    return subprocess.check_output([*cmd, *args], text=True, timeout=timeout).strip()


class Trial:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.end = time.monotonic() + 300
        self.container = None
        self.seen = set()
        self.ids = set()
        self.advertised = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.stop()
        finally:
            self.temp.cleanup()

    def stop(self):
        if self.container:
            if docker('ps', '-aq', '--filter', f'id={self.container}'):
                docker('stop', '-t', '1', self.container)
            self.container = None

    def start(self, *, invoices=False):
        self.stop()
        self.state = self.root / uuid4().hex
        self.state.mkdir()
        (self.state / '.cobot').mkdir()
        config = CONFIG
        self.extra = []
        if invoices:
            plugin = Path(__file__).with_name('invoice_tools.py').resolve()
            self.extra = ['-v', f'{plugin}:/fixtures/invoice_tools.py:ro', '-e', 'PYTHONPATH=/fixtures']
            config = config.replace('loop]', 'loop, invoice_tools]\n  external: [invoice_tools]')
        (self.state / '.cobot/cobot.yml').write_text(config)

        self.drop = self.state / 'drop'
        self.restart()

    def restart(self):
        self.stop()
        stub = Path(__file__).with_name('offline.py').resolve()
        # A PID from the previous container is meaningless in a new namespace.
        (self.state / '.cobot/cobot.pid').unlink(missing_ok=True)
        self.container = docker(
            'run', '-d', '--rm', '--pull=never', '--network=none', '--user=1000:1000',
            '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=512m',
            '--cpus=1', '--pids-limit=64', '--log-opt=max-size=1m',
            '-e', 'HOME=/trial', '-e', 'COBOT_WORKSPACE=/trial/workspace',
            '-v', f'{self.state}:/trial', '-v', f'{stub}:/offline.py:ro',
            *self.extra, '--entrypoint=python', IMAGE, '/offline.py',
        )
        reply, _ = self.send(uuid4().hex, 'Ping?')
        if reply != 'Pong':
            raise RuntimeError('Readiness failed')

    def collect(self):
        return [json.loads(line) for line in (self.state / 'calls').read_text().splitlines()]

    def replies(self):
        return {p for p in self.drop.glob('*/inbox/*.json') if p.parents[1].name != 'bot'}

    def send(self, sender, content, *, drop_reply=False):
        deadline = min(self.end, time.monotonic() + 90)
        baseline = self.replies()
        if baseline - self.seen:
            raise AssertionError('Stale reply')
        calls = self.state / 'calls'
        offset = len(self.collect()) if calls.exists() else 0
        inbox = self.drop / 'bot' / 'inbox'
        inbox.mkdir(parents=True, exist_ok=True)
        mid = uuid4().hex
        tmp = inbox / mid
        tmp.write_text(json.dumps({'id': mid, 'from': sender, 'content': content}))
        tmp.rename(tmp.with_suffix('.json'))
        check = time.monotonic() + 2
        while time.monotonic() < deadline:
            time.sleep(0.05)
            if time.monotonic() >= check:
                docker('inspect', '--format={{.State.Running}}', self.container)
                check = time.monotonic() + 2
            fresh = self.replies() - baseline
            if not fresh:
                continue
            if len(fresh) != 1:
                raise AssertionError('Duplicate reply')
            path = fresh.pop()
            try:
                msg = json.loads(path.read_text())
            except json.JSONDecodeError:  # FileDrop writes replies in place
                continue
            if (path.parents[1].name, msg['from'], msg['to']) != (sender, 'bot', sender):
                raise AssertionError('Misrouted reply')
            if msg['id'] in self.ids or path.stem != msg['id']:
                raise AssertionError('Duplicate or mismatched reply ID')
            self.ids.add(msg['id'])
            if drop_reply:
                # Lose one validated delivery, not the request or the readiness ping.
                path.unlink()
                drop_reply = False
                continue
            self.seen.add(path)
            requests = self.collect()[offset:]
            if content != 'Ping?':
                self.advertised += sum(len(r.get('tools') or []) for r in requests)
            return msg['content'], requests
        if drop_reply:
            raise RuntimeError('No reply available for fault injection')
        raise TimeoutError('Missing FileDrop reply')
