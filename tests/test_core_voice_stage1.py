import unittest
from unittest.mock import Mock, patch
from desktop.voice import Voice
from desktop.audio_pipeline import DEFAULT_AUDIO,validate_options
from desktop.volume_focus import duck_sessions,capture_volume_focus


def session(pid, identity, level=.8, muted=False):
    state={'level':level}
    v=Mock()
    v.GetMasterVolume.side_effect=lambda:state['level']
    v.GetMute.return_value=muted
    v.SetMasterVolume.side_effect=lambda value, _: state.update(level=value)
    s=Mock(ProcessId=pid,InstanceIdentifier=identity,SimpleAudioVolume=v)
    return s,state

class VolumeTests(unittest.TestCase):
    def test_exclude_bob_and_muted_sessions(self):
        media,m=session(10,'music'); bob,b=session(20,'bob'); muted,x=session(30,'muted',muted=True)
        with duck_sessions([media,bob,muted],{20}) as n:
            self.assertEqual(n,1);self.assertAlmostEqual(m['level'],.08);self.assertEqual(b['level'],.8);self.assertEqual(x['level'],.8)
        self.assertEqual(m['level'],.8)
        bob.SimpleAudioVolume.SetMasterVolume.assert_not_called()
        muted.SimpleAudioVolume.SetMasterVolume.assert_not_called()
    def test_restore_on_exception(self):
        media,m=session(1,'music')
        with self.assertRaises(RuntimeError):
            with duck_sessions([media],set()):raise RuntimeError('capture failed')
        self.assertEqual(m['level'],.8)
    def test_respect_user_adjustment(self):
        media,m=session(1,'music')
        with duck_sessions([media],set()):m['level']=.37
        self.assertEqual(m['level'],.37)
    def test_duplicate_session_not_ducked_twice(self):
        media,m=session(1,'music')
        with duck_sessions([media,media],set()) as n:self.assertEqual(n,1)
        self.assertEqual(media.SimpleAudioVolume.SetMasterVolume.call_count,2)
    def test_bad_session_does_not_block_good_session(self):
        broken=Mock(ProcessId=1,InstanceIdentifier='bad');broken.SimpleAudioVolume.GetMasterVolume.side_effect=RuntimeError('unavailable')
        good,m=session(2,'good')
        with duck_sessions([broken,good],set()) as n:self.assertEqual(n,1)
        self.assertEqual(m['level'],.8)
    def test_no_windows_dependency_on_other_platforms(self):
        with patch('desktop.volume_focus.sys.platform','linux'):
            with capture_volume_focus():pass

class StrictVoiceTests(unittest.TestCase):
    def setUp(self):self.voice=Voice()
    def turn(self,text,confidence=.96,review=False,**kw):
        return self.voice.filter_voice_trigger({'text':text,'confidence':confidence,'needs_review':review},**kw)
    def test_defaults_and_validation(self):
        self.assertFalse(DEFAULT_AUDIO['audio_hands_free_followups']);self.assertTrue(DEFAULT_AUDIO['audio_background_ducking'])
        with self.assertRaises(ValueError):validate_options({'audio_background_ducking':'yes'})
    def test_low_confidence_uses_up_wake_grant(self):
        self.voice.arm_wake();self.assertEqual(self.turn('turn up',.6,True)['text'],'turn up')
        self.assertTrue(self.turn('yes')['ignored'])
    def test_old_hands_free_setting_does_not_override_strict_mode(self):
        self.voice._hold=True;self.voice.audio_options['audio_hands_free_followups']=True
        self.assertTrue(self.turn('hello there',followup=True)['ignored'])
    def test_stop_revokes_wake(self):
        self.voice.arm_wake();self.voice.stop();self.assertFalse(self.voice.wake_window_open())
    def test_explicit_wake_remains_usable(self):
        self.assertEqual(self.turn('Hey Bob, what is the weather?')['text'],'what is the weather?')
    def test_capture_wrapper_preserves_result(self):
        self.voice.audio_options['audio_background_ducking']=False
        with patch.object(self.voice,'_listen_impl',return_value={'text':'hi'}) as capture:
            self.assertEqual(self.voice.listen(),{'text':'hi'});capture.assert_called_once()

if __name__=='__main__':unittest.main()
