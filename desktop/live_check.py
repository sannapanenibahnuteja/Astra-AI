"""User-started, isolated speaker/room test. Never dispatch captured text."""
import time
from desktop.voice import Voice
from desktop.interruption import reply_stop_control
from desktop.voice_triggers import split_wake


def outcome(engine, stage, reason, matched_stop):
    if engine.closed.is_set() or engine.stream_glitches>=20 or engine.dsp_frames<50:
        raise ValueError('Audio was interrupted. Check the microphone and speakers and retry.')
    if engine.input_signal_frames<10:
        raise ValueError('No usable microphone signal. Check mute and the Windows input device, then retry.')
    stopped=bool(engine.interruptions)
    if stage=='noise':
        passed=not stopped and not engine.pending_verifications and not engine.delivery_pending
        if not passed and not stopped:reason='Still checking a sound at the end. Retry during the first sentence.'
    else:
        passed=stopped and matched_stop
        if stopped and not passed:reason='A different request interrupted Bob. Try the full stop phrase.'
        if not stopped and not reason:reason='No verified phrase. Speak during the first sentence.'
    return passed, stopped, reason


def check(runtime, owner, stage):
    source=runtime._voice
    if stage not in ('noise','voice') or owner not in source.speaker.profiles:
        raise ValueError('Select a saved voice and a test stage.')
    if not source.speaker_enabled or not source.audio_options['audio_verified_interruptions']:
        raise ValueError('Enable voice recognition and verified interruptions, then save settings.')
    if source._hold or not source._operation.acquire(False):
        raise ValueError('End the voice conversation before testing.')
    probe=Voice()
    try:
        source._pause_wake()
        probe.speaker_enabled=True
        probe.speaker=source.speaker
        probe.speaker_focus=owner
        probe.audio_options={**source.audio_options,'audio_streaming_preview':False}
        probe.microphone_calibration=source.microphone_calibration
        probe.transcription_model=source.transcription_model
        probe.turn_pause_ms=source.turn_pause_ms
        probe.pause_model=source.pause_model
        probe._hold=True
        probe._load_model()
        from desktop.local_speech import render
        data=render('This is the sound check. I will keep speaking for a few seconds while you try the test. '
                    'The microphone is active now. I am checking speech and noise without doing any tasks. '
                    'You can keep listening until I finish this sentence. Thank you for trying the sound check.')
        probe.begin_response('live-test')
        probe.on_interrupt=lambda permit:probe.consume_interrupt(permit,'live-test')
        probe.response_active=True
        engine=probe._ensure_duplex()
        if not engine:raise ValueError(probe.status().get('error') or 'Could not start microphone and speakers.')
        verified=set()
        authorize=engine.authorize_interrupt
        def observe(turn, partial=False):
            accepted=authorize(turn,partial)
            if accepted:
                text=turn.recognition['result']['text']
                if split_wake(text)[0] and reply_stop_control(text):
                    verified.add(turn.serial)
            return accepted
        engine.authorize_interrupt=observe
        started=time.monotonic()
        engine.play(data,probe._cancel,probe._speech_interrupted)
        reason=probe.status().get('interruption_reason','')
        passed,stopped,reason=outcome(engine,stage,reason,engine.last_interrupted_serial in verified)
        return {'passed':passed,'stopped':stopped,'stage':stage,
                'reason':reason,'seconds':round(time.monotonic()-started,1),'device':probe.status().get('input_device','')}
    finally:
        probe.finish_response('live-test')
        probe.speaker=None
        try:probe.close()
        finally:source._operation.release()
