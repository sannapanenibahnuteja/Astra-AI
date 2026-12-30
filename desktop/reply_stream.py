"""Only stream complete conversational sentences after an explicit empty plan."""
import json
import re
from desktop.conversation import success_claim

_PREFIX = re.compile(r'^\s*\{\s*"intent"\s*:\s*"conversation"\s*,\s*"actions"\s*:\s*\[\s*\]\s*,\s*"reply"\s*:\s*"')


def sentences(raw):
    if len(raw)>16000:return ''
    match=_PREFIX.match(raw)
    if not match:return ''
    fragment=raw[match.end():]
    try:
        value=json.loads('"'+fragment+'"')
    except ValueError:
        try:value,_=json.JSONDecoder().raw_decode('"'+fragment)
        except ValueError:return ''
    if len(value)>4000 or any(0xd800<=ord(c)<=0xdfff for c in value):return ''
    end=0
    for stop in re.finditer(r'[.!?]\s+|\n',value):
        if success_claim(value[end:stop.end()].strip()):break
        end=stop.end()
    return value[:end]


def unique_fields(items):
    result=dict(items)
    if len(result)!=len(items):raise ValueError('Duplicate field')
    return result
