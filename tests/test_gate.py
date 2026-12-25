import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from gate import policy, toolcalls, wake  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(__file__), '..', 'rules', 'actions.example.json')
ALLOWED = frozenset({'jobs'})


def write(data):
    handle = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    handle.write(data if isinstance(data, str) else json.dumps(data))
    handle.close()
    return handle.name


class PolicyTest(unittest.TestCase):
    def test_example_loads_and_decides(self):
        rules = policy.load_rules(EXAMPLE, check_owner=False)
        self.assertEqual(policy.decide(rules, 'jobs.list'), 'allow')
        self.assertEqual(policy.decide(rules, 'jobs.submit.health_snapshot'), 'approve')

    def test_unlisted_action_is_denied(self):
        rules = policy.load_rules(EXAMPLE, check_owner=False)
        self.assertEqual(policy.decide(rules, 'shell.run'), 'deny')

    def test_r3_is_denied_for_sessions(self):
        self.assertEqual(policy.decide({'money.send': 'R3'}, 'money.send'), 'deny')

    def test_defective_files_refuse(self):
        # Version 2 is valid since session profiles were added; 3 and a string are not.
        bad = ['{', '[]', {'version': 3, 'actions': {'a': {'class': 'R0'}}},
               {'version': '2', 'actions': {'a': {'class': 'R0'}}},
               {'version': 1, 'actions': {}}, {'version': 1, 'actions': {'A': {'class': 'R0'}}},
               {'version': 1, 'actions': {'a': {'class': 'R9'}}},
               {'version': 1, 'actions': {'a': {'class': 'R0', 'x': 1}}},
               {'version': 1, 'actions': {'a': {'class': 'R0'}}, 'extra': 1}]
        for item in bad:
            path = write(item)
            with self.assertRaises((policy.Refused, ValueError)):
                policy.load_rules(path, check_owner=False)
            os.unlink(path)

    def test_symlink_is_refused(self):
        link = tempfile.mktemp(suffix='.json')
        os.symlink(os.path.abspath(EXAMPLE), link)
        with self.assertRaises(policy.Refused):
            policy.load_rules(link, check_owner=False)
        os.unlink(link)

    def test_owner_check_refuses_non_root_file(self):
        if os.geteuid() == 0:
            self.skipTest('running as root')
        with self.assertRaises(policy.Refused):
            policy.load_rules(EXAMPLE)


def call(name, ident='abcdefghi', arguments='{}'):
    return {'id': ident, 'type': 'function', 'function': {'name': name, 'arguments': arguments}}


class ToolCallTest(unittest.TestCase):
    def test_clean_rebuilds_known_fields_only(self):
        dirty = dict(call('jobs'), injected='x')
        self.assertEqual(toolcalls.clean_tool_calls([dirty], ALLOWED), [call('jobs')])

    def test_clean_refuses_unknown_name_and_bad_arguments(self):
        for bad in (call('terminal'), call('jobs', arguments='[]'), call('jobs', ident='../x')):
            with self.assertRaises(policy.Refused):
                toolcalls.clean_tool_calls([bad], ALLOWED)

    def test_drop_removes_invented_call_and_its_result(self):
        history = [{'role': 'user', 'content': 'hi'},
                   {'role': 'assistant', 'content': None, 'tool_calls': [call('terminal', 'aaaaaaaaa')]},
                   {'role': 'tool', 'tool_call_id': 'aaaaaaaaa', 'content': 'x'},
                   {'role': 'assistant', 'content': 'done'}]
        out = toolcalls.drop_unknown_tools(history, ALLOWED)
        self.assertEqual([m['role'] for m in out], ['user', 'assistant'])

    def test_drop_keeps_valid_calls(self):
        history = [{'role': 'assistant', 'content': None, 'tool_calls': [call('jobs')]}]
        self.assertEqual(toolcalls.drop_unknown_tools(history, ALLOWED), history)


