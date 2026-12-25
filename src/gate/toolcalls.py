"""Tool call hygiene between an agent framework and a model provider.

Three stages with different jobs:
  screen_completion   strict, runs in the broker on the model's answer. Refuses a turn that calls a tool
                      the session's profile does not grant, before the agent ever holds the call.
  drop_unknown_tools  tolerant, runs in the session. Removes calls the model invented from the history.
  clean_tool_calls    strict, runs in the broker on the history. Rebuilds calls from known fields or refuses.

One predicate, tool_allowed, decides tool use wherever a tool name appears, so the stages cannot drift.
"""
import json
import re

from .policy import require

CALL_ID = re.compile(r'[A-Za-z0-9]{9}')
MAX_CALLS = 16
MAX_ARGUMENT_BYTES = 4096


SHOWN_NAME = re.compile(r'[A-Za-z0-9_.-]{1,32}')


def tool_allowed(name, allowed):
    """The one definition of whether a tool may be used: offered, in the history, or called by the model."""
    return isinstance(name, str) and name in allowed


def screen_completion(completion, allowed):
    """Return (completion, refused). A turn naming any tool outside `allowed` is replaced by a refusal.

    The refusal is a finished assistant turn, not an error. Agent frameworks commonly treat an endpoint
    error as transient and retry it with backoff, which would ask the model again, possibly for the same
    tool, for minutes. A finished turn ends it at once. The whole turn is refused even when an allowed call
    sits beside the disallowed one, so a turn is never half executed. Token usage is kept.
    """
    refused = []
    for choice in completion['choices']:
        message = choice.get('message') if isinstance(choice, dict) else None
        calls = message.get('tool_calls') if isinstance(message, dict) else None
        for call in calls if isinstance(calls, list) else []:
            name = (call.get('function') or {}).get('name') if isinstance(call, dict) else None
            if not tool_allowed(name, allowed):
                shown = name if isinstance(name, str) and SHOWN_NAME.fullmatch(name) else '?'
                if shown not in refused:
                    refused.append(shown)
    if not refused:
        return completion, []
    text = ('Refused by the broker: the model asked for ' + ', '.join(refused[:8]) +
            ", which this session's profile does not allow. Nothing was run.")
    out = {'object': 'chat.completion',
           'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': text}, 'finish_reason': 'stop'}]}
    if isinstance(completion.get('usage'), dict):
        out['usage'] = completion['usage']
    return out, refused[:8]


def clean_tool_calls(calls, allowed):
    """Rebuild each call from id, function name and JSON object arguments only."""
    require(isinstance(calls, list) and 0 < len(calls) <= MAX_CALLS, 'call count')
    clean = []
    for call in calls:
        require(isinstance(call, dict) and call.get('type', 'function') == 'function', 'call type')
        require(isinstance(call.get('id'), str) and CALL_ID.fullmatch(call['id']), 'call id')
        function = call.get('function')
        require(isinstance(function, dict) and tool_allowed(function.get('name'), allowed), 'tool name')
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
