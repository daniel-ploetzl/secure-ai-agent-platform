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
        bad = ['{', '[]', {'version': 2, 'actions': {'a': {'class': 'R0'}}},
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


if __name__ == '__main__':
    unittest.main()
