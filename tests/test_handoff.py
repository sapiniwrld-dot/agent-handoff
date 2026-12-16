import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'handoff.py'


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.project = self.root / 'project'
        self.project.mkdir()
        self.env = dict(os.environ, HOME=str(self.root), PATH=str(self.bin) + os.pathsep + os.environ['PATH'])

    def cli(self, name, events, status=0):
        path = self.bin / name
        payload = '\n'.join(json.dumps(event) for event in events)
        path.write_text('#!/bin/sh\ncat <<\'EVENTS\'\n' + payload + '\nEVENTS\nexit ' + str(status) + '\n')
        path.chmod(0o755)

    def run_task(self, first):
        return subprocess.run([sys.executable, str(SCRIPT), '--first', first, '--dir', str(self.project), 'test task'], env=self.env, capture_output=True, text=True)

    def test_switches_in_both_directions_and_saves_history(self):
        for first, second in [('claude', 'codex'), ('codex', 'claude')]:
            with self.subTest(first=first):
                self.cli(first, [{'type': 'error', 'error': {'type': 'rate_limit_error'}}])
                self.cli(second, [{'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'fallback worked'}}, {'type': 'turn.completed'}])
                result = self.run_task(first)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('switching agents', result.stdout)
                self.assertIn('fallback worked', result.stdout)
                path = next(line.split(': ', 1)[1] for line in result.stdout.splitlines() if line.startswith('[handoff] Saved run:'))
                history = (Path(path) / 'previous-output.txt').read_text()
                self.assertIn(first + ' attempt', history)
                self.assertIn(second + ' attempt', history)

    def test_does_not_switch_after_success_or_unrelated_error(self):
        self.cli('claude', [{'type': 'error', 'error': {'type': 'rate_limit_error'}}, {'type': 'result', 'is_error': False, 'result': 'finished'}])
        result = self.run_task('claude')
        self.assertEqual(result.returncode, 0)
        self.assertNotIn('switching agents', result.stdout)

    def test_custom_chain_uses_each_cli_in_order(self):
        for name in ('claude', 'codex', 'agy', 'openclaw'):
            path = self.bin / name
            path.write_text('#!/bin/sh\necho "usage limit reached"\nexit 1\n')
            path.chmod(0o755)
        path = self.bin / 'hermes'
        path.write_text('#!/bin/sh\necho "Hermes finished"\n')
        path.chmod(0o755)
        result = subprocess.run([sys.executable, str(SCRIPT), '--agents', 'claude,codex,antigravity,openclaw,hermes', '--dir', str(self.project), 'test task'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ('codex', 'antigravity', 'openclaw', 'hermes'):
            self.assertIn('switching agents to ' + name, result.stdout)
        self.assertIn('Hermes finished', result.stdout)
        self.cli('claude', [{'type': 'error', 'message': 'authentication failed'}], 1)
        result = self.run_task('claude')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('switching agents', result.stdout)


if __name__ == '__main__':
    unittest.main()
