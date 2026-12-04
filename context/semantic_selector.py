import re

def terms(text):
    return set(re.findall(r'[a-z0-9]+', text.casefold()))

def select_semantic(bindings, query, limit=None):
    query_terms = terms(query)
    scored = [(len(query_terms & terms(' '.join((b.name, b.meaning, b.intention)))), b) for b in bindings]
    ranked = sorted((pair for pair in scored if pair[0]), key=lambda pair: (-pair[0], pair[1].id))
    return [b for _, b in ranked[:limit]]
