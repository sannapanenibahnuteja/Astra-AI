"""Synthetic embedding tests, not acoustic model evaluation."""
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from desktop.speaker import SpeakerProfile, SpeakerProfiles

class MixedSpeakerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.bank=SpeakerProfiles(tmp.name);self.addCleanup(self.bank.close)
        for key,vec in [('alice',[1.,0.]),('ben',[0.,1.])]:
            profile=SpeakerProfile(tmp.name,key+'.dat')
            profile._profile={'name':key,'vector':np.array(vec)}
            self.bank.profiles[key]=profile
        self.bank.active='ben'
        self.rate=16000
        self.audio=(.05*np.sin(np.arange(self.rate*8)*2*np.pi*180/self.rate)).astype(np.float32)
        self.a=np.array([1.,0.]);self.b=np.array([0.,1.])

    def test_sequential_conflict_does_not_switch_profile(self):
        with patch.object(self.bank.extractor,'embedding',side_effect=[self.a,self.a,self.b]) as embed:
            result=self.bank.identify(self.audio,self.rate)
        self.assertEqual(result['state'],'uncertain');self.assertTrue(result['mixed_speaker_evidence'])
        self.assertNotIn('profile_id',result);self.assertEqual(self.bank.active,'ben');self.assertEqual(embed.call_count,3)

    def test_owner_focus_also_rejects_conflict(self):
        with patch.object(self.bank.extractor,'embedding',side_effect=[self.a,self.b]):
            result=self.bank.identify_target('alice',self.audio,self.rate)
        self.assertEqual(result['state'],'uncertain');self.assertEqual(self.bank.active,'ben')

    def test_consistent_long_capture(self):
        with patch.object(self.bank.extractor,'embedding',return_value=self.a) as embed:
            result=self.bank.identify(self.audio,self.rate)
        self.assertEqual(result['profile_id'],'alice');self.assertEqual(embed.call_count,3)

    def test_short_capture_keeps_one_inference(self):
        with patch.object(self.bank.extractor,'embedding',return_value=self.a) as embed:
            result=self.bank.identify(self.audio[:self.rate*3],self.rate)
        self.assertEqual(result['profile_id'],'alice');self.assertEqual(embed.call_count,1)

    def test_single_profile_keeps_one_inference(self):
        self.bank.profiles.pop('ben')
        with patch.object(self.bank.extractor,'embedding',return_value=self.a) as embed:
            result=self.bank.identify(self.audio,self.rate)
        self.assertEqual(result['profile_id'],'alice');self.assertEqual(embed.call_count,1)

    def test_no_selection_when_tentative(self):
        with patch.object(self.bank.extractor,'embedding',return_value=self.a):
            result=self.bank.identify(self.audio,self.rate,select=False)
        self.assertEqual(result['profile_id'],'alice');self.assertEqual(self.bank.active,'ben')

    def test_ambiguous_chunk_is_not_positive_conflict(self):
        with patch.object(self.bank.extractor,'embedding',side_effect=[self.a,np.array([.707,.707]),self.a]):
            result=self.bank.identify(self.audio,self.rate)
        self.assertEqual(result['profile_id'],'alice')

class BenchmarkMathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        from pathlib import Path
        spec=importlib.util.spec_from_file_location('voice_benchmark',Path(__file__).resolve().parents[1]/'scripts'/'benchmark-real-voice.py')
        cls.bench=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.bench)

    def test_word_edit_distance_preserves_negations(self):
        b=self.bench
        self.assertEqual(b.distance(b.words('do not delete'),b.words('do delete')),1)
        self.assertEqual(b.distance(b.words('hey bob'),b.words('Hey, Bob!')),0)
        self.assertEqual(b.distance([],['extra']),1)

    def test_metrics_no_words_and_latency(self):
        rows=[dict(reference_words=3,word_errors=3,text_present=False,review_required=False,wake_prefix=False,decode_ms=200),dict(reference_words=2,word_errors=0,text_present=True,review_required=False,wake_prefix=True,decode_ms=100)]
        result=self.bench.metrics(rows)
        self.assertEqual(result['word_error_rate'],.6);self.assertEqual(result['no_words'],1)
        self.assertEqual(result['median_decode_ms'],150);self.assertEqual(result['p95_decode_ms'],200)
        self.assertEqual(result['transcribed_wake_prefixes'],1)

    def test_empty_metrics_not_success(self):
        result=self.bench.metrics([])
        self.assertIsNone(result['word_error_rate']);self.assertIsNone(result['median_decode_ms'])
