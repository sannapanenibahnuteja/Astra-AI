"""Offline replay through Bob's real DSP, local neural models and cancellation gate."""
from pathlib import Path
import sys, tempfile, queue, time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from desktop.voice import Voice
from desktop.local_speech import render
from desktop.speaker import SpeakerProfiles
from desktop.duplex_audio import DuplexAudio, wav_samples, RATE, BLOCK
from desktop.speech_models import path_for
from faster_whisper import WhisperModel


def speech(text, voice='kokoro-adam'):
    return wav_samples(render(text,voice))


def paced_check(voice, signal, expected, short=False, offset_samples=0):
    """Only replace the sound card. Clock the real callback and playback at 10 ms."""
    import threading
    from collections import deque
    from types import SimpleNamespace
    from desktop.interruption import reply_stop_control
    data=render('Here are some ideas for your weekend. You can visit the museum or go for a walk. '
                'Take a break and spend a quiet afternoon with a friend.'+
                ('' if short else ' There is still time to see a new exhibition and have dinner afterwards.'),'kokoro-emma')
    engine=DuplexAudio(lambda:voice._barge_in(engine),voice._update,voice.audio_options)
    voice._duplex=engine
    voice._speech_interrupted.clear()
    voice.begin_response('paced')
    voice.on_interrupt=lambda permit:voice.consume_interrupt(permit,'paced')
    voice.configure_interruptions(engine)
    engine.verify_interrupt=voice._focus_accept
    engine.detector.quiet_frames=voice.listening_pause_ms()//10
    engine.detector.adaptive=True
    authorize=engine.authorize_interrupt
    match=voice._match_speaker
    def measure_match(samples,rate,owner):
        result=match(samples,rate,owner)
        print('Synthetic voice',result.get('state'),result.get('similarity'),len(samples),flush=True)
        return result
    voice._match_speaker=measure_match
    decode=voice._decode_interruption
    def measure_decode(turn,partial):
        result=decode(turn,partial)
        print('Synthetic transcript',result,flush=True)
        return result
    voice._decode_interruption=measure_decode
    def measure(turn,partial=False):
        before=time.monotonic()
        result=authorize(turn,partial)
        print('candidate',turn.serial,'endpoint',round(before-engine.play_started,2),
              'verification',round(time.monotonic()-before,2),'accepted',result,flush=True)
        return result
    engine.authorize_interrupt=measure
    engine.worker.start()
    player=threading.Thread(target=engine.play,args=(data,voice._cancel,voice._speech_interrupted))
    delay=deque([np.zeros(BLOCK,np.float32) for _ in range(6)])
    tail=np.zeros(offset_samples,np.float32)
    timing=SimpleNamespace(outputBufferDacTime=.06,inputBufferAdcTime=0.)
    try:
        player.start()
        start=time.monotonic()
        while engine.play_done.is_set():
            if not player.is_alive() or time.monotonic()-start>3:raise RuntimeError('No playback')
            time.sleep(.002)
        start=time.monotonic()
        for idx in range(2000):
            delayed=np.concatenate((tail,delay.popleft()))
            mic=.30*delayed[:BLOCK]
            tail=delayed[BLOCK:]
            offset=idx*BLOCK-2*RATE
            if 0<=offset<len(signal):
                part=signal[offset:offset+BLOCK]
                mic[:len(part)]+=.45*part
            output=np.zeros((BLOCK,2),np.float32)
            engine._audio(mic[:,None],output,BLOCK,timing,None)
            delay.append(output[:,0].copy())
            if engine.error:raise RuntimeError(engine.error)
            if engine.play_done.is_set():break
            time.sleep(max(0.,start+(idx+1)*.01-time.monotonic()))
        player.join(1)
        if player.is_alive() or engine.error or engine.dsp_frames<200:raise RuntimeError('Incomplete playback')
        if expected:
            print('Verification',voice.status().get('interruption_reason'),engine.turn_serial,
                  engine.pending_verifications,engine.rejected_acoustic_turns,flush=True)
            turn=engine.utterances.get(timeout=2)
            assert reply_stop_control(turn.recognition['result']['text'])
            assert engine.position==0 and voice._speech_interrupted.is_set()
        else:
            assert engine.position==len(engine.samples)>0 and not engine.pending_verifications
            assert not voice._speech_interrupted.is_set() and engine.utterances.empty()
        print('Paced callback',engine.dsp_frames,'frames, stops',engine.interruptions,flush=True)
        assert engine.interruptions==int(expected)
    finally:
        voice._match_speaker=match
        voice._decode_interruption=decode
        engine.close()
        player.join(1)
        voice.finish_response('paced')
        voice._duplex=None


