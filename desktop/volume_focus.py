"""Temporary, scoped Windows audio-session ducking; no endpoint or mic changes."""
from contextlib import contextmanager
import logging
import os
import sys
import threading

_CAPTURE_LOCK=threading.Lock()


@contextmanager
def duck_sessions(sessions, excluded, factor=.10):
    """Duck individual sessions; preserve mute and any manual change during capture."""
    saved=[]
    seen=set()
    try:
        for session in sessions:
            try:
                if session.ProcessId in excluded:
                    continue
                identity=session.InstanceIdentifier
                if not identity or identity in seen:
                    continue
                seen.add(identity)
                volume=session.SimpleAudioVolume
                original=float(volume.GetMasterVolume())
                if not 0 < original <= 1 or volume.GetMute():
                    continue
                lowered=original*factor
                volume.SetMasterVolume(lowered,None)
                saved.append((volume,original,lowered))
            except Exception:
                logging.debug('Background audio session unavailable',exc_info=True)
        yield len(saved)
    finally:
        for volume,original,lowered in reversed(saved):
            try:
                # Respect a user or application volume change since ducking.
                if abs(float(volume.GetMasterVolume())-lowered)<.0001:
                    volume.SetMasterVolume(original,None)
            except Exception:
                logging.warning('Could not restore a background audio session',exc_info=True)


def _own_processes():
    import psutil
    own={os.getpid()}
    try:
        own.update(p.pid for p in psutil.Process().children(recursive=True))
    except (psutil.Error,OSError):
        pass
    return own


@contextmanager
def capture_volume_focus(enabled=True,report=lambda status:None):
    """COM is initialized and released on the capture thread, not audio callback.

    Restore on normal completion, no-speech timeout and exceptions. An abrupt
    process termination cannot be guaranteed to run the restoration code.
    """
    if not enabled or sys.platform!='win32' or not _CAPTURE_LOCK.acquire(blocking=False):
        yield
        return
    from contextlib import ExitStack
    with ExitStack() as cleanup:
        cleanup.callback(_CAPTURE_LOCK.release)
        try:
            import pythoncom
            from pycaw.pycaw import AudioUtilities
            pythoncom.CoInitialize()
            cleanup.callback(pythoncom.CoUninitialize)
            count=cleanup.enter_context(duck_sessions(AudioUtilities.GetAllSessions(),_own_processes()))
        except Exception:
            logging.warning('Background audio focus unavailable',exc_info=True)
            report('unavailable')
        else:
            report('ducked' if count else 'no active sessions')
        try:
            yield
        finally:
            cleanup.close()
            report('idle')
