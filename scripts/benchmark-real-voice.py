"""Opt-in local mic benchmark; no commands, account, stored recordings or transcripts."""
import argparse
import gc
import json
import math
from pathlib import Path
import re
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
PHRASES=(
    'Hey Bob, what should I do today?',
    'Okay Bob, tell me a funny story.',
    'Hey Bob, do not delete the file.',
    'Hey Bob, open the second document, not the first.',
    'Hey Bob, remember that I prefer tea.',
    'Okay Bob, actually make that tomorrow at seven.',
    'Hey Bob, turn down the volume a little.',
    'Hey Bob, can you explain what we were discussing?',
    'Okay Bob, stop talking for a moment.',
    'Hey Bob, my friend is coming from Bengaluru.',
)


def words(value):
    return re.findall(r"[\w]+(?:'[\w]+)?",value.casefold(),flags=re.UNICODE)


def distance(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        following=[i]
        for j,y in enumerate(b,1):
            following.append(min(row[j]+1,following[-1]+1,row[j-1]+(x!=y)))
        row=following
    return row[-1]


def metrics(trials):
    count=len(trials)
    elapsed=sorted(t['decode_ms'] for t in trials)
    n=sum(t['reference_words'] for t in trials)
    errors=sum(t['word_errors'] for t in trials)
    return {'trials':count,'reference_words':n,'word_errors':errors,
            'word_error_rate':round(errors/n,4) if n else None,
            'no_words':sum(not t['text_present'] for t in trials),
            'review_required':sum(t['review_required'] for t in trials),
            'transcribed_wake_prefixes':sum(t['wake_prefix'] for t in trials),
            'median_decode_ms':round(statistics.median(elapsed),1) if elapsed else None,
            'p95_decode_ms':round(elapsed[math.ceil(.95*count)-1],1) if elapsed else None}


def collect(conditions):
    import numpy as np
    import sounddevice as sd
    info=sd.query_devices(kind='input')
    rate=int(info['default_samplerate'])
    if not 8000<=rate<=192000:raise RuntimeError('Unsupported input sampling rate.')
    samples=[]
    print('This records only after you press Enter. Audio stays in RAM; no transcript or audio is written to disk.')
    print('Use your usual microphone. Do not speak private information. Close Bob before continuing.')
    for condition in conditions:
        input(f'Prepare the {condition} condition, then press Enter. ')
        for index,phrase in enumerate(PHRASES,1):
            print(f'{index}/{len(PHRASES)}: {phrase}')
            input('Press Enter, then read the phrase within 7 seconds: ')
            data=sd.rec(rate*7,samplerate=rate,channels=1,dtype='float32',blocking=True).reshape(-1)
            if not np.isfinite(data).all():raise RuntimeError('Invalid microphone samples.')
            # Standard ASR input: mono 16 kHz, antialiased resampling.
            import io, wave
            from faster_whisper.audio import decode_audio
            buffer=io.BytesIO()
            with wave.open(buffer,'wb') as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate)
                wav.writeframes((np.clip(data,-1,1)*32767).astype('<i2').tobytes())
            buffer.seek(0)
            audio=decode_audio(buffer,sampling_rate=16000)
            samples.append((condition,index,phrase,audio))
    return samples


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--conditions',nargs='+',choices=['quiet','music','background_speech'],default=['quiet'])
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/bob-real-voice-report.json')
    args=parser.parse_args()
    from desktop.speech_models import options
    from desktop.voice import Voice
    from desktop.voice_triggers import split_wake
    available=[x['id'] for x in options() if x['installed']]
    if not available:raise RuntimeError('Build Bob and install the speech model files first.')
    if input('Start local microphone benchmark? Type TEST: ')!='TEST':return
    samples=collect(list(dict.fromkeys(args.conditions)))
    results=[]
    for identity in available:
        voice=Voice();voice.transcription_model=identity
        try:
            started=time.perf_counter();voice._load_model();load=round((time.perf_counter()-started)*1000,1)
            rows=[]
            for condition,index,phrase,audio in samples:
                start=time.perf_counter();result=voice.transcribe(audio,room_mode='quiet' if condition=='quiet' else 'balanced')
                elapsed=(time.perf_counter()-start)*1000
                reference=words(phrase);decoded=words(result.get('text',''))
                rows.append({'condition':condition,'phrase_id':index,'reference_words':len(reference),
                    'word_errors':distance(reference,decoded),'text_present':bool(decoded),
                    'review_required':bool(result.get('needs_review')),'wake_prefix':split_wake(result.get('text',''))[0],
                    'decode_ms':round(elapsed,1)})
            results.append({'model':identity,'load_ms':load,'overall':metrics(rows),
                'by_condition':{c:metrics([x for x in rows if x['condition']==c]) for c in dict.fromkeys(args.conditions)},'trials':rows})
        finally:
            voice.close();del voice;gc.collect()
    del samples
    report={'schema':1,'scope':'Real microphone recordings, final ASR only. Not standby wake detection, diarization, speaker separation, command execution, model training or end-to-end latency.', 'models':results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps([{'model':x['model'],'overall':x['overall']} for x in results],indent=2))
    print('Aggregate report saved to:',args.output)

if __name__=='__main__':main()
