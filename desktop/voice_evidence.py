"""Independent neural speech evidence for stopping a reply, never a sound trigger.

Uses the local Silero ONNX model already shipped with faster-whisper. Runs only
on completed candidates on the verification worker, not the audio callback.
No samples or transcripts are retained by this module.
"""
import numpy as np


def _refine_delay(mic, reference):
    """Correct sub-frame render delay on the verification worker only."""
    # WASAPI timing is rounded to a block. A small acoustic propagation
    # delay can still leave the reference dozens of samples out of phase.
    # Bound correlation to one second around the loudest playback region.
    width=min(len(reference),48000)
    energies=np.sum(reference.reshape(-1,480)**2,axis=1)
    start=int(np.clip(480*energies.argmax()-width//2,0,len(reference)-width))
    x=mic[start:start+width]
    y=reference[start:start+width]
    size=1 << (2*width-1).bit_length()
    corr=np.fft.irfft(np.fft.rfft(x,size)*np.fft.rfft(y,size).conj(),size)
    peak=np.concatenate((corr[-480:],corr[:481]))
    lag=int(peak.argmax())-480
    if not lag or peak.max()<=max(0.,corr[0])*1.05:
        return reference
    shifted=np.zeros_like(reference)
    if lag>0:shifted[lag:]=reference[:-lag]
    else:shifted[:lag]=reference[-lag:]
    return shifted


def aligned_identity(raw, cleaned, require_echo=False):
    """Exclude playback-only pre-roll and endpoint silence from the voiceprint."""
    raw, reference = raw
    if len(raw)!=len(cleaned) or len(reference)!=len(raw) or len(raw)<48000*.65 or len(raw)%480:
        return None
    levels=np.sqrt(np.mean(cleaned.reshape(-1,480)**2,axis=1))
    active=np.flatnonzero(levels>max(.0002,float(levels.max())*.06))
    if not len(active):return None
    # Remove only a coherent direct playback component. An unreliable
    # alignment must never increase the voiceprint's playback contamination.
    power=float(reference@reference)
    if power>1e-6:
        # Only retry a badly distorted voiceprint if several independent
        # frames demonstrate the same direct speaker-to-mic echo path.
        aligned=_refine_delay(raw,reference)
        ref=aligned.reshape(-1,480)
        mic=raw.reshape(-1,480)
        energy=np.sum(ref*ref,axis=1)
        cross=np.sum(ref*mic,axis=1)
        gains=cross/np.maximum(energy,1e-9)
        coherent=(energy>.0001)&(cross**2>.85*energy*np.sum(mic*mic,axis=1))&(gains>.01)&(gains<2)
        gain=float(np.median(gains[coherent])) if coherent.sum()>=12 else 0.
        if gain and np.sum(coherent & (abs(gains-gain)<gain*.2))>=12:
            raw=raw-aligned*gain
            # Use restored energy for boundaries. The AEC may have erased
            # the opening syllable or mistaken playback for a long pre-roll.
            rms=np.sqrt(np.mean(raw.reshape(-1,480)**2,axis=1))
            voiced=np.flatnonzero(rms>max(.0001,float(rms.max())*.015))
            if not len(voiced):return None
            return raw[max(0,voiced[0]-18)*480:(voiced[-1]+19)*480]
        if require_echo:return None
        gain=float(raw@reference)/power
        if 0<gain<2:raw=raw-reference*gain
    elif require_echo:return None
    return raw[max(0,active[0]-8)*480:(active[-1]+9)*480]


def mechanical_only(samples):
    """Veto isolated impacts and sustained narrow squeals at 16 kHz.

    Use the whole candidate so a tap beside a spoken request is harmless.
    Never use this heuristic as positive evidence of speech.
    """
    frames = samples[:len(samples)//320*320].reshape(-1,320)
    power = np.var(frames, axis=1)
    active = frames[power > max(1e-8, float(np.median(power))*.05)]
    if len(active) < 10:
        return True
    spectrum = abs(np.fft.rfft(active * np.hanning(320), axis=1))**2
    peaks = spectrum.argmax(axis=1)
    narrow = np.abs(np.arange(spectrum.shape[1]) - peaks[:,None]) <= 1
    tonal = (spectrum*narrow).sum(axis=1) > .96*spectrum.sum(axis=1)
    return bool(np.mean(tonal & (peaks >= 8)) > .90)


def interruption_speech(audio, room_mode='balanced'):
    from desktop.audio_pipeline import recognition_samples
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not 48000 * .5 <= len(samples) <= 48000 * 21:
        return False
    if not np.isfinite(samples).all():
        return False
    samples = recognition_samples(samples)
    samples = samples - float(samples.mean())
    rms = float(np.sqrt(np.mean(samples * samples)))
    quiet = room_mode == 'quiet'
    if rms < (.00012 if quiet else .0002):
        return False
    if mechanical_only(samples):
        return False
    # Bound normalization: quiet consonants remain useful, tiny residual sound
    # does not become a loud signal. The acoustic gate is separately mandatory.
    samples = np.clip(samples * min(6. if quiet else 4., max(1., .025 / rms)), -.999, .999)
    try:
        from faster_whisper.vad import get_speech_timestamps, VadOptions
        spans = get_speech_timestamps(samples, VadOptions(
            threshold=.55 if quiet else .70, min_speech_duration_ms=240 if quiet else 320,
            min_silence_duration_ms=120, speech_pad_ms=0))
    except Exception:
        # A missing/broken model must retain playback, not fall back to VAD-only.
        return False
    lengths = [max(0, min(len(samples), int(s['end'])) - max(0, int(s['start'])))
               for s in spans]
    return bool(lengths and max(lengths) >= (.24 if quiet else .32) * 16000
                and sum(lengths) >= (.35 if quiet else .45) * 16000)


def learnable_turn(result):
    """Only accepted high-confidence matched-user text may adjust timing."""
    return bool(isinstance(result, dict) and result.get('text', '').strip()
                and not result.get('ignored') and not result.get('needs_review', True)
                and result.get('confidence', 0) >= .80
                and result.get('speaker', {}).get('state') == 'matched'
                and result.get('speaker', {}).get('profile_id'))