def replay(voice, signal, playback):
    size=(len(signal)//BLOCK+401)*BLOCK
    far=np.resize(playback,size)*.24 if playback is not None else np.zeros(size,np.float32)
    near=np.r_[np.zeros(2880,np.float32),far[:-2880]*.3]
    near[2*RATE:2*RATE+len(signal)]+=signal*.45
    engine=DuplexAudio(lambda:voice._barge_in(engine),voice._update,voice.audio_options)
    voice._duplex=engine
    voice.begin_response('fixture')
    voice.on_interrupt=lambda permit:voice.consume_interrupt(permit,'fixture')
    voice.configure_interruptions(engine)
    engine.verify_interrupt=voice._focus_accept
    engine.response_active=lambda:True
    engine.play_started=100.
    engine.echo_until=float('inf') if playback is not None else 0.
    engine.blocks=queue.Queue()
    events=[]
    def verify(turn):
        start=time.monotonic()
        engine._deliver_focused_turn(turn)
        print(voice.status().get('interruption_reason'),flush=True)
        events.append((bool(turn.recognition),round(time.monotonic()-start,3)))
    engine._submit_focused_turn=verify
    def status(**values):

        if 'level' in values and engine.blocks.empty():
            engine.closed.set()
    engine.on_status=status
    try:
        for i in range(0,size,BLOCK):
            engine.blocks.put((near[i:i+BLOCK],far[i:i+BLOCK],60))
        from unittest.mock import patch
        with patch('desktop.duplex_audio.time') as clock:
            clock.monotonic.side_effect=lambda:100.+(size/BLOCK-engine.blocks.qsize())*.01
            engine._work()
        if engine.error: raise RuntimeError(engine.error)
        print('onsets',engine.turn_serial,'verification (accepted, seconds)',events,flush=True)
        return engine.interruptions
    finally:
        voice.finish_response('fixture')
        engine.close()
        voice._duplex=None


def main():
    with tempfile.TemporaryDirectory() as folder:
        voice=Voice()
        voice.speaker=SpeakerProfiles(folder)
        voice.speaker_enabled=True
        voice.audio_options['audio_verified_interruptions']=True
        for text in [
            'I would like to plan a journey tomorrow morning. Please remind me to pack my bags and call a friend before we leave.',
            'The weather is beautiful this afternoon and I think I might take a walk in the park after finishing my lunch.',
            'Please read the first chapter of this book aloud while I finish making dinner for my family tonight.']:
            voice.speaker.enroll('Fixture',speech(text+' I usually speak at a comfortable pace and prefer short answers.'),RATE)
        voice.speaker_focus=voice.speaker.active
        voice._model=WhisperModel(str(path_for(sys.argv[1] if len(sys.argv)>1 else 'small.en')),device='cpu',compute_type='int8',cpu_threads=4,local_files_only=True)
        playback=speech('Here are some ideas for your weekend. You can visit the museum or go for a walk.','kokoro-emma')
        noise=np.random.default_rng(7).normal(0,.0001,2*RATE).astype('float32')
        noise[::RATE//4]=.8
        phrase='Hey Bob, please stop talking.'
        results={}
        t=np.arange(2*RATE)/RATE
        phase=2*np.pi*np.cumsum(490+150*np.sin(11*t)+32*np.sin(73*t))/RATE
        creak=((np.sin(phase)+.23*np.sin(2*phase))*.22*np.maximum(0,np.sin(8*t))).astype(np.float32)
        taps=(.7*np.exp(-55*(t%.29))*np.sin(2*np.pi*166*t)).astype(np.float32)
        paced_check(voice,speech(phrase),True,short=True)
        paced_check(voice,creak+taps,False)
        paced_check(voice,speech(phrase),True)
        paced_check(voice,speech(phrase),True,offset_samples=144)
        paced_check(voice,speech(phrase,'kokoro-bella'),False,offset_samples=144)
        for name,signal in [('chair',creak),('desk',taps),('combined',creak+taps)]:
            for state,reference in [('generation',None),('playback',playback)]:
                print(name,state,flush=True)
                if replay(voice,signal,reference):
                    raise AssertionError(f'{name} interrupted {state}')
        for name,signal in [('echo',noise*0),('taps',noise),('other',speech(phrase,'kokoro-bella')),('casual',speech('I was reading a book yesterday.')),('deliberate',speech(phrase))]:
            print(name,flush=True)
            results[name]=replay(voice,signal,playback)
        for trial in range(3):
            results[str(trial)]=replay(voice,speech(phrase),playback)
        voice.speaker.close()
        print(results)
        return results=={**dict(echo=0,taps=0,other=0,casual=0,deliberate=1),'0':1,'1':1,'2':1}


if __name__=='__main__':
    sys.exit(0 if main() else 1)
