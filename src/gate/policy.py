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
MAX_PROFILES = 8
MAX_PROFILE_TOOLS = 16
# Version 1 has no profiles. Both are accepted, so the policy and the components that read it can be
# deployed in either order: a version 1 file simply defines no profile, which permits nothing.
VERSIONS = (1, 2)
PROFILE_NAME = re.compile(r'[a-z_]{1,32}')
TOOL_NAME = re.compile(r'[a-z_]{1,32}')
CLASSES = ('R0', 'R1', 'R2', 'R3')
SESSION_CLASSES = ('R0', 'R1', 'R2')
ACTION_NAME = re.compile(r'[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){0,3}')
# The only check a component between a session and the controller makes on a job kind. Which kinds exist
# is the rule file's to say; a copy of that list anywhere else drifts from it.
KIND = re.compile(r'[a-z_]{1,32}')
SUBMIT_PREFIX = 'jobs.submit.'


class Refused(Exception):
    """Raised for every refusal. The message names the rule, never the content."""


def require(condition, rule='invalid'):
    if not condition:
        raise Refused(rule)


def read_file(path, check_owner=True):
    """Read and shape-check the rule file once. Raises Refused on any defect."""
    assert isinstance(path, str) and path
    st = os.lstat(path)
    require(stat.S_ISREG(st.st_mode), 'not a regular file')
    require(0 < st.st_size <= MAX_FILE_BYTES, 'size')
    if check_owner:
        require(st.st_uid == 0 and not st.st_mode & 0o022, 'owner or mode')
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    require(isinstance(data, dict) and data.get('version') in VERSIONS, 'version')
    require(set(data) in ({'version', 'actions'}, {'version', 'actions', 'profiles'}), 'shape')
    return data


def load_rules(path, check_owner=True):
    """Read the rule file. Returns {action: class}. Raises Refused on any defect."""
    data = read_file(path, check_owner)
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


def load_profiles(path, check_owner=True):
    """Read the session profiles. Returns {profile: {'tools': (...), 'classes': (...)}}.

    A profile is a permission statement, so it lives in the same file as the action rules. An undefined
    profile permits nothing, and R3 can never be granted to a session, however the file is written.
    """
    load_rules(path, check_owner)            # the file as a whole must be valid first
    raw = read_file(path, check_owner).get('profiles', {})
    require(isinstance(raw, dict) and len(raw) <= MAX_PROFILES, 'profile count')
    profiles = {}
    for name, rule in raw.items():
        require(isinstance(name, str) and PROFILE_NAME.fullmatch(name) is not None, 'profile name')
        require(isinstance(rule, dict) and set(rule) == {'tools', 'classes'}, 'profile shape')
        tools, classes = rule['tools'], rule['classes']
        require(isinstance(tools, list) and len(tools) <= MAX_PROFILE_TOOLS, 'profile tools')
        require(all(isinstance(t, str) and TOOL_NAME.fullmatch(t) is not None for t in tools), 'tool name')
        require(isinstance(classes, list) and 0 < len(classes) <= len(CLASSES), 'profile classes')
        require(all(c in SESSION_CLASSES for c in classes), 'session class')
        profiles[name] = {'tools': tuple(tools), 'classes': tuple(classes)}
    return profiles


def decide(rules, action, profile=None):
    """Return 'allow', 'approve' or 'deny'. Unlisted actions and R3 are always denied.

    With a profile, the action's class must also be one the profile grants.
    """
    assert isinstance(rules, dict)
    cls = rules.get(action)
    if cls not in SESSION_CLASSES:
        return 'deny'
    if profile is not None and cls not in profile['classes']:
        return 'deny'
    return 'approve' if cls == 'R2' else 'allow'


def valid_kind(kind):
    """Shape only. A well formed kind the rule file does not list is refused by decide()."""
    return isinstance(kind, str) and KIND.fullmatch(kind) is not None


def submit_kinds(rules, classes=SESSION_CLASSES):
    """The kinds a session with these classes may submit, from the rule file alone.

    This is what the model is offered, so it is never offered a kind it would be refused. The class
    filter can only narrow: R3 is outside SESSION_CLASSES and never appears, whatever is passed.
    """
    assert isinstance(rules, dict)
    allowed = set(classes) & set(SESSION_CLASSES)
    return {name[len(SUBMIT_PREFIX):] for name, cls in rules.items()
            if name.startswith(SUBMIT_PREFIX) and cls in allowed}
