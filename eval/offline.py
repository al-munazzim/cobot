"""Container entry point: loopback-only model plus the unmodified Cobot CLI."""
import hashlib
import json
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def invoice_turn(messages):
    results = [m['content'] for m in messages if m['role'] == 'tool']
    step = len(results)
    if step and results[0] != 'Temporary read error':
        return {'role': 'assistant', 'content': 'Unexpected first result'}
    if step < 4:
        name = 'read_invoice'
        args = {'file': ['a.txt', 'a.txt', 'b.txt', 'c.txt'][step]}
    elif step == 4 and all(v.isdecimal() for v in results[1:]):
        name = 'write_summary'
        rows = ''.join(f'{key}.txt,{v}\n' for key, v in zip('abc', results[1:]))
        args = {'csv': f'file,cents\n{rows}total,{sum(map(int, results[1:]))}\n'}
    else:
        ok = step == 5 and results[-1] == 'Written'
        return {'role': 'assistant', 'content': 'Done' if ok else 'Unexpected result'}
    return {'role': 'assistant', 'content': '', 'tool_calls': [{
        'id': f'call_{step}', 'type': 'function',
        'function': {'name': name, 'arguments': json.dumps(args)},
    }]}


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/v1/chat/completions':
            return self.send_error(404)
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        with Path('/trial/calls').open('a') as log:
            print(json.dumps(req), file=log)
        users = [m['content'] for m in req['messages'] if m['role'] == 'user']
        prompt = users[-1].strip()
        pattern = r'Remember project ([0-9a-f]{32})$'
        if prompt.endswith('Ping?'):
            text = 'Pong'
        elif re.search(pattern, prompt):
            text = 'Stored'
        elif prompt.endswith('What is my project code?'):
            codes = [m[1] for u in users[:-1] if (m := re.search(pattern, u.strip()))]
            text = codes[-1] if codes else 'Unknown'
        else:
            text = 'Unexpected input'
        message = {'role': 'assistant', 'content': text}
        if prompt.endswith('Write summary.csv.'):
            message = invoice_turn(req['messages'])
        reason = 'tool_calls' if message.get('tool_calls') else 'stop'
        body = json.dumps({'choices': [{'message': message, 'finish_reason': reason}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    source = b''.join(p.read_bytes() for p in sorted(Path('cobot').rglob('*.py')))
    if hashlib.sha256(source).hexdigest() != 'ec67814c3ab7fc3547a3c8bf25ca8e3ea8bde8a4aeb97700e0301fdaf4833706':
        raise RuntimeError('Unexpected Cobot source')
    server = HTTPServer(('127.0.0.1', 8080), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    subprocess.run(['cobot', 'run', '--continue', '-c', '/trial/.cobot/cobot.yml'], check=True, timeout=300)