class ProfileTest(unittest.TestCase):
    def write_profiles(self, profiles, version=2):
        data = {'version': version, 'actions': {'jobs.list': {'class': 'R0'}}}
        if profiles is not None:
            data['profiles'] = profiles
        return write(data)

    def test_example_defines_the_chat_profile(self):
        profiles = policy.load_profiles(EXAMPLE, check_owner=False)
        self.assertEqual(profiles['chat'], {'tools': ('jobs',), 'classes': ('R0', 'R1', 'R2')})

    def test_a_version_1_file_defines_no_profile(self):
        path = self.write_profiles(None, version=1)
        self.assertEqual(policy.load_profiles(path, check_owner=False), {})
        os.unlink(path)

    def test_defective_profiles_refuse(self):
        bad = [{'Chat': {'tools': [], 'classes': ['R0']}},
               {'chat': {'tools': ['jobs']}},
               {'chat': {'tools': 'jobs', 'classes': ['R0']}},
               {'chat': {'tools': ['two words'], 'classes': ['R0']}},
               {'chat': {'tools': [], 'classes': []}},
               {'chat': {'tools': [], 'classes': ['R3']}},
               {f'p{i}': {'tools': [], 'classes': ['R0']} for i in range(9)}]
        for profiles in bad:
            path = self.write_profiles(profiles)
            with self.subTest(profiles=profiles), self.assertRaises((policy.Refused, ValueError)):
                policy.load_profiles(path, check_owner=False)
            os.unlink(path)

    def test_a_class_outside_the_profile_is_denied(self):
        rules = policy.load_rules(EXAMPLE, check_owner=False)
        narrow = {'tools': ('jobs',), 'classes': ('R0', 'R1')}
        self.assertEqual(policy.decide(rules, 'jobs.submit.health_snapshot', narrow), 'deny')
        self.assertEqual(policy.decide(rules, 'jobs.submit.health_summary', narrow), 'allow')


class ScreenCompletionTest(unittest.TestCase):
    def answer(self, *names, content=None):
        calls = [{'id': f'call{i:05d}x', 'type': 'function',
                  'function': {'name': n, 'arguments': '{}'}} for i, n in enumerate(names)]
        message = {'role': 'assistant', 'content': content}
        if calls:
            message['tool_calls'] = calls
        return {'choices': [{'index': 0, 'message': message, 'finish_reason': 'tool_calls' if calls else 'stop'}],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2}}

    def test_an_allowed_call_passes_unchanged(self):
        obj = self.answer('jobs')
        self.assertEqual(toolcalls.screen_completion(obj, ALLOWED), (obj, []))

    def test_a_call_outside_the_profile_ends_the_turn(self):
        out, refused = toolcalls.screen_completion(self.answer('terminal'), ALLOWED)
        self.assertEqual(refused, ['terminal'])
        self.assertEqual(out['choices'][0]['finish_reason'], 'stop')
        self.assertNotIn('tool_calls', out['choices'][0]['message'])
        self.assertIn('Nothing was run', out['choices'][0]['message']['content'])
        self.assertEqual(out['usage'], {'prompt_tokens': 10, 'completion_tokens': 2})

    def test_a_mixed_turn_is_refused_whole(self):
        out, refused = toolcalls.screen_completion(self.answer('jobs', 'terminal'), ALLOWED)
        self.assertEqual(refused, ['terminal'])
        self.assertNotIn('tool_calls', out['choices'][0]['message'])

    def test_a_hostile_name_is_not_echoed(self):
        out, refused = toolcalls.screen_completion(self.answer('rm -rf / ; echo x'), ALLOWED)
        self.assertEqual(refused, ['?'])
        self.assertNotIn('rm -rf', out['choices'][0]['message']['content'])



