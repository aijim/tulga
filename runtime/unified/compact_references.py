"""Parse opt-in whole-value references without evaluating external data."""
import json
import re

_BINDING = re.compile(r'[A-Za-z_][A-Za-z0-9_:-]*')
_FIELD = re.compile(r'[A-Za-z_][A-Za-z0-9_-]*')
_INDEX = re.compile(r'0|[1-9][0-9]*')


def parse_compact_reference(value, exposed, frame):
    """Return a structured reference, an escaped literal, or an ordinary value.

    Grammar: $binding(.field|[index]|["JSON-quoted key"])*, or
    $["quoted binding ID"] followed by the same path syntax. A binding
    without a colon may name an exposed exact ID or a binding in this frame.
    Whole-value references only; $$ escapes a leading literal dollar.
    """
    if not isinstance(value, str) or not value.startswith('$'):
        return value
    if value.startswith('$$'):
        return value[1:]
    quoted=value.startswith('$["')
    if quoted:
        try:name, length=json.JSONDecoder().raw_decode(value[2:])
        except (ValueError, TypeError) as exc:raise ValueError('invalid quoted binding ID') from exc
        pos=2+length
        if not isinstance(name,str) or not name or pos>=len(value) or value[pos]!=']':raise ValueError('invalid quoted binding ID')
        pos+=1
    else:
        match = _BINDING.match(value, 1)
        if not match:raise ValueError('invalid compact reference binding')
        name = match.group(); pos = match.end()
    path = []
    while pos < len(value):
        if value[pos] == '.':
            field = _FIELD.match(value, pos + 1)
            if not field: raise ValueError('invalid compact reference field')
            path.append(field.group()); pos = field.end()
        elif value[pos] == '[':
            pos += 1
            if pos < len(value) and value[pos] == '"':
                try: field, length = json.JSONDecoder().raw_decode(value[pos:])
                except (ValueError, TypeError) as exc: raise ValueError('invalid quoted reference key') from exc
                if not isinstance(field, str): raise ValueError('reference key must be a string')
                path.append(field); pos += length
            else:
                index = _INDEX.match(value, pos)
                if not index: raise ValueError('reference index must be a nonnegative integer')
                path.append(int(index.group())); pos = index.end()
            if pos >= len(value) or value[pos] != ']': raise ValueError('missing reference bracket')
            pos += 1
        else:
            raise ValueError('invalid compact reference suffix')
    exposed = set(exposed)
    if not quoted and ':' not in name:
        candidates={item for item in (name,frame+':'+name) if item in exposed}
        if len(candidates)>1:raise ValueError('ambiguous compact binding name; use an exact ID')
        if candidates:name=next(iter(candidates))
    if name not in exposed:
        raise PermissionError('binding was not exposed for this inference')
    return {'$ref': {'binding': name, 'path': path}}


def normalize_compact_arguments(value, exposed, frame):
    """Translate only model-generated values, never values read from bindings."""
    if isinstance(value, dict):
        if set(value) in ({'$ref'}, {'$expr'}):
            return value
        return {key: normalize_compact_arguments(item, exposed, frame) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_compact_arguments(item, exposed, frame) for item in value]
    return parse_compact_reference(value, exposed, frame)
