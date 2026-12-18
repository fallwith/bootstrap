from copy import deepcopy
from unittest.mock import patch
import json
import unittest

from test_rearview_workflow import rearview_workflow as w, sidecar, valid_plan

s = w.review_submission


def reply_plan(kind='concurrence', evidence=None):
    plan = valid_plan()
    plan.update(publish_review=False, comments=[], duplicates=[{
        'finding_number': 1,
        'thread_url': sidecar()['pr_url'] + '#issuecomment-1',
        'reason': 'Same verified finding',
    }], replies=[{
        'thread_url': sidecar()['pr_url'] + '#issuecomment-1',
        'body': 'We reviewed the current change and agree with this finding.',
        'response': {
            'kind': kind, 'head_commit': 'a' * 40, 'author_comments': {},
            'evidence': evidence or [], 'reason': 'Verified the earlier feedback against current source.',
        },
    }])
    return plan


def current():
    value = sidecar()
    value['head_commit'] = 'a' * 40
    return value


def snapshot(records=None):
    return {'surfaces': {'issue_comments': records or [], 'reviews': [], 'review_comments': []}}


def posted(plan):
    return {'id': 5, 'body': s.reply_body(plan, plan['replies'][0]), 'viewer_authored': True,
            'html_url': sidecar()['pr_url'] + '#issuecomment-5'}


class DuplicateResponseTest(unittest.TestCase):
    def test_replies_only_preview_has_no_review_payload(self):
        plan = reply_plan()
        s.validate_plan(plan, current())
        self.assertIsNone(s.submission(current(), plan))
        preview = s.preview_text(current(), plan)
        self.assertIn('No review event', preview)
        self.assertNotIn('**Review only**', preview)
        self.assertIn('rearview-response:', preview)

    def test_no_review_plan_cannot_drop_findings_or_all_replies(self):
        for change in ({'replies': []}, {'comments': valid_plan()['comments']}, {'event_override': 'APPROVE'}):
            plan = reply_plan()
            plan.update(change)
            with self.assertRaises(s.ValidationError):
                s.validate_plan(plan, current())

    def test_response_metadata_changes_digest(self):
        plan = reply_plan()
        before = s.publication_digest(current(), plan)
        plan['replies'][0]['response']['author_comments']['https://example/comment'] = 'b' * 64
        self.assertNotEqual(before, s.publication_digest(current(), plan))

    def test_first_concurrence_allowed_but_reworded_repeat_rejected(self):
        plan = reply_plan()
        w.validate_response_history(current(), plan, snapshot())
        history = snapshot([posted(plan)])
        plan['replies'][0]['body'] = 'We independently agree with the same finding.'
        with self.assertRaisesRegex(s.ValidationError, 'concurrence'):
            w.validate_response_history(current(), plan, history)

    def test_new_thread_does_not_allow_second_concurrence(self):
        plan = reply_plan()
        history = snapshot([posted(plan)])
        plan['replies'][0]['thread_url'] = sidecar()['pr_url'] + '#issuecomment-2'
        with self.assertRaisesRegex(s.ValidationError, 'concurrence'):
            w.validate_response_history(current(), plan, history)

    def test_same_package_can_resume_missing_replies(self):
        plan = reply_plan()
        second = deepcopy(plan['replies'][0])
        second['thread_url'] = sidecar()['pr_url'] + '#issuecomment-2'
        plan['replies'].append(second)
        w.validate_response_history(current(), plan, snapshot([posted(plan)]))

    def test_followup_requires_new_relevant_evidence(self):
        plan = reply_plan('followup')
        with self.assertRaises(s.ValidationError):
            s.validate_plan(plan, current())

    def test_comment_followup_cannot_reuse_consumed_evidence(self):
        initial = reply_plan()
        comment = {'id': 8, 'body': 'The fix is ready.', 'author_is_pr_author': True,
                   'html_url': sidecar()['pr_url'] + '#issuecomment-8'}
        version = w.sha256_text(comment['body'])
        token = 'comment:' + comment['html_url'] + ':' + version
        plan = reply_plan('followup', [token])
        plan['replies'][0]['response']['author_comments'] = {comment['html_url']: version}
        history = snapshot([posted(initial), comment])
        w.validate_response_history(current(), plan, history)
        history['surfaces']['issue_comments'].append(posted(plan))
        plan['replies'][0]['body'] = 'We checked again and agree.'
        with self.assertRaisesRegex(s.ValidationError, 'new evidence'):
            w.validate_response_history(current(), plan, history)

    def test_bot_only_feedback_still_requests_review(self):
        record = {'html_url': sidecar()['pr_url'] + '#issuecomment-1', 'author_kind': 'bot'}
        self.assertEqual('review', w.duplicate_action(snapshot([record]), valid_plan(), [record['html_url']]))
        record['author_kind'] = 'user'
        self.assertEqual('replies', w.duplicate_action(snapshot([record]), valid_plan(), [record['html_url']]))
        history = snapshot([record, posted(reply_plan())])
        self.assertEqual('silent', w.duplicate_action(history, valid_plan(), [record['html_url']]))

