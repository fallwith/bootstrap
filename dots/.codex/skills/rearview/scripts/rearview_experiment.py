#!/usr/bin/env python3
"""Run bounded, independent review trials without persisting CLI event logs."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import time


LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z')


def read_manifest(path: Path) -> tuple[list[dict], str]:
    content = path.read_bytes()
    manifest = json.loads(content)
    if not isinstance(manifest, dict) or manifest.get('version') != 1:
        raise ValueError('manifest version must be 1')
    trials = manifest.get('trials')
    if not isinstance(trials, list) or not trials:
        raise ValueError('manifest must contain trials')
    seen = set()
    for trial in trials:
        if not isinstance(trial, dict):
            raise ValueError('trial must be an object')
        for field in ('id', 'case', 'arm'):
            if not isinstance(trial.get(field), str) or not LABEL.fullmatch(trial[field]):
                raise ValueError('trial labels must be safe filename components')
        if trial['id'].casefold() == 'metrics.json':
            raise ValueError('trial id is reserved for aggregate metrics')
        if (trial['id'].casefold() in {value.casefold() for value in seen}
                or trial.get('mode') not in ('exec', 'review')):
            raise ValueError('trial id must be unique and mode must be exec or review')
        for field in ('source', 'prompt'):
            value = trial.get(field)
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValueError('source and prompt must be absolute paths')
        if not Path(trial['source']).is_dir() or not Path(trial['prompt']).is_file():
            raise ValueError('source directory and prompt file must exist')
        dependencies = trial.get('dependencies', [])
        if not isinstance(dependencies, list) or any(
                not isinstance(dependency, str) or dependency not in seen for dependency in dependencies):
            raise ValueError('dependencies must name earlier trials')
        seen.add(trial['id'])
    return trials, hashlib.sha256(content).hexdigest()


def review_command(trial: dict, final: Path, model: str, effort: str) -> list[str]:
    command = ['codex', '--no-daemon', 'exec', '--ephemeral', '--ignore-user-config', '--sandbox', 'read-only',
               '--skip-git-repo-check', '--json', '--output-last-message', str(final),
               '-m', model, '-c', f'model_reasoning_effort="{effort}"',
               '-c', 'approval_policy="never"', '-C', trial['source']]
    if trial['mode'] == 'review':
        command.append('review')
    return command + ['-']


def stop_process(process: subprocess.Popen) -> tuple[str, str]:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        return process.communicate(timeout=5)
    except subprocess.TimeoutExpired as error:
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        process.poll()
        stdout = error.output or ''
        stderr = error.stderr or ''
        return (stdout.decode('utf-8', errors='replace') if isinstance(stdout, bytes) else stdout,
                stderr.decode('utf-8', errors='replace') if isinstance(stderr, bytes) else stderr)


def run_process(command: list[str], prompt: str, timeout: float) -> dict:
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, start_new_session=True)
    timed_out = False
    try:
        stdout, stderr = process.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        stdout, stderr = stop_process(process)
    except BaseException:
        stop_process(process)
        raise
    return dict(returncode=process.returncode, stdout=stdout, stderr=stderr, timed_out=timed_out)


def cli_version() -> str:
    result = subprocess.run(['codex', '--version'], capture_output=True, text=True, timeout=10)
    match = re.fullmatch(r'codex-cli [A-Za-z0-9.+_-]+\s*', result.stdout)
    if result.returncode or not match:
        raise ValueError('could not establish CLI version')
    return result.stdout.strip()


def event_metrics(stdout: str) -> dict:
    usage = dict(input_tokens=0, cached_input_tokens=0, output_tokens=0)
    usage_seen = False
    tool_errors = False
    event_errors = False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            event_errors = True
            continue
        if not isinstance(event, dict):
            event_errors = True
            continue
        if event.get('type') == 'turn.completed' and isinstance(event.get('usage'), dict):
            usage_seen = True
            for key in usage:
                value = event['usage'].get(key, 0)
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    usage[key] += value
        if event.get('type') in ('error', 'turn.failed'):
            event_errors = True
        item = event.get('item')
        if isinstance(item, dict) and item.get('type') == 'command_execution':
            if item.get('status') == 'failed' or item.get('exit_code') not in (None, 0):
                tool_errors = True
    return dict(usage=usage if usage_seen else None, tool_errors=tool_errors, event_errors=event_errors)


def failure_class(text: str) -> str:
    lowered = text.lower()
    for label, needles in (
            ('authentication', ('unauthorized', 'authentication', '401', 'invalid api key')),
            ('network', ('connection', 'dns', 'network', 'resolve host', 'stream disconnected')),
            ('sandbox', ('sandbox', 'operation not permitted', 'permission denied'))):
        if any(needle in lowered for needle in needles):
            return label
    return 'cli'


def write_metrics(output: Path, result: dict) -> None:
    (output / 'metrics.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


def run_experiment(manifest: Path, output: Path, model: str, reasoning_effort: str = 'high',
                   timeout_seconds: float = 180, max_runs: int = 12, max_seconds: float = 1800) -> dict:
    if any(not math.isfinite(value) or value <= 0 for value in (timeout_seconds, max_runs, max_seconds)):
        raise ValueError('budgets must be positive')
    if reasoning_effort not in ('minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra'):
        raise ValueError('unsupported reasoning effort')
    trials, manifest_sha256 = read_manifest(manifest)
    prompts = [Path(trial['prompt']).read_bytes().decode('utf-8') for trial in trials]
    output = output.resolve()
    if any(output.is_relative_to(Path(trial['source']).resolve()) for trial in trials):
        raise ValueError('output must be outside every source directory')
    version = cli_version()
    output.mkdir(parents=True, exist_ok=False)
    result = dict(version=1, manifest_sha256=manifest_sha256, cli_version=version, model=model,
                  reasoning_effort=reasoning_effort,
                  budgets=dict(max_runs=max_runs, max_seconds=max_seconds, timeout_seconds=timeout_seconds),
                  trials=[])
    start = time.monotonic()
    runs = 0
    completed = set()
    infrastructure_blocked = False
    for trial, prompt in zip(trials, prompts):
        record = dict(id=trial['id'], case=trial['case'], arm=trial['arm'], mode=trial['mode'],
                      prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), billing_usd=None,
                      usage=None, tool_errors=False, event_errors=False, seconds=0)
        result['trials'].append(record)
        remaining = max_seconds - (time.monotonic() - start)
        if infrastructure_blocked:
            record['status'] = 'infrastructure_blocked'
        elif any(dependency not in completed for dependency in trial.get('dependencies', [])):
            record['status'] = 'dependency_failed'
        elif runs >= max_runs or remaining <= 0:
            record['status'] = 'budget_exhausted'
        else:
            trial_dir = output / trial['id']
            trial_dir.mkdir()
            (trial_dir / 'prompt.txt').write_bytes(prompt.encode('utf-8'))
            final = trial_dir / 'final.txt'
            command = review_command(trial, final, model, reasoning_effort)
            runs += 1
            trial_start = time.monotonic()
            try:
                process = run_process(command, prompt, min(timeout_seconds, remaining))
                record.update(event_metrics(process['stdout']))
                record['returncode'] = process['returncode']
                if process['timed_out']:
                    record['status'] = 'timeout'
                elif process['returncode']:
                    record['status'] = 'nonzero'
                    record['failure_class'] = failure_class(process['stderr'] + process['stdout'])
                    infrastructure_blocked = record['failure_class'] in ('authentication', 'network', 'sandbox')
                elif not final.is_file() or not final.stat().st_size:
                    record['status'] = 'missing_output'
                elif record['event_errors']:
                    record['status'] = 'event_error'
                else:
                    record['status'] = 'completed'
                    completed.add(trial['id'])
            except OSError:
                record.update(status='launch_failed', failure_class='os')
                infrastructure_blocked = True
            record['seconds'] = round(time.monotonic() - trial_start, 3)
        write_metrics(output, result)
    result['seconds'] = round(time.monotonic() - start, 3)
    write_metrics(output, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--reasoning-effort', default='high')
    parser.add_argument('--timeout-seconds', type=float, default=180)
    parser.add_argument('--max-runs', type=int, default=12)
    parser.add_argument('--max-seconds', type=float, default=1800)
    arguments = vars(parser.parse_args())
    try:
        result = run_experiment(**arguments)
    except (OSError, ValueError, subprocess.SubprocessError):
        print(json.dumps(dict(status='setup_failed')))
        return 1
    statuses = [dict(id=trial['id'], status=trial['status']) for trial in result['trials']]
    print(json.dumps(dict(trials=statuses)))
    return 0 if all(trial['status'] == 'completed' for trial in result['trials']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
