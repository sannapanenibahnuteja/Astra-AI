"""Regression checks for explicit attention and deferred memory selection."""
import tempfile
import unittest
from unittest.mock import Mock, patch
import numpy as np
from desktop.voice import Voice
from desktop.runtime import Runtime


def turn(text='the second one', profile='alice', **fields):
    return dict(text=text, confidence=.97, needs_review=False,
                speaker={'state':'matched','name':profile,'profile_id':profile}, **fields)


class AddressedSpeechTests(unittest.TestCase):
    def setUp(self):
        self.v=Voice();self.addCleanup(self.v.close)
        self.v.speaker_enabled=True

    def test_expected_answer_from_owner_is_ignored_without_wake(self):
        self.v.expected_reply.arm('Which one?', 'alice')
        self.assertTrue(self.v.filter_voice_trigger(turn())['ignored'])

    def test_explicit_wake_answer_is_accepted(self):
        self.v.expected_reply.arm('Which one?', 'alice')
        out=self.v.filter_voice_trigger(turn('Hey Bob, the second one'))
        self.assertEqual(out['text'],'the second one')
        self.assertTrue(out['explicitly_addressed'])

    def test_granted_reply_is_one_use(self):
        self.v.expected_reply.arm('Which one?', 'alice');self.v.arm_wake(owner='alice')
        out=self.v.filter_voice_trigger(turn())
        self.assertTrue(out['expected_reply']);self.assertTrue(out['explicitly_addressed'])
        self.assertTrue(self.v.filter_voice_trigger(turn())['ignored'])

    def test_expected_answer_cannot_override_other_owners_grant(self):
        self.v.expected_reply.arm('Which one?', 'alice');self.v.arm_wake(owner='bob')
        self.assertTrue(self.v.filter_voice_trigger(turn())['ignored'])
        self.assertFalse(self.v.wake_window_open())


class DeferredSpeakerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.r=Runtime(self.tmp.name);self.v=self.r._voice;self.addCleanup(self.v.close)
        self.v.speaker_enabled=True;self.v.speaker_focus='*'
        self.v.speaker.profiles={'alice':Mock(),'bob':Mock()};self.v.speaker.active='alice'

    def capture(self,text,**changes):
        out=turn(text,'bob');out.update(changes)
        self.v.last_speaker=dict(out['speaker'])
        with patch.object(self.v,'listen',return_value=out):return self.r.listen()

    def test_candidate_recognition_does_not_select_profile(self):
        with patch.object(self.v,'_match_speaker',return_value=turn(profile='bob')['speaker']):
            candidate=self.v._recognize_speaker({},np.zeros(48000),48000,None,select=False)
        self.assertEqual(candidate['speaker']['profile_id'],'bob')
        self.assertEqual(self.v.speaker.active,'alice')

    def test_ambient_speech_does_not_change_memory_space(self):
        out=self.capture('talking to somebody else')
        self.assertTrue(out['ignored']);self.assertEqual(self.r._memory_profile(),'alice')
        self.assertEqual(self.v.last_speaker['state'],'uncertain')
        self.assertNotIn('profile_id',out['speaker'])

    def test_accepted_turn_switches_memory_space(self):
        out=self.capture('Hey Bob, tell me a joke')
        self.assertEqual(out['text'],'tell me a joke');self.assertEqual(self.r._memory_profile(),'bob')
        self.assertEqual(out['speaker'],self.v.last_speaker)
        self.assertEqual(self.r.voice_conversation(None,out['speaker'],out['text']),self.r._store.voice_conversation('bob'))

    def test_wake_only_does_not_switch_profile(self):
        out=self.capture('Hey Bob')
        self.assertTrue(out['wake_triggered']);self.assertEqual(self.r._memory_profile(),'alice')
        self.assertEqual(self.v._wake_owner,'bob')

    def test_review_does_not_switch_profile(self):
        self.v.arm_wake()
        out=self.capture('open calculator',needs_review=True)
        self.assertTrue(out['needs_review']);self.assertEqual(self.r._memory_profile(),'alice')

    def test_group_heuristic_receives_address_evidence(self):
        self.r._attention.activate()
        with patch.object(self.r._attention,'evaluate',wraps=self.r._attention.evaluate) as evaluate:
            out=self.capture('Hey Bob, she said something interesting')
        self.assertEqual(evaluate.call_args.args[0],'Hey Bob, she said something interesting')
        self.assertTrue(out['attention']['accept'])
