"""Offline, standard-tier accounting calculations; not an enforcement ledger.

No existing reservations are changed. Text requests only: UTF-8 request bytes
plus 10,000 are assumed to bound provider input tokens, as in the prior guard.
This assumption and service tier must be verified by an enforcing harness.
"""
from decimal import Decimal

MILLION = Decimal(1000000)


def _rates(model, input_bound):
    if model == 'gpt-6.2-sol':
        # Maximum standard input rate, including 12-hour cache writes.
        return (Decimal('10'), Decimal('15')) if input_bound > 272000 else (Decimal('5'), Decimal('10'))
    if model == 'gpt-4.1-mini':
        return Decimal('0.8'), Decimal('3.2')
    if model == 'gpt-5.4-mini-2026-03-17':
        return Decimal('1.5'), Decimal('9')
    if model == 'gpt-5.5':
        return (Decimal('10'), Decimal('45')) if input_bound > 272000 else (Decimal('5'), Decimal('30'))
    raise ValueError('unsupported model')


def reservation(model, request_bytes, output_cap):
    if type(request_bytes) is not int or request_bytes < 0 or type(output_cap) is not int or output_cap <= 0:
        raise ValueError('invalid request bounds')
    bound = request_bytes + 10000
    inp, out = _rates(model, bound)
    return (bound * inp + output_cap * out) / MILLION


def settlement(model, request_bytes, output_cap, response):
    """Return a conservative usage-based estimate; malformed usage fails closed."""
    if not isinstance(response, dict) or not isinstance(response.get('usage'), dict):
        raise ValueError('provider usage missing')
    usage = response['usage']
    tokens_in = usage.get('input_tokens', usage.get('prompt_tokens'))
    tokens_out = usage.get('output_tokens', usage.get('completion_tokens'))
    if type(tokens_in) is not int or type(tokens_out) is not int or min(tokens_in, tokens_out) < 0:
        raise ValueError('provider usage invalid')
    if tokens_in > request_bytes + 10000 or tokens_out > output_cap:
        raise ValueError('usage exceeds reserved bounds')
    inp, out = _rates(model, tokens_in)
    value = (tokens_in * inp + tokens_out * out) / MILLION
    if value > reservation(model, request_bytes, output_cap):
        raise ValueError('usage exceeds reservation')
    return value
