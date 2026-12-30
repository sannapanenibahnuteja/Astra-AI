import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch
import numpy as np
from desktop import local_embedding,local_speech,speech_output
from desktop.audio_pipeline import validate_options
from desktop.runtime import Runtime
from desktop.voice import Voice

class LocalModelTests(unittest.TestCase):
    def test_pooling_uses_attention_mask_and_normalizes(self):
        hidden=np.zeros((1,3,768),dtype=np.float32);hidden[0,0,0]=2;hidden[0,1,1]=2;hidden[0,2,2]=100
        session=Mock();session.get_inputs.return_value=[Mock(name='input')];session.get_inputs.return_value[0].name='input_ids'
        session.run.return_value=[hidden]
        token=Mock();token.encode.return_value=Mock(ids=[1,2,0],attention_mask=[1,1,0],type_ids=[0,0,0])
        with patch.object(local_embedding,'load',return_value=(session,token)):
            result=local_embedding.embed('test')
        self.assertAlmostEqual(result[0],2**-.5,places=5);self.assertAlmostEqual(result[1],result[0]);self.assertEqual(result[2],0)
        self.assertEqual(session.run.call_args.args[1]['input_ids'].shape,(1,3))
    def test_bad_embedding_shape_rejected(self):
        session=Mock();session.get_inputs.return_value=[];session.run.return_value=[np.zeros((1,768))]
        tok=Mock();tok.encode.return_value=Mock(ids=[1,2],attention_mask=[1,1],type_ids=[0,0])
        with patch.object(local_embedding,'load',return_value=(session,tok)):
            with self.assertRaises(ValueError):local_embedding.embed('test')
    def test_local_memory_does_not_use_cloud_endpoint(self):
        from desktop.semantic_memory import embedding
        with patch.object(local_embedding,'ready',return_value=True),patch.object(local_embedding,'embed',return_value=[.5]*768) as embed,patch('urllib.request.urlopen') as network:
            self.assertEqual(len(embedding('a private fact','http://localhost:11435')),768)
            embed.assert_called_once_with('a private fact');network.assert_not_called()
    def test_warming_returns_lexical_without_blocking(self):
        from desktop.semantic_memory import embedding
        with patch.object(local_embedding,'ready',return_value=False),patch.object(local_embedding,'warm') as warm,patch.object(local_embedding,'embed') as embed:
            with self.assertRaises(RuntimeError):embedding('test','')
            warm.assert_called_once();embed.assert_not_called()
    def test_auto_never_calls_azure(self):
        with patch.object(local_speech,'available',return_value=False),patch.object(speech_output,'neural_audio') as azure:
            self.assertIsNone(speech_output.configured_audio('test',Path('.')));azure.assert_not_called()
            with self.assertRaises(RuntimeError):speech_output.configured_audio('test',Path('.'),provider='kokoro')
            azure.assert_not_called()
    def test_auto_uses_local_voice(self):
        with patch.object(local_speech,'available',return_value=True),patch.object(local_speech,'render',return_value=b'RIFF') as render,patch.object(speech_output,'neural_audio') as azure:
            self.assertEqual(speech_output.configured_audio('test',Path('.'),'kokoro-george',1),b'RIFF');render.assert_called_once();azure.assert_not_called()
    def test_neural_pcm_conversion_and_voice_id(self):
        engine=Mock();engine.generate.return_value=Mock(samples=[0,.5,-.5],sample_rate=24000)
        with patch.object(local_speech,'available',return_value=True),patch.object(local_speech,'_engine',return_value=engine):
            audio=local_speech.render('hello','kokoro-george')
        with wave.open(io.BytesIO(audio)) as wav:self.assertEqual((wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()),(1,2,24000,3))
        self.assertEqual(engine.generate.call_args.kwargs['sid'],9)
    def test_nonfinite_audio_rejected(self):
        engine=Mock();engine.generate.return_value=Mock(samples=[float('nan')],sample_rate=24000)
        with patch.object(local_speech,'available',return_value=True),patch.object(local_speech,'_engine',return_value=engine):
            with self.assertRaises(RuntimeError):local_speech.render('hello')

class SpeakerBoundTests(unittest.TestCase):
    def test_other_speaker_cannot_use_wake_grant(self):
        v=Voice();v.arm_wake(owner='alice')
        result=v.filter_voice_trigger({'text':'open calculator','confidence':.99,'needs_review':False,'speaker':{'state':'matched','profile_id':'bob'}})
        self.assertTrue(result['ignored']);self.assertFalse(v.wake_window_open())
    def test_same_speaker_can_use_one_wake_grant(self):
        v=Voice();v.arm_wake(owner='alice');turn={'text':'open calculator','confidence':.99,'needs_review':False,'speaker':{'state':'matched','profile_id':'alice'}}
        self.assertEqual(v.filter_voice_trigger(turn)['text'],'open calculator');self.assertTrue(v.filter_voice_trigger(turn)['ignored'])
    def test_pending_approval_cannot_switch_profiles(self):
        with tempfile.TemporaryDirectory() as root:
            runtime=Runtime(root);runtime._voice.speaker_enabled=True
            runtime._voice.speaker.profiles={'alice':Mock(),'bob':Mock()}
            alice=runtime._store.voice_conversation('alice');bob=runtime._store.voice_conversation('bob')
            runtime._pending[alice]={'speaker_profile':'alice','steps':[]}
            result={'state':'matched','profile_id':'bob','name':'Bob'};runtime._voice.last_speaker=result
            self.assertEqual(runtime.voice_conversation(alice,result,'yes'),bob)
            result={'state':'matched','profile_id':'alice','name':'Alice'};runtime._voice.last_speaker=result
            self.assertEqual(runtime.voice_conversation(alice,result,'yes'),alice)
            runtime._voice.close()
    def test_wake_threshold_is_bounded(self):
        for x in (.75,.8,.9,.95):validate_options({'audio_wake_threshold':x})
        for x in (.1,1.0,'0.8',True,float('nan')):
            with self.assertRaises(ValueError):validate_options({'audio_wake_threshold':x})