class ResponsePublicationTest(unittest.TestCase):
    def setUp(self):
        import test_rearview_workflow as fixtures
        self.fixture = fixtures.RearviewWorkflowTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.sidecar_path.write_text(json.dumps(current()))
        self.plan = reply_plan()
        second = deepcopy(self.plan['replies'][0])
        second['thread_url'] = sidecar()['pr_url'] + '#issuecomment-2'
        self.plan['replies'].append(second)
        self.fixture.prepare()
        (self.fixture.run_dir / 'plan.json').write_text(json.dumps(self.plan))
        self.records = []
        self.endpoints = []
        self.fail_second = False
        self.remote = patch.object(w, 'fetch_discussion_snapshot', side_effect=lambda *_: snapshot(self.records))
        self.remote.start()
        self.addCleanup(self.remote.stop)
        with patch.object(w, 'fetch_discussion_snapshot', return_value=snapshot()):
            w.preview_run(self.fixture.run_dir)
        self.digest = w.load_manifest(self.fixture.run_dir)['submission_digest']

    def exact(self, _sidecar, plan, reply):
        return [record for record in self.records if record['body'] == s.reply_body(plan, reply)]

    def post(self, endpoint, path):
        self.endpoints.append(endpoint)
        if self.fail_second and len(self.endpoints) == 2:
            return 1
        self.records.append({'id': len(self.records) + 10, 'body': json.loads(path.read_text())['body'],
                             'html_url': sidecar()['pr_url'] + '#issuecomment-' + str(len(self.records) + 10),
                             'viewer_authored': True})
        return 0

    def publish_context(self):
        from contextlib import ExitStack
        import test_rearview_workflow as fixtures
        stack = ExitStack()
        stack.enter_context(patch.object(s, 'validate_current_pr'))
        stack.enter_context(patch.object(s, 'validate_reply_target'))
        stack.enter_context(patch.object(s, 'exact_replies', side_effect=self.exact))
        stack.enter_context(patch.object(w, 'fetch_combined_diff', return_value=fixtures.DIFF))
        stack.enter_context(patch.object(w, 'post_payload', side_effect=self.post))
        self.review_post = stack.enter_context(patch.object(w, 'post_review'))
        self.review_verify = stack.enter_context(patch.object(w, 'verify_posted'))
        return stack

    def test_publish_replies_only_and_verify_removes_payload_without_review_post(self):
        with self.publish_context():
            w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
        self.review_post.assert_not_called()
        self.review_verify.assert_not_called()
        self.assertEqual(2, len(self.records))
        self.assertTrue(all('/issues/' in endpoint for endpoint in self.endpoints))
        self.assertFalse(self.fixture.run_dir.exists())

    def test_partial_failure_verification_and_resume_send_only_missing_reply(self):
        self.fail_second = True
        with self.publish_context():
            with self.assertRaisesRegex(s.ValidationError, 'not verified'):
                w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
            self.assertEqual(1, len(self.records))
            self.assertTrue(self.fixture.run_dir.exists())
            with self.assertRaisesRegex(s.ValidationError, 'selected reply is missing'):
                w.verify_run(self.fixture.run_dir)
            self.fail_second = False
            w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
        self.assertEqual(3, len(self.endpoints))
        self.assertEqual(2, len(self.records))
        self.review_post.assert_not_called()
        self.assertFalse(self.fixture.run_dir.exists())

    def test_review_only_does_not_send_replies_or_clean_unpublished_run(self):
        with self.publish_context():
            with self.assertRaisesRegex(s.ValidationError, 'Review only'):
                w.publish_run(self.fixture.run_dir, self.digest, reply_decision='none')
        self.assertEqual([], self.endpoints)
        self.assertTrue(self.fixture.run_dir.exists())

    def test_changed_head_stops_replies_only_before_post(self):
        with self.publish_context(), patch.object(
            s, 'validate_current_pr', side_effect=s.ValidationError('head changed')
        ):
            with self.assertRaisesRegex(s.ValidationError, 'head changed'):
                w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
        self.assertEqual([], self.endpoints)

    def test_concurrence_published_by_another_run_after_preview_stops_post(self):
        other = deepcopy(self.plan)
        other['replies'][0]['body'] = 'We agree with the earlier finding.'
        self.records.append(posted(other))
        with self.publish_context():
            with self.assertRaisesRegex(s.ValidationError, 'concurrence'):
                w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
        self.assertEqual([], self.endpoints)

    def test_author_comment_changed_after_preview_stops_post(self):
        self.records.append({'id': 22, 'html_url': sidecar()['pr_url'] + '#issuecomment-22',
                             'body': 'This is fixed.', 'author_is_pr_author': True})
        with self.publish_context():
            with self.assertRaisesRegex(s.ValidationError, 'discussion changed'):
                w.publish_run(self.fixture.run_dir, self.digest, reply_decision='all')
        self.assertEqual([], self.endpoints)


