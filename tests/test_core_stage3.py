import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from desktop.voice import Voice
from desktop.recognition import transcript_result
from desktop.runtime import Runtime


def turn(text='open calculator', **fields):
    return dict(text=text,confidence=.97,needs_review=False,**fields)


class WakeCaptureTests(unittest.TestCase):
    def setUp(self):
        self.voice=Voice()
        self.addCleanup(self.voice.close)

    def test_empty_capture_consumes_grant(self):
        self.voice.arm_wake()
        self.voice.filter_voice_trigger(turn('',capture_status='no_words'),armed=self.voice.capture_wake_token())
        self.assertFalse(self.voice.wake_window_open())
        self.assertTrue(self.voice.filter_voice_trigger(turn())['ignored'])

    def test_rejected_speaker_consumes_grant(self):
        self.voice.arm_wake(owner='owner')
        self.voice.filter_voice_trigger(turn('',ignored=True,speaker={'state':'ignored'}),armed=self.voice.capture_wake_token())
        self.assertFalse(self.voice.wake_window_open())

    def test_stop_invalidates_capture_including_explicit_wake(self):
        self.voice.arm_wake();token=self.voice.capture_wake_token();self.voice.stop()
        for text in ('Hey Bob, open calculator','open calculator'):
            self.assertTrue(self.voice.filter_voice_trigger(turn(text),armed=token)['ignored'])

    def test_rearm_does_not_allow_old_capture(self):
        self.voice.arm_wake();old=self.voice.capture_wake_token();self.voice.arm_wake()
        self.assertTrue(self.voice.filter_voice_trigger(turn(),armed=old)['ignored'])
        self.assertTrue(self.voice.wake_window_open())
        self.assertEqual(self.voice.filter_voice_trigger(turn(),armed=self.voice.capture_wake_token())['text'],'open calculator')

    def test_snapshot_can_only_be_used_once(self):
        self.voice.arm_wake();token=self.voice.capture_wake_token()
        self.assertEqual(self.voice.filter_voice_trigger(turn(),armed=token)['text'],'open calculator')
        self.assertTrue(self.voice.filter_voice_trigger(turn(),armed=token)['ignored'])

    def test_slow_decode_without_cancellation_remains_allowed(self):
        self.voice.arm_wake();token=self.voice.capture_wake_token();self.voice._wake_until=0.
        self.assertEqual(self.voice.filter_voice_trigger(turn(),armed=token)['text'],'open calculator')

    def test_session_end_invalidates_capture(self):
        self.voice.arm_wake();token=self.voice.capture_wake_token();self.voice.session(False)
        self.assertTrue(self.voice.filter_voice_trigger(turn(),armed=token)['ignored'])

    def test_stale_capture_rejected_even_with_opt_out(self):
        self.voice.audio_options['audio_wake_phrase_only']=False
        token=self.voice.capture_wake_token();self.voice.stop()
        self.assertTrue(self.voice.filter_voice_trigger(turn(),armed=token)['ignored'])

    def test_expected_reply_does_not_leave_unused_wake_permission(self):
        self.voice.speaker_enabled=True;self.voice.arm_wake(owner='owner')
        self.voice.expected_reply.arm('Which one?', 'owner')
        self.assertTrue(self.voice.filter_voice_trigger(turn('the second one',speaker={'state':'matched','profile_id':'owner'}))['expected_reply'])
        self.assertFalse(self.voice.wake_window_open())

    def test_runtime_snapshots_token_and_rejects_capture_cancelled_mid_decode(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Runtime(folder);self.addCleanup(runtime._voice.close)
            runtime._voice.arm_wake()
            def stopped():
                runtime._voice.stop();return turn('Hey Bob, open calculator')
            with patch.object(runtime._voice,'listen',side_effect=stopped):
                self.assertTrue(runtime.listen()['ignored'])


class PartialTranscriptTests(unittest.TestCase):
    def seg(self,text,logprob=-.2,no_speech=.1):
        return SimpleNamespace(text=text,avg_logprob=logprob,no_speech_prob=no_speech,words=[SimpleNamespace(probability=.98)])

    def test_missing_speech_like_negation_requires_review(self):
        result=transcript_result([self.seg("don't",-1.3),self.seg('delete that file')])
        self.assertTrue(result['needs_review'])
        self.assertEqual(result['omitted_speech_segments'],1)

    def test_silence_does_not_force_review(self):
        result=transcript_result([self.seg('noise',-1.3,.9),self.seg('open calculator')])
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['omitted_speech_segments'],0)

    def test_good_segments_keep_context(self):
        result=transcript_result([self.seg('tell me about'),self.seg('my last question')])
        self.assertEqual(result['text'],'tell me about my last question')
        self.assertFalse(result['needs_review'])