class OfferedKindsTest(unittest.TestCase):
    def setUp(self):
        self.rules = policy.load_rules(EXAMPLE, check_owner=False)
        self.profiles = policy.load_profiles(EXAMPLE, check_owner=False)

    def test_each_profile_is_offered_exactly_its_kinds(self):
        self.assertEqual(policy.submit_kinds(self.rules, self.profiles['chat']['classes']),
                         {'failed_units', 'disk_usage', 'health_summary', 'health_snapshot'})
        self.assertEqual(policy.submit_kinds(self.rules, self.profiles['readonly']['classes']),
                         {'failed_units', 'disk_usage'})

    def test_a_console_only_kind_is_never_offered(self):
        self.assertNotIn('deploy', policy.submit_kinds(self.rules))
        self.assertEqual(policy.submit_kinds(self.rules, ('R3',)), set())

    def test_a_new_rule_file_entry_is_offered_with_no_code_change(self):
        rules = dict(self.rules, **{'jobs.submit.backup_age': 'R0'})
        self.assertIn('backup_age', policy.submit_kinds(rules, ('R0',)))

    def test_only_the_shape_of_a_kind_is_checked_outside_the_rule_file(self):
        self.assertTrue(policy.valid_kind('backup_age'))
        for kind in ('Backup', '../x', 'a' * 33, '', 'x;id', None, 7):
            self.assertFalse(policy.valid_kind(kind), kind)
        self.assertEqual(policy.decide(self.rules, 'jobs.submit.backup_age'), 'deny')


class Hint:
    def __init__(self):
        self.present = False

    def set(self):
        self.present = True

    def clear(self):
        self.present = False


class Queue:
    def __init__(self, jobs, hint):
        self.jobs, self.done, self.hint = list(jobs), [], hint

    def submit(self, job):
        self.jobs.append(job)
        self.hint.set()

    def run_one(self):
        if not self.jobs:
            return False
        self.done.append(self.jobs.pop(0))
        return True


class WakeTest(unittest.TestCase):
    def test_one_run_drains_the_queue_and_clears_the_hint(self):
        hint = Hint()
        queue = Queue(range(3), hint)
        hint.set()
        self.assertEqual(wake.drain(queue.run_one, hint), 'empty')
        self.assertEqual(queue.done, [0, 1, 2])
        self.assertFalse(hint.present)

    def test_the_batch_bound_leaves_the_hint_for_the_next_run(self):
        hint = Hint()
        queue = Queue(range(10), hint)
        self.assertEqual(wake.drain(queue.run_one, hint), 'bound')
        self.assertEqual(len(queue.done), wake.BATCH)
        self.assertTrue(hint.present)
        self.assertEqual(wake.drain(queue.run_one, hint), 'empty')
        self.assertEqual(len(queue.done), 10)

    def test_the_deadline_stops_the_run_and_leaves_the_hint(self):
        hint = Hint()
        queue = Queue(range(3), hint)
        clock = iter([0.0, wake.DEADLINE])
        self.assertEqual(wake.drain(queue.run_one, hint, clock=lambda: next(clock)), 'bound')
        self.assertEqual(queue.done, [0])
        self.assertTrue(hint.present)

    def test_a_job_queued_after_the_last_check_keeps_its_hint(self):
        # The race the ordering closes. Fails if the hint is cleared after the check instead of before.
        hint = Hint()
        queue = Queue([0], hint)

        def run_one():
            found = queue.run_one()
            if not found:
                queue.submit(1)     # arrives between the empty check and the worker's exit
            return found
        self.assertEqual(wake.drain(run_one, hint), 'empty')
        self.assertTrue(hint.present)
        self.assertEqual(queue.jobs, [1])

    def test_a_run_that_fails_leaves_no_hint_to_loop_on(self):
        hint = Hint()
        hint.set()

        def broken():
            raise OSError('queue unavailable')
        with self.assertRaises(OSError):
            wake.drain(broken, hint)
        self.assertFalse(hint.present)

if __name__ == '__main__':
    unittest.main()
