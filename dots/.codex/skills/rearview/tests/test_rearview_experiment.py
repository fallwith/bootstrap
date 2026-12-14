from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / 'scripts' / 'rearview_experiment.py'
SPEC = importlib.util.spec_from_file_location('rearview_experiment', SCRIPT)
assert SPEC is not None and SPEC.loader is not None
experiment = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(experiment)


class ExperimentTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.prompt = self.root / 'prompt.txt'
        self.prompt.write_text('Review the fixture. Do not execute project code.\n')
        self.manifest = self.root / 'manifest.json'
        self.output = self.root / 'results'
        self.write_manifest([self.trial('first')])

    def trial(self, trial_id, **changes):
        return dict(id=trial_id, case='badger', arm='baseline', source=str(self.source),
                    prompt=str(self.prompt), mode='exec', **changes)

    def write_manifest(self, trials):
        self.manifest.write_text(json.dumps(dict(version=1, trials=trials)))

    def run_experiment(self, **changes):
        options = dict(manifest=self.manifest, output=self.output, model='fixed-model',
                       reasoning_effort='high', timeout_seconds=5, max_runs=12, max_seconds=1800)
        options.update(changes)
        with patch.object(experiment, 'cli_version', return_value='codex-cli 1.0'):
            return experiment.run_experiment(**options)

    def successful_process(self, command, prompt, timeout):
        Path(command[command.index('--output-last-message') + 1]).write_text('{"findings": []}')
        events = [dict(type='turn.completed', usage=dict(input_tokens=12, output_tokens=5,
                                                       cached_input_tokens=2)),
                  dict(type='item.completed', item=dict(type='command_execution', exit_code=1,
                                                       aggregated_output='PRIVATE RAW OUTPUT'))]
        return dict(returncode=0, stdout='\n'.join(json.dumps(event) for event in events),
                    stderr='PRIVATE ERROR', timed_out=False)

    def test_command_uses_explicit_model_and_read_only_fresh_session_for_both_modes(self):
        for mode in ('exec', 'review'):
            with self.subTest(mode=mode):
                command = experiment.review_command(self.trial('first', **{}) | {'mode': mode},
                                                     self.output / 'final.txt', 'fixed-model', 'high')
                self.assertEqual(command[:3], ['codex', '--no-daemon', 'exec'])
                self.assertEqual(command[-1], '-')
                self.assertEqual(command[command.index('--sandbox') + 1], 'read-only')
                self.assertEqual(command[command.index('-m') + 1], 'fixed-model')
                self.assertIn('--ephemeral', command)
                self.assertIn('--ignore-user-config', command)
                self.assertIn('--skip-git-repo-check', command)
                self.assertIn('approval_policy="never"', command)
                self.assertEqual('review' in command, mode == 'review')
                self.assertFalse(any('bypass' in arg or arg == '--ignore-rules' for arg in command))

    def test_records_usage_and_safe_metrics_without_command_output(self):
        with patch.object(experiment, 'run_process', side_effect=self.successful_process):
            result = self.run_experiment()
        trial = result['trials'][0]
        self.assertEqual(trial['status'], 'completed')
        self.assertEqual(trial['usage']['input_tokens'], 12)
        self.assertEqual(trial['tool_errors'], True)
        self.assertEqual(len(trial['prompt_sha256']), 64)
        self.assertNotIn('PRIVATE', (self.output / 'metrics.json').read_text())
        self.assertEqual(trial['billing_usd'], None)
        self.assertTrue((self.output / 'first' / 'final.txt').is_file())

    def test_run_budget_preserves_unrun_trials_and_blocks_dependencies(self):
        self.write_manifest([self.trial('first'), self.trial('second', dependencies=['first']),
                             self.trial('third')])
        with patch.object(experiment, 'run_process', side_effect=self.successful_process) as process:
            result = self.run_experiment(max_runs=1)
        self.assertEqual(process.call_count, 1)
        self.assertEqual([trial['status'] for trial in result['trials']],
                         ['completed', 'budget_exhausted', 'budget_exhausted'])

    def test_failures_and_dependency_failure_are_preserved_without_retry(self):
        self.write_manifest([self.trial('first'), self.trial('second', dependencies=['first'])])
        failure = dict(returncode=1, stdout='', stderr='Invalid argument secret', timed_out=False)
        with patch.object(experiment, 'run_process', return_value=failure) as process:
            result = self.run_experiment()
        self.assertEqual(process.call_count, 1)
        self.assertEqual([trial['status'] for trial in result['trials']], ['nonzero', 'dependency_failed'])
        self.assertEqual(result['trials'][0]['failure_class'], 'cli')
        self.assertNotIn('secret', (self.output / 'metrics.json').read_text())

    def test_infrastructure_failure_blocks_remaining_trials_without_more_calls(self):
        for failure_class, stderr in (('authentication', '401 Unauthorized'),
                                      ('network', 'connection failed'),
                                      ('sandbox', 'Operation not permitted')):
            with self.subTest(failure_class=failure_class):
                self.write_manifest([self.trial('first'), self.trial('second'),
                                     self.trial('third', dependencies=['first'])])
                failure = dict(returncode=1, stdout='', stderr=stderr, timed_out=False)
                with patch.object(experiment, 'run_process', return_value=failure) as process:
                    result = self.run_experiment(output=self.root / failure_class)
                self.assertEqual(process.call_count, 1)
                self.assertEqual(result['trials'][0]['failure_class'], failure_class)
                self.assertEqual([trial['status'] for trial in result['trials']],
                                 ['nonzero', 'infrastructure_blocked', 'infrastructure_blocked'])

    def test_launch_failure_blocks_remaining_trials(self):
        self.write_manifest([self.trial('first'), self.trial('second')])
        with patch.object(experiment, 'run_process', side_effect=OSError('private detail')) as process:
            result = self.run_experiment()
        self.assertEqual(process.call_count, 1)
        self.assertEqual([trial['status'] for trial in result['trials']],
                         ['launch_failed', 'infrastructure_blocked'])
        self.assertNotIn('private detail', (self.output / 'metrics.json').read_text())

    def test_output_under_source_is_rejected_including_symlink_aliases(self):
        alias = self.root / 'source-alias'
        alias.symlink_to(self.source, target_is_directory=True)
        for output in (self.source / 'results', alias / 'results'):
            with self.subTest(output=output), self.assertRaises(ValueError):
                self.run_experiment(output=output)
            self.assertFalse(output.exists())

    def test_timeout_and_missing_output(self):
        for timed_out, status in ((True, 'timeout'), (False, 'missing_output')):
            with self.subTest(status=status):
                result_dir = self.root / status
                with patch.object(experiment, 'run_process', return_value=dict(
                        returncode=0, stdout='', stderr='', timed_out=timed_out)):
                    result = self.run_experiment(output=result_dir)
                self.assertEqual(result['trials'][0]['status'], status)

    def test_total_budget_prevents_starting_more_work(self):
        with patch.object(experiment.time, 'monotonic', side_effect=[0, 2, 2]), \
                patch.object(experiment, 'run_process') as process:
            result = self.run_experiment(max_seconds=1)
        process.assert_not_called()
        self.assertEqual(result['trials'][0]['status'], 'budget_exhausted')

    def test_successful_dependencies_run_fresh_and_use_remaining_time_budget(self):
        self.write_manifest([self.trial('first'), self.trial('second', dependencies=['first'])])
        with patch.object(experiment, 'run_process', side_effect=self.successful_process) as process:
            result = self.run_experiment(max_seconds=1)
        self.assertEqual([trial['status'] for trial in result['trials']], ['completed', 'completed'])
        self.assertEqual(process.call_count, 2)
        self.assertTrue(all(call.args[2] <= 1 for call in process.call_args_list))
        self.assertNotEqual(process.call_args_list[0].args[0], process.call_args_list[1].args[0])

    def test_invalid_events_are_explicit_and_usage_is_never_inferred_from_other_events(self):
        events = '\n'.join([json.dumps(dict(type='item.completed', usage=dict(input_tokens=1138))),
                            'not JSON'])
        with patch.object(experiment, 'run_process', side_effect=lambda command, prompt, timeout:
                          self.successful_process(command, prompt, timeout) | {'stdout': events}):
            result = self.run_experiment()
        self.assertEqual(result['trials'][0]['status'], 'event_error')
        self.assertIsNone(result['trials'][0]['usage'])

    def test_nonfinite_budget_is_rejected_before_creating_output(self):
        with self.assertRaises(ValueError):
            self.run_experiment(max_seconds=float('nan'))
        self.assertFalse(self.output.exists())

    def test_existing_output_is_rejected(self):
        self.output.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_experiment()

    def test_rejects_unsafe_ids_unknown_dependencies_and_relative_paths(self):
        for trial in (self.trial('../escape'), self.trial('first', dependencies=['missing']),
                      self.trial('first') | {'source': 'relative'}):
            with self.subTest(trial=trial):
                self.write_manifest([trial])
                with self.assertRaises(ValueError):
                    self.run_experiment()
                self.assertFalse(self.output.exists())

    def test_reserved_aggregate_filename_is_rejected_before_launch(self):
        for trial_id in ('metrics.json', 'Metrics.JSON'):
            with self.subTest(trial_id=trial_id):
                self.write_manifest([self.trial(trial_id)])
                with patch.object(experiment, 'run_process', side_effect=self.successful_process) as process, \
                        self.assertRaises(ValueError):
                    self.run_experiment()
                process.assert_not_called()
                self.assertFalse(self.output.exists())

    def test_case_colliding_trial_ids_are_rejected_before_launch(self):
        self.write_manifest([self.trial('badger'), self.trial('Badger')])
        with patch.object(experiment, 'run_process', side_effect=self.successful_process) as process, \
                self.assertRaises(ValueError):
            self.run_experiment()
        process.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_manifest_hash_and_exact_prompts_survive_input_mutation(self):
        import hashlib

        self.write_manifest([self.trial('first'), self.trial('second')])
        original_manifest = self.manifest.read_bytes()
        original_prompt = b'Review the fixture.\r\nDo not execute project code.\r\n'
        self.prompt.write_bytes(original_prompt)

        def process(command, prompt, timeout):
            self.assertEqual(prompt.encode(), original_prompt)
            result = self.successful_process(command, prompt, timeout)
            self.prompt.write_text('Changed after trial launch')
            self.manifest.write_text('Changed after trial launch')
            return result

        with patch.object(experiment, 'run_process', side_effect=process):
            result = self.run_experiment()
        self.assertEqual(result['manifest_sha256'], hashlib.sha256(original_manifest).hexdigest())
        for trial in result['trials']:
            saved = (self.output / trial['id'] / 'prompt.txt').read_bytes()
            self.assertEqual(saved, original_prompt)
            self.assertEqual(trial['prompt_sha256'], hashlib.sha256(saved).hexdigest())

    def test_timeout_drain_is_bounded_when_escaped_descendant_holds_pipe(self):
        partial = b'{"type":"turn.completed","usage":{"input_tokens":1138}}\n'
        with patch.object(experiment.subprocess, 'Popen') as popen, \
                patch.object(experiment.os, 'killpg'):
            process = popen.return_value
            process.pid = 1138
            process.returncode = -signal.SIGKILL
            process.communicate.side_effect = [subprocess.TimeoutExpired('codex', 1),
                                               subprocess.TimeoutExpired('codex', 5, output=partial)]
            result = experiment.run_process(['codex'], 'prompt', 1)
        self.assertTrue(result['timed_out'])
        self.assertEqual(experiment.event_metrics(result['stdout'])['usage']['input_tokens'], 1138)
        self.assertEqual(process.communicate.call_count, 2)
        self.assertEqual(process.communicate.call_args.kwargs['timeout'], 5)
        process.stdout.close.assert_called_once()
        process.stderr.close.assert_called_once()
        process.poll.assert_called_once()

    def test_process_timeout_kills_group_before_collecting_output(self):
        with patch.object(experiment.subprocess, 'Popen') as popen, \
                patch.object(experiment.os, 'killpg') as killpg:
            process = popen.return_value
            process.pid = 1138
            process.returncode = -signal.SIGKILL
            process.communicate.side_effect = [subprocess.TimeoutExpired('codex', 1), ('', '')]
            result = experiment.run_process(['codex'], 'prompt', 1)
        self.assertTrue(result['timed_out'])
        killpg.assert_called_once_with(1138, signal.SIGKILL)
        self.assertTrue(popen.call_args.kwargs['start_new_session'])
        self.assertNotIn('env', popen.call_args.kwargs)


if __name__ == '__main__':
    unittest.main()
