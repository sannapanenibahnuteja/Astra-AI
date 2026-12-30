"""User-started, isolated speaker/room test. Never dispatch captured text."""
import time
from desktop.voice import Voice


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
        started=time.monotonic()
        engine.play(data,probe._cancel,probe._speech_interrupted)
        if engine.closed.is_set() or engine.stream_glitches>=20 or engine.dsp_frames<50:
            raise ValueError('Audio was interrupted. Check the microphone and speakers and retry.')
        stopped=bool(engine.interruptions)
        reason=probe.status().get('interruption_reason','')
        return {'passed':stopped==(stage=='voice'),'stopped':stopped,'stage':stage,
                'reason':reason,'seconds':round(time.monotonic()-started,1),'device':probe.status().get('input_device','')}
    finally:
        probe.finish_response('live-test')
        probe.speaker=None
        try:probe.close()
        finally:source._operation.release()
