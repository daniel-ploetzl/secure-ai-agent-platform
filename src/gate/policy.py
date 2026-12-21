"""Policy decision point for agent actions.

Fail closed: any defect in the rule file denies every action.
Tigerstyle: fixed bounds, assertions at boundaries, no recursion, no hidden state.
"""
import json
import os
import re
import stat

MAX_FILE_BYTES = 64 * 1024
MAX_ACTIONS = 64
CLASSES = ('R0', 'R1', 'R2', 'R3')
SESSION_CLASSES = ('R0', 'R1', 'R2')
ACTION_NAME = re.compile(r'[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){0,3}')


class Refused(Exception):
    """Raised for every refusal. The message names the rule, never the content."""


def require(condition, rule='invalid'):
    if not condition:
        raise Refused(rule)


def load_rules(path, check_owner=True):
    """Read the rule file. Returns {action: class}. Raises Refused on any defect."""
    assert isinstance(path, str) and path
    st = os.lstat(path)
    require(stat.S_ISREG(st.st_mode), 'not a regular file')
    require(0 < st.st_size <= MAX_FILE_BYTES, 'size')
    if check_owner:
        require(st.st_uid == 0 and not st.st_mode & 0o022, 'owner or mode')
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    require(isinstance(data, dict) and set(data) == {'version', 'actions'}, 'shape')
    require(data['version'] == 1, 'version')
    actions = data['actions']
    require(isinstance(actions, dict) and 0 < len(actions) <= MAX_ACTIONS, 'count')
    rules = {}
    for name, rule in actions.items():
        require(isinstance(name, str) and ACTION_NAME.fullmatch(name) is not None, 'name')
        require(isinstance(rule, dict) and set(rule) == {'class'}, 'rule shape')
        require(rule['class'] in CLASSES, 'class')
        rules[name] = rule['class']
    assert len(rules) == len(actions)
    return rules


def decide(rules, action):
    """Return 'allow', 'approve' or 'deny'. Unlisted actions and R3 are always denied."""
    assert isinstance(rules, dict)
    cls = rules.get(action)
    if cls not in SESSION_CLASSES:
        return 'deny'
    return 'approve' if cls == 'R2' else 'allow'