class ResponseEvidenceTest(unittest.TestCase):
    def test_legacy_owned_acknowledgment_prevents_new_concurrence(self):
        record = {'body': 'We concur.\n\n-- Codex & Example User', 'viewer_authored': True}
        with self.assertRaisesRegex(s.ValidationError, 'concurrence'):
            w.validate_response_history(current(), reply_plan(), snapshot([record]))

    def test_unowned_marker_does_not_suppress_requested_review(self):
        record = posted(reply_plan())
        record['viewer_authored'] = False
        w.validate_response_history(current(), reply_plan(), snapshot([record]))

    def test_seen_author_comment_is_not_new_evidence_on_a_new_head(self):
        comment = {'html_url': sidecar()['pr_url'] + '#issuecomment-8', 'body': 'Please check.',
                   'author_is_pr_author': True}
        version = w.sha256_text(comment['body'])
        initial = reply_plan()
        initial['replies'][0]['response']['author_comments'] = {comment['html_url']: version}
        plan = reply_plan('followup', ['comment:' + comment['html_url'] + ':' + version])
        plan['replies'][0]['response']['author_comments'] = {comment['html_url']: version}
        with self.assertRaisesRegex(s.ValidationError, 'new evidence'):
            w.validate_response_history(current(), plan, snapshot([posted(initial), comment]))
        comment['body'] = 'We changed the failing path. Please check again.'
        version = w.sha256_text(comment['body'])
        plan['replies'][0]['response'].update(author_comments={comment['html_url']: version},
                                            evidence=['comment:' + comment['html_url'] + ':' + version])
        w.validate_response_history(current(), plan, snapshot([posted(initial), comment]))

    def test_non_author_comment_cannot_trigger_followup(self):
        url = sidecar()['pr_url'] + '#issuecomment-8'
        version = w.sha256_text('Please check')
        plan = reply_plan('followup', ['comment:' + url + ':' + version])
        plan['replies'][0]['response']['author_comments'] = {url: version}
        comment = {'html_url': url, 'body': 'Please check', 'author_is_pr_author': False}
        with self.assertRaisesRegex(s.ValidationError, 'discussion changed'):
            w.validate_response_history(current(), plan, snapshot([posted(reply_plan()), comment]))

    def test_commit_followup_requires_new_commit_in_current_history(self):
        plan = reply_plan('followup', ['commit:' + 'b' * 40])
        history = snapshot([posted(reply_plan())])
        from types import SimpleNamespace
        for ancestry, accepted in (([True, False], True), ([False], False), ([True, True], False)):
            with (
                self.subTest(ancestry=ancestry),
                patch.object(w, 'commit_is_ancestor', side_effect=ancestry),
                patch.object(w.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='app/gate.rb\n')),
            ):
                if accepted:
                    w.validate_response_history(current(), plan, history)
                else:
                    with self.assertRaises(s.ValidationError):
                        w.validate_response_history(current(), plan, history)

    def test_human_decision_and_unknown_authorship_classification(self):
        url = sidecar()['pr_url'] + '#issuecomment-1'
        history = snapshot([{'html_url': url, 'author_kind': 'bot'}])
        history['surfaces']['reviews'] = [{'html_url': sidecar()['pr_url'] + '#pullrequestreview-4',
                                          'author_kind': 'user', 'effective_decision': True}]
        self.assertEqual('silent', w.duplicate_action(history, valid_plan(), [url]))
        history['surfaces']['reviews'][0]['effective_decision'] = False
        self.assertEqual('review', w.duplicate_action(history, valid_plan(), [url]))
        history['surfaces']['issue_comments'][0]['author_kind'] = 'unknown'
        self.assertEqual('review', w.duplicate_action(history, valid_plan(), [url]))

    def test_snapshot_retains_roles_without_identity_fields_and_ignores_dismissed_decision(self):
        from types import SimpleNamespace
        records = [
            {'id': 1, 'body': '', 'html_url': 'https://example/1', 'author_login': 'reviewer',
             'author_kind': 'User', 'state': 'APPROVED'},
            {'id': 2, 'body': '', 'html_url': 'https://example/2', 'author_login': 'reviewer',
             'author_kind': 'User', 'state': 'DISMISSED'},
            {'id': 3, 'body': '', 'html_url': 'https://example/3', 'author_login': 'author',
             'author_kind': 'User', 'state': 'COMMENTED'},
            {'id': 4, 'body': '', 'html_url': 'https://example/4', 'author_login': 'automation',
             'author_kind': 'Bot', 'state': 'APPROVED'},
        ]
        with patch.object(w.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout=json.dumps(records))):
            _, result = w.fetch_discussion_surface('example/repo', 1, ('reviews', w.DISCUSSION_SURFACES['reviews']),
                                                   'reviewer', 'author')
        self.assertFalse(result[0]['effective_decision'])
        self.assertFalse(result[1]['effective_decision'])
        self.assertTrue(result[2]['author_is_pr_author'])
        self.assertEqual('bot', result[3]['author_kind'])
        self.assertTrue(result[3]['effective_decision'])
        self.assertFalse(any('author_login' in record for record in result))

