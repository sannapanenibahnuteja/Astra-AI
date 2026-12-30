"""Regression tests for partial ASR recovery; synthetic inputs, not real speech."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import numpy as np
from desktop.recognition import Recognizer
from desktop.voice import Voice


def seg(text, logprob=-.2, confidence=.95):
    return SimpleNamespace(text=text, avg_logprob=logprob, no_speech_prob=.1,
                           words=[SimpleNamespace(probability=confidence)])


class PartialRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.audio=np.ones(16000, dtype=np.float32)*.02
        self.cancel=threading.Event()
        self.original=[seg("don't", -1.3), seg('delete this file')]

    def decode(self, candidate, original=None, gate=None, allow_retry=True):
        self.model=Mock()
        self.model.transcribe.side_effect=[(iter(self.original if original is None else original), None), (iter(candidate),None)]
        self.gate=gate if gate is not None else Mock(side_effect=lambda audio:audio)
        return Recognizer().decode(self.model,self.audio,self.cancel,self.gate,allow_retry=allow_retry)

    def test_recovers_missing_negation_but_requires_review(self):
        out=self.decode([seg("don't delete this file")])
        self.assertEqual(out['text'],"don't delete this file")
        self.assertTrue(out['needs_review']); self.assertEqual(out['capture_status'],'partial_recovery')
        self.assertEqual(self.model.transcribe.call_count,2)
        self.assertFalse(self.model.transcribe.call_args.kwargs['vad_filter'])

    def test_conflicting_alternative_cannot_replace_transcript(self):
        out=self.decode([seg('delete every file in this folder')])
        self.assertEqual(out['text'],'delete this file');self.assertTrue(out['needs_review'])

    def test_low_confidence_alternative_is_not_used(self):
        out=self.decode([seg("don't delete this file",confidence=.4)])
        self.assertEqual(out['text'],'delete this file');self.assertTrue(out['needs_review'])

    def test_no_extra_inference_for_clean_capture(self):
        out=self.decode([],original=[seg('open calculator')])
        self.assertFalse(out['needs_review']);self.assertEqual(self.model.transcribe.call_count,1)
        self.gate.assert_not_called()

    def test_retry_disallowed(self):
        self.assertTrue(self.decode([],allow_retry=False)['needs_review']);self.gate.assert_not_called()

    def test_gate_rejection_keeps_review(self):
        self.assertTrue(self.decode([],gate=Mock(return_value=None))['needs_review'])
        self.assertEqual(self.model.transcribe.call_count,1)

    def test_failed_optional_retry_keeps_review(self):
        self.assertTrue(self.decode([],gate=Mock(side_effect=RuntimeError('unavailable')))['needs_review'])

    def test_cancellation_after_gate_prevents_retry_and_output(self):
        def stop(audio):self.cancel.set();return audio
        out=self.decode([seg('delete this file')],gate=stop)
        self.assertEqual(out['text'],'');self.assertEqual(self.model.transcribe.call_count,1)

    def test_full_long_retry_buffer_preserved(self):
        audio=np.ones(16000*25,dtype=np.float32)*.02
        with patch('desktop.duplex_audio.acoustic_speech',return_value=True):
            self.assertIs(Voice._retry_audio(audio),audio)

    def test_overlong_retry_rejected_not_truncated(self):
        self.assertIsNone(Voice._retry_audio(np.ones(16000*32,dtype=np.float32)))
