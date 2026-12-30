"""Offline English Kokoro speech, using the existing sherpa-onnx runtime."""
import io
import threading
import wave
from desktop.local_models import model_root

VOICES = {'kokoro-adam':5,'kokoro-michael':6,'kokoro-george':9,'kokoro-lewis':10,'kokoro-bella':1,'kokoro-emma':7}
_lock=threading.Lock()
_tts=None


def available():
    try:
        root=model_root('kokoro-en-v0_19')
        return all((root/x).is_file() for x in ('model.onnx','voices.bin','tokens.txt')) and (root/'espeak-ng-data').is_dir()
    except FileNotFoundError: return False


def _engine():
    global _tts
    if _tts is None:
        import sherpa_onnx as so
        root=model_root('kokoro-en-v0_19')
        kokoro=so.OfflineTtsKokoroModelConfig(model=str(root/'model.onnx'),voices=str(root/'voices.bin'),tokens=str(root/'tokens.txt'),data_dir=str(root/'espeak-ng-data'))
        config=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=kokoro,num_threads=2,provider='cpu',debug=False),max_num_sentences=1)
        if not config.validate(): raise RuntimeError('Invalid local neural voice configuration')
        _tts=so.OfflineTts(config)
    return _tts


def warm():
    if not available(): return False
    with _lock: _engine()
    return True


def render(text,voice='',rate=0,expression='neutral'):
    import numpy as np
    from desktop.expression import STYLES
    if not available(): raise RuntimeError('Offline Kokoro model is not installed.')
    if not str(text).strip(): return None
    adjustment=STYLES.get(expression,(0,0))[0]
    speed=max(.65,min(1.5,1+(int(rate)*8+adjustment)/100))
    with _lock:
        audio=_engine().generate(str(text),sid=VOICES.get(voice,9),speed=speed)
    samples=np.asarray(audio.samples,dtype=np.float32).reshape(-1)
    sample_rate=int(audio.sample_rate)
    if sample_rate!=24000 or not 0<len(samples)<=sample_rate*180 or not np.isfinite(samples).all(): raise RuntimeError('Invalid local speech waveform')
    pcm=(np.clip(samples,-1,1)*32767).astype('<i2').tobytes()
    buffer=io.BytesIO()
    with wave.open(buffer,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(sample_rate);wav.writeframes(pcm)
    return buffer.getvalue()
