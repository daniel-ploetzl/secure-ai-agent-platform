"""Tool call hygiene between an agent framework and a model provider.

Two stages with different jobs:
  drop_unknown_tools  tolerant, runs in the session. Removes calls the model invented.
  clean_tool_calls    strict, runs in the broker. Rebuilds calls from known fields or refuses.
"""
import json
import re

from .policy import require

CALL_ID = re.compile(r'[A-Za-z0-9]{9}')
MAX_CALLS = 16
MAX_ARGUMENT_BYTES = 4096


def clean_tool_calls(calls, allowed):
    """Rebuild each call from id, function name and JSON object arguments only."""
    require(isinstance(calls, list) and 0 < len(calls) <= MAX_CALLS, 'call count')
    clean = []
    for call in calls:
        require(isinstance(call, dict) and call.get('type', 'function') == 'function', 'call type')
        require(isinstance(call.get('id'), str) and CALL_ID.fullmatch(call['id']), 'call id')
        function = call.get('function')
        require(isinstance(function, dict) and function.get('name') in allowed, 'tool name')
        arguments = function.get('arguments')
        require(isinstance(arguments, str) and len(arguments) <= MAX_ARGUMENT_BYTES, 'arguments size')
        require(isinstance(json.loads(arguments), dict), 'arguments type')
        clean.append({'id': call['id'], 'type': 'function',
                      'function': {'name': function['name'], 'arguments': arguments}})
    assert len(clean) == len(calls)
    return clean


def drop_unknown_tools(messages, offered):
    """Remove calls to tools that were not offered, and the tool results that answer them."""
    assert isinstance(messages, list) and isinstance(offered, (set, frozenset))
    gone, kept = set(), []
    for message in messages:
        if message.get('role') == 'tool' and message.get('tool_call_id') in gone:
            continue
        calls = message.get('tool_calls') if message.get('role') == 'assistant' else None
        if isinstance(calls, list):
            valid = [c for c in calls if c.get('function', {}).get('name') in offered]
            gone.update(c['id'] for c in calls if c not in valid and 'id' in c)
            if len(valid) != len(calls):
                message = {k: v for k, v in message.items() if k != 'tool_calls'}
                if valid:
                    message['tool_calls'] = valid
                if not valid and not message.get('content'):
                    continue
        kept.append(message)
    return kept
