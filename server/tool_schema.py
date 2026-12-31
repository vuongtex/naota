"""Tool descriptions a provider can read.

Connected tools come from many authors, and some describe a parameter only halfway: a list that
does not say what it holds, a required field that is never described. Gemini answers a request
holding ONE such tool with a 400, and the whole answer is lost. `complete` fills the gaps and
returns a sound description untouched; `refused_tools` finds the tools a 400 complains about."""

import re

_KINDS = {'string', 'number', 'integer', 'boolean', 'array', 'object', 'null'}
_BRANCHES = ('anyOf', 'oneOf', 'allOf')
_MAX_DEPTH = 24
EMPTY = {'type': 'object', 'properties': {}}


def _is_one_type(kind):
    return isinstance(kind, str) and kind.lower() in _KINDS


def _kinds_of(node) -> set:
    kind = node.get('type')
    return {str(one).lower() for one in (kind if isinstance(kind, list) else [kind]) if one}


def _mend(node, depth=0) -> dict:
    """One schema node with its gaps filled; a new dict, the caller's is never changed."""
    if not isinstance(node, dict) or depth > _MAX_DEPTH:
        return {'type': 'string'}
    out = dict(node)
    kind = out.get('type')
    listed = isinstance(kind, list) and kind and all(_is_one_type(one) for one in kind)
    if 'type' in out and not (_is_one_type(kind) or listed):
        del out['type']
    for branch in _BRANCHES:
        if branch in out:
            options = out[branch] if isinstance(out[branch], list) else []
            out[branch] = [_mend(option, depth + 1) for option in options]
            if not out[branch]:
                del out[branch]
    if 'properties' in out or 'object' in _kinds_of(out):
        fields = out.get('properties')
        fields = fields if isinstance(fields, dict) else {}
        out['properties'] = {name: _mend(field, depth + 1) for name, field in fields.items()}
    if 'items' in out or 'array' in _kinds_of(out):
        out['items'] = _mend(out.get('items') or {'type': 'string'}, depth + 1)
    if 'required' in out:
        known = out.get('properties') or {}
        wanted = out['required'] if isinstance(out['required'], list) else []
        out['required'] = [name for name in wanted if name in known]
        if not out['required']:
            del out['required']
    if 'enum' in out:
        # Gemini reads an enum as text only, and refuses an empty choice.
        choices = out['enum'] if isinstance(out['enum'], list) else []
        choices = [one for one in choices if one != '']
        if choices:
            out['enum'] = choices
        else:
            del out['enum']
    if not any(key in out for key in ('type', '$ref', 'enum', 'const', *_BRANCHES)):
        out['type'] = 'object' if 'properties' in out else 'array' if 'items' in out else 'string'
    return out


def complete(schema) -> dict:
    """`schema` as a parameter description every provider accepts; the same object when sound."""
    if not isinstance(schema, dict) or not schema:
        return dict(EMPTY)
    mended = _mend(schema)
    if mended.get('type') != 'object':
        mended['type'] = 'object'
    mended.setdefault('properties', {})
    return schema if mended == schema else mended


def completed(specs) -> list:
    """Chat Completions `tools` items with every description complete."""
    return [
        {**spec, 'function': {**spec['function'], 'parameters': complete(spec['function'].get('parameters'))}}
        for spec in specs
    ]


_INDEX = re.compile(r'(?:function_declarations|functionDeclarations|tools)\W{1,2}(\d+)')
_ABOUT_TOOLS = ('function_declaration', 'functiondeclaration', 'tools[', 'function parameters')


def refused_tools(status, body_text, specs) -> set:
    """Positions in `specs` a 400 blames for a bad description; every tool when the reply is about
    tool descriptions without saying which; empty when it is about something else."""
    text = str(body_text or '')
    if status != 400 or not specs:
        return set()
    named = {
        index
        for index, spec in enumerate(specs)
        if re.search(rf'(?<![\w-]){re.escape(spec["function"]["name"])}(?![\w-])', text)
    }
    about_tools = any(word in text.lower() for word in _ABOUT_TOOLS)
    if not (about_tools or (named and 'schema' in text.lower())):
        return set()
    numbered = {int(found) for found in _INDEX.findall(text)}
    # Everything arrives in one tool list, so "tools[0].function_declarations[7]" means number 7.
    if 'eclarations' in text:
        numbered = {int(n) for n in re.findall(r'eclarations\W{1,2}(\d+)', text)}
    numbered = {index for index in numbered if index < len(specs)}
    return named or numbered or set(range(len(specs)))


def simplified(specs, positions) -> list:
    """`specs` with the parameters of `positions` reduced to "takes an object", so the model can
    still use the tool from its words."""
    return [
        {**spec, 'function': {**spec['function'], 'parameters': dict(EMPTY)}}
        if index in positions
        else spec
        for index, spec in enumerate(specs)
    ]
