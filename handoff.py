#!/usr/bin/env python3
"""Run coding agents with automatic and manual usage-limit handoff."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

LIMIT = re.compile(r"(?:usage[_ -]limit|rate[_ -]limit|quota[_ -](?:exceeded|exhausted)|insufficient[_ -]quota|too many requests|hit your limit|limit reached|out of (?:credits|usage)|(?:error|status|http)\s*[:=]?\s*429)", re.I)
MAX_OUTPUT = 65536
AGENTS = ('claude', 'codex', 'antigravity', 'openclaw', 'hermes')


def error_text(event):
    """Extract errors, avoiding ordinary assistant messages that mention limits."""
    if not isinstance(event, dict):
        return ''
    typ = str(event.get('type', '')).lower()
    subtype = str(event.get('subtype', '')).lower()
    if event.get('is_error') is True or event.get('status') == 'failed' or 'error' in typ or 'error' in subtype or typ in ('turn.failed', 'thread.error'):
        return json.dumps(event, ensure_ascii=False)
    return ''


def execute(agent, project, prompt, run):
    commands = {
        'claude': ['claude', '-p', '--output-format', 'stream-json', '--verbose', prompt],
        'codex': ['codex', 'exec', '--json', '--skip-git-repo-check', prompt],
        'antigravity': ['agy', '-p', prompt],
        'openclaw': ['openclaw', 'agent', 'exec', '--cwd', str(project), prompt],
        'hermes': ['hermes', 'chat', '-q', prompt],
    }
    cmd = commands[agent]
    print(f'[handoff] Starting {agent} in {project}', flush=True)
    try:
        proc = subprocess.Popen(cmd, cwd=project, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        print(f'[handoff] Executable {cmd[0]} for {agent} is not on PATH.', file=sys.stderr)
        return 127, False
    tail = ''
    errors = ''
    plain = ''
    success = False
    assert proc.stdout is not None
    for raw in iter(proc.stdout.readline, b''):
        line = raw.decode('utf-8', errors='replace')
        try:
            event = json.loads(line)
        except ValueError:
            print(line, end='', flush=True)
            plain = (plain + line)[-MAX_OUTPUT:]
            tail = (tail + line)[-MAX_OUTPUT:]
            continue
        errors = (errors + error_text(event))[-MAX_OUTPUT:]
        if isinstance(event, dict) and (event.get('type') == 'turn.completed' or (event.get('type') == 'result' and event.get('is_error') is False)):
            success = True
        # Preserve the complete events for the next agent, while presenting readable text.
        tail = (tail + line)[-MAX_OUTPUT:]
        if isinstance(event, dict):
            item = event.get('item') or {}
            if isinstance(item, dict) and item.get('type') == 'agent_message':
                print(item.get('text', ''), flush=True)
            elif event.get('type') == 'result':
                print(event.get('result', ''), flush=True)
            elif event.get('type') == 'assistant':
                message = event.get('message') or {}
                for block in message.get('content', []) if isinstance(message, dict) else []:
                    if isinstance(block, dict) and block.get('type') == 'text':
                        print(block.get('text', ''), flush=True)
            elif error_text(event):
                print('[handoff] Agent error: ' + error_text(event), file=sys.stderr, flush=True)
    status = proc.wait()
    # Keep previous attempts so a failed fallback cannot erase the original context.
    history = run / 'previous-output.txt'
    with history.open('a', encoding='utf-8') as output:
        output.write(f'\n--- {agent} attempt ---\n{tail}\n')
    detected = bool(not (status == 0 and success) and (LIMIT.search(errors) or (status != 0 and LIMIT.search(plain))))
    return status, detected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--first', choices=AGENTS, default='claude')
    p.add_argument('--agents', help='Comma-separated fallback order, for example claude,codex,antigravity')
    p.add_argument('--dir', default='.', help='Project directory')
    p.add_argument('--resume', metavar='RUN_DIR', help='Manually hand off a saved run')
    p.add_argument('--to', choices=AGENTS, help='Agent to use with --resume')
    p.add_argument('task', nargs='?', help='Task for a new run')
    a = p.parse_args()
    if a.resume:
        if not a.to or a.task or a.agents:
            p.error('--resume requires --to and no task')
        run = Path(a.resume).expanduser().resolve()
        try:
            meta = json.loads((run / 'run.json').read_text(encoding='utf-8'))
            project = Path(meta['project'])
            task = meta['task']
        except (OSError, ValueError, KeyError) as e:
            p.error(f'cannot read saved run: {e}')
        if not project.is_dir():
            p.error('saved project directory does not exist')
        order = [a.to]
        continuation = True
    else:
        if not a.task or a.to:
            p.error('provide a task; --to is only valid with --resume')
        project = Path(a.dir).expanduser().resolve()
        if not project.is_dir():
            p.error('project directory does not exist')
        task = a.task
        state = Path.home() / '.local' / 'state' / 'agent-handoff'
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix='run-', dir=state))
        (run / 'run.json').write_text(json.dumps({'project': str(project), 'task': task, 'created': datetime.now(timezone.utc).isoformat()}, indent=2), encoding='utf-8')
        (run / 'checkpoint.md').write_text('# Task\n\n' + task + '\n', encoding='utf-8')
        if a.agents:
            order = [name.strip() for name in a.agents.split(',')]
            if len(order) < 2 or len(set(order)) != len(order) or any(name not in AGENTS for name in order):
                p.error('--agents requires at least two distinct supported agents')
        else:
            order = [a.first, 'codex' if a.first != 'codex' else 'claude']
        continuation = False
    print(f'[handoff] Saved run: {run}', flush=True)
    suggested = order[1] if len(order) > 1 else ('codex' if order[0] != 'codex' else 'claude')
    print(f'[handoff] Manual handoff: python3 {Path(__file__).resolve()} --resume {run} --to {suggested}', flush=True)
    for index, agent in enumerate(order):
        if continuation or index:
            prompt = (f'Continue this task: {task}\n\nRead the handoff checkpoint at {run / "checkpoint.md"} '
                      f'and the previous agent output at {run / "previous-output.txt"} if present. '
                      'Inspect the project and working tree, continue from the actual state, and verify prior work.')
        else:
            prompt = (f'Task: {task}\n\nWork in the current project. If permitted, maintain a concise '
                      f'handoff checkpoint at {run / "checkpoint.md"}: decisions, files changed, checks and next steps. '
                      'Do not put secrets in it. If you cannot write it, continue the task normally.')
        status, detected = execute(agent, project, prompt, run)
        if index + 1 < len(order) and detected:
            print(f'\n[handoff] Usage limit detected; switching agents to {order[index + 1]}.\n', flush=True)
            continue
        if detected:
            print('[handoff] Usage limit detected; no further automatic switch.', file=sys.stderr)
            return status or 1
        if status:
            print(f'[handoff] {agent} exited with status {status}; no usage limit recognized. Use the manual handoff above if needed.', file=sys.stderr)
            return status if status > 0 else 1
        return 0
    return 1


if __name__ == '__main__':
    sys.exit(main())