class ResponseIdentityTest(unittest.TestCase):
    def test_switching_agent_product_does_not_reset_concurrence(self):
        history = snapshot([posted(reply_plan())])
        plan = reply_plan()
        plan['agent'] = 'Another Agent'
        with self.assertRaisesRegex(s.ValidationError, 'concurrence'):
            w.validate_response_history(current(), plan, history)

    def test_exact_tracked_reply_requires_authenticated_account(self):
        plan = reply_plan()
        reply = plan['replies'][0]
        body = s.reply_body(plan, reply)
        records = [{'body': body, 'html_url': 'https://example/1', 'author_login': 'someone-else'},
                   {'body': body, 'html_url': 'https://example/2', 'author_login': 'reviewer'}]
        with (
            patch.object(s, 'paged_api', return_value=records),
            patch.object(s, 'gh_json', return_value={'login': 'reviewer'}),
        ):
            matches = s.exact_replies(current(), plan, reply)
        self.assertEqual(['https://example/2'], [item['html_url'] for item in matches])
        self.assertNotIn('author_login', matches[0])

    def test_html_in_reason_cannot_terminate_marker(self):
        plan = reply_plan()
        plan['replies'][0]['response']['reason'] = 'A literal --> appears in the feedback.'
        body = s.reply_body(plan, plan['replies'][0])
        self.assertEqual(1, body.count(' -->'))
        self.assertEqual('A literal --> appears in the feedback.', s.parsed_response(body)['reason'])

class GitHubBoundaryTest(unittest.TestCase):
    def test_tracked_reply_identity_projection_is_json_not_raw_login(self):
        from types import SimpleNamespace
        plan = reply_plan()
        reply = plan['replies'][0]
        def github(command, **kwargs):
            projection = command[command.index('--jq') + 1]
            if command[1:3] == ['api', 'user']:
                output = 'reviewer\n' if projection == '.login' else '{"login":"reviewer"}\n'
            else:
                output = json.dumps([{'body': s.reply_body(plan, reply), 'html_url': 'https://example/2',
                                      'author_login': 'reviewer'}])
            return SimpleNamespace(returncode=0, stdout=output)
        with patch.object(s.subprocess, 'run', side_effect=github):
            matches = s.exact_replies(current(), plan, reply)
        self.assertEqual(['https://example/2'], [item['html_url'] for item in matches])


if __name__ == '__main__':
    unittest.main()
