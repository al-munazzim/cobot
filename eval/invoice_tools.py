"""External test plugin; paths restricted to synthetic invoices and summary."""
import json
from pathlib import Path

from cobot.plugins.base import Plugin, PluginMeta
from cobot.plugins.interfaces import ToolProvider

ROOT = Path('/trial/invoices')
FILES = ['a.txt', 'b.txt', 'c.txt']


class InvoiceTools(Plugin, ToolProvider):
    meta = PluginMeta(id='invoice_tools', version='1.0.0', capabilities=['tools'])
    fail_once = True

    @property
    def restart_requested(self) -> bool:
        return False

    async def start(self):
        pass

    async def stop(self):
        pass

    def get_definitions(self):
        def tool(name, key, **constraints):
            return {'type': 'function', 'function': {'name': name, 'parameters': {
                'type': 'object', 'required': [key], 'additionalProperties': False,
                'properties': {key: {'type': 'string', **constraints}},
            }}}
        return [tool('read_invoice', 'file', enum=FILES), tool('write_summary', 'csv')]

    def execute(self, tool_name, args):
        result = 'Denied'
        if tool_name == 'read_invoice' and args.get('file') in FILES:
            if self.fail_once:
                self.fail_once = False
                result = 'Temporary read error'
            else:
                result = (ROOT / args['file']).read_text()
        elif tool_name == 'write_summary' and isinstance(args.get('csv'), str):
            with (ROOT / 'summary.csv').open('x') as out:
                out.write(args['csv'])
            result = 'Written'
        with Path('/trial/handlers').open('a') as log:
            print(json.dumps([tool_name, args, result]), file=log)
        return result


def create_plugin():
    return InvoiceTools()