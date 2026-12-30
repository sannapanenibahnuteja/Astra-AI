import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from desktop import browser
from desktop.communications import Communications
from desktop.instagram_web import direct_url
from desktop.message_providers import Gmail, address
from desktop.runtime import Runtime


class EdgeConversation(unittest.TestCase):
    def test_voice_navigation(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Runtime(folder)
            identity=runtime.new_conversation()
            runtime._store.context(identity,{'last_window':'Microsoft Edge','last_reference':'tabs'})
            for phrase,action,target in [
                ('What tabs do I have open?', 'edge_tabs',''),
                ('Go back to the second one','edge_select_tab','second'),
                ('Could you switch to my GitHub tab?', 'edge_select_tab','GitHub'),
                ('Show me the last tab','edge_select_tab','last'),
                ('I said close all you tube tabs','edge_close_tabs','youtube'),
                ('In Edge, make the page bigger','edge_shortcut','zoom in'),
                ('Bring back the tab I just closed','edge_shortcut','reopen tab')]:
                with self.subTest(phrase=phrase):
                    plan=runtime._commands.fast_local(phrase,identity)
                    self.assertEqual((plan['action'],plan['target']),(action,target))
            for phrase in ('Do not close YouTube','switch to my GitHub tab and delete it','never open that tab'):
                self.assertIsNone(runtime._commands.fast_local(phrase,identity))
            runtime._voice.close()

    def test_cross_window_and_stale_references(self):
        rows=[dict(handle=i,id=[i],title=f'Video {i} - YouTube') for i in (8,9)]
        context={}
        with self.assertRaisesRegex(ValueError,'Which tab'):
            browser.choose_tab(rows,'youtube',8,context)
        self.assertEqual(browser.choose_tab(rows[::-1],'second',8,context),rows[1])
        with self.assertRaises(ValueError): browser.choose_tab(rows[:1],'second',8,context)
        context['tab_reference']['time']=time.time()-301
        with self.assertRaises(ValueError): browser.choose_tab(rows,'second',8,context)


class Messages(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.mail=Communications(Path(self.temp.name))
        self.mail.accounts=Mock()
        self.mail.accounts.get.return_value={'name':'test@example.com','connection_id':'account'}
        self.job={'cancel':threading.Event(),'conversation':'chat'}
        self.item={'from':'Alex','reply_to':'alex@example.org','subject':'Agenda','id':'1','text':'Lunch'}
        self.gmail=patch('desktop.communications.Gmail').start().return_value
        self.addCleanup(patch.stopall)
        self.gmail.search.return_value=[self.item]
        self.gmail.read.return_value=self.item

    def ask(self,text,scope='owner'):
        return self.mail.handle(self.job,text,scope,{},None)

    def test_preview_once(self):
        with patch('desktop.communications.model',side_effect=[{'operation':'summarize'},'Lunch',{'operation':'reply','number':1,'body':'Great!'}]):
            self.assertIn('Lunch',self.ask('Summarize my unread emails'))
            self.assertIn('alex@example.org',self.ask('reply to the first'))
            self.gmail.post_message.assert_not_called()
            self.assertIsNone(self.ask('yes','someone'))
            self.assertIn('accepted',self.ask('yes'))
            self.assertIsNone(self.ask('yes'))
            self.gmail.post_message.assert_called_once()

    def test_changed_account(self):
        with patch('desktop.communications.model',return_value={'operation':'archive'}):
            self.ask('Archive the first Gmail email')
            self.mail.accounts.get.return_value={'connection_id':'changed'}
            self.assertIn('changed',self.ask('yes'))
            self.gmail.manage.assert_not_called()

    def test_cancel_and_unknown(self):
        self.assertIn('saved voice',self.ask('Summarize my emails',None))
        with patch('desktop.communications.model',return_value={'operation':'trash'}):
            self.ask('Trash that Gmail email')
            self.ask('cancel')
            self.assertIsNone(self.ask('yes'))
            self.gmail.manage.assert_not_called()

    def test_instagram(self):
        with patch('desktop.communications.InstagramWeb') as web,patch('desktop.communications.model',return_value={'operation':'reply','body':'Hello'}):
            web.return_value.read.return_value={'id':'42','url':'https://www.instagram.com/direct/t/42/','window':'Direct','visible_content':['Hi']}
            self.assertIn('Hello',self.ask('Reply on Instagram'))
            web.return_value.send.assert_not_called()
            self.ask('yes')
            web.return_value.send.assert_called_once_with('https://www.instagram.com/direct/t/42/','Hello')
        self.assertIsNone(direct_url('https://instagram.com.example.com/direct/t/42/'))
        self.assertIsNone(direct_url('https://example.org@instagram.com/direct/t/42/'))

    def test_gmail_transport(self):
        gmail=Gmail(self.mail.accounts,'owner','account')
        gmail.call=Mock(return_value={'id':'sent'})
        self.assertEqual(gmail.post_message(dict(recipient='a@example.com',subject='Project',body='Hi')),'sent')
        self.assertEqual(gmail.call.call_args.args[1],'messages/send')
        with self.assertRaises(ValueError):gmail.manage('1','archive')
        with self.assertRaises(ValueError):address('a@example.com,b@example.com')

class SpeechSafety(unittest.TestCase):
    def test_stream_conversation_only(self):
        import json
        from desktop.reply_stream import sentences,unique_fields
        prefix='{"intent":"conversation","actions":[],"reply":"'
        self.assertEqual(sentences(prefix+'Hello. How ar'),'Hello. ')
        self.assertEqual(sentences(prefix+'Hello. How are you?"}'),'Hello. ')
        self.assertEqual(sentences(prefix+'Opened Edge. More'),'')
        self.assertEqual(sentences(prefix.replace('conversation','action')+'Hello. More'),'')
        with self.assertRaises(ValueError):
            json.loads(prefix+'Hello.", "actions":[{}]}',object_pairs_hook=unique_fields)

    def test_short_phrase_fallback_is_stop_only(self):
        import numpy as np
        from desktop.voice import Voice
        from desktop.duplex_audio import CapturedTurn
        voice=Voice()
        voice.speaker_enabled=True
        voice.speaker=Mock()
        voice.speaker_focus='owner'
        voice.begin_response('turn')
        signal=np.ones(48000,dtype='float32')*.01
        for text,valid in [('Hey Bob, open Edge',False),('Bob, stop',False),('Hey Bob, please stop talking',True)]:
            turn=CapturedTurn(signal,signal,1,interruption_ready=True,stop_identity_audio=(signal,signal*0))
            with patch('desktop.voice_evidence.interruption_speech',return_value=True),patch.object(voice,'_match_speaker',side_effect=[
                    {'state':'unknown','similarity':.45},{'state':'matched','profile_id':'owner'}]),patch.object(voice,'_decode_interruption',return_value={
                    'text':text,'confidence':.99,'needs_review':False}):
                self.assertEqual(voice._authorize_interrupt(turn),valid)
                self.assertIsNone(turn.stop_identity_audio)
        voice.close()
