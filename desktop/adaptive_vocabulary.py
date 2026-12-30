"""Bounded, profile-scoped recovery hints from explicit memories and successful actions.
Not an acoustic model or a predictor of authorization. No extra storage or network calls.
"""
import re


def recovery_vocabulary(store, commands, speaker):
    if not isinstance(speaker,dict) or speaker.get('state')!='matched':return ''
    profile=speaker.get('profile_id')
    if not isinstance(profile,str) or not profile or profile=='workspace':return ''
    settings=store.settings()
    if not settings.get('conversation_memory',True):return ''
    candidates=[]
    for row in store.memories(profile):
        key=row['key']; value=row['value']
        if key.startswith('file alias: '):
            candidates.extend((key.split(': ',1)[1],value.replace('\\','/').rsplit('/',1)[-1]))
        elif key=='preferred name':candidates.append(value)
    if settings.get('command_learning'):
        rows=sorted(commands.rows(profile),key=lambda r:-r.get('successes',0))
        for row in rows[:12]:
            # Only explicit open-app phrases are useful as names. Never bias
            # a decoder towards predicted yes/no, amounts or destructive verbs.
            match=re.fullmatch(r'(?:please )?(?:open|launch|start) ([\w .+-]{1,60})[.!]?',row['phrase'],re.I)
            if match:candidates.append(match.group(1).strip())
    hints=[]; seen=set()
    for value in candidates:
        value=value.strip()
        if not re.fullmatch(r'[\w .+()-]{1,80}',value) or not re.search(r'[A-Za-z]',value):continue
        if value.casefold() in seen:continue
        if len(', '.join(hints+[value]))>320:break
        seen.add(value.casefold()); hints.append(value)
    return ', '.join(hints)
