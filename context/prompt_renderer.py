import json

def render_prompt(request, context):
    return request.strip() + '\n\n' + json.dumps(context, ensure_ascii=False, sort_keys=True, indent=2)
