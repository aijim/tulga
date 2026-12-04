"""Tools for preparing matched state/history prompts; supply equivalent information."""
from context.prompt_renderer import render_prompt

def prepare_pair(question, state, history):
    return {'state': render_prompt(question, state), 'history': render_prompt(question, history)}
