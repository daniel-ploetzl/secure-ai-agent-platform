import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from gate import policy, toolcalls  # noqa: E402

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


if __name__ == '__main__':
    unittest.main()
