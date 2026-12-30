"""Native UI contract checks; integrations are simulated, no personal data used."""
import json
import time
import threading


def configure(runtime):
    state = {'calls': [], 'samples': 0, 'mobile': False, 'speak_error': False}

    def stub(name, function):
        def call(*args):
            state['calls'].append(name)
            return function(*args)
        setattr(runtime, name, call)

    bootstrap = runtime.bootstrap
    stub('bootstrap', lambda: dict(bootstrap(), apps=['Calculator', 'Notepad']))
    stub('ollama_status', lambda: {'online': True, 'ready': True, 'models': ['fixture'], 'message': 'Fixture ready'})
    def readiness():
        from desktop.readiness import report
        return report({}, lambda: {'online': True, 'ready': True}, lambda: True,
                      lambda: {'calibrated': True}, lambda: True)
    stub('setup_readiness', readiness)
    stub('transcription_models', lambda: [{'id':'small.en','label':'Small fixture','installed':True},{'id':'distil-large-v3','label':'Large fixture','installed':True}])
    stub('save_settings', lambda values: runtime._store.save_settings(values))
    appearance_update=runtime.appearance_update
    stub('appearance_update',appearance_update)
    for name in ('new_conversation', 'get_messages', 'delete_conversation', 'save_memory', 'delete_memory', 'profile_memories', 'memory_spaces', 'personality_options', 'personal_setup', 'automations_list', 'automation_save', 'automation_delete', 'day_plans', 'day_save', 'day_delete', 'day_result'):
        original = getattr(runtime, name)
        stub(name, original)
    for name in ('finance_snapshot','finance_toggle','finance_transaction','finance_delete','finance_budget','finance_holding','finance_currency'):
        stub(name,getattr(runtime,name))
    stub('start_chat', lambda *args: 'fixture-job')
    stub('poll_chat', lambda *args: {'text': 'Fixture reply.', 'done': True, 'voice_managed': True, 'error': ''})
    stub('copy_text', lambda text: state.update(copied_text=text) or True)
    stub('cancel_chat', lambda: True)
    enrollment_done = threading.Event()
    def stop_voice():
        state['enrollment_cancelled'] = True
        enrollment_done.set()
        return True
    stub('stop_voice', stop_voice)
    stub('finish_enrollment', lambda: enrollment_done.set() or True)
    stub('voice_session', lambda active: True)
    for name in ('conversation_status','reset_conversation_metrics','learning_status','clear_learned_commands','clear_semantic_index'):
        original=getattr(runtime,name)
        stub(name,original)
    stub('voice_status', lambda: {'phase': 'listening', 'wake': 'off', 'level': 0, 'error': '', 'aec': 'active', 'pending_audio': False, 'speaker':state.get('speaker',{'state':'disabled'}), 'voice_notice':state.get('voice_notice','')})
    stub('location_settings', lambda: True)
    stub('location_refresh', lambda: {'latitude':12,'longitude':77,'accuracy':100,'timestamp':time.time()})

    def listen(*args):
        time.sleep(.1)
        if 'listen_result' in state:return state.pop('listen_result')
        return {'text': '', 'confidence': 0, 'needs_review': False}
    stub('listen', listen)

    def speak(*args):
        if state['speak_error']:
            raise ValueError('Fixture speech output failed')
        return True
    stub('speak', speak)
    stub('read_aloud', speak)
    stub('day_read', speak)
    original_day_status = runtime.day_status
    stub('day_status', lambda: {**original_day_status(), 'model':'fixture'})
    original_day_calculate = runtime.day_calculate
    def day_calculate(day, traffic=True):
        value = original_day_calculate(day, False)
        if traffic:
            value['mode'] = 'local'
        return value
    stub('day_calculate', day_calculate)
    stub('voice_options', lambda: {'windows': [{'id': 'fixture', 'label': 'Fixture Windows voice'}], 'neural': [], 'azure_ready': False})
    stub('preview_voice', lambda *args: True)
    for name in ('open_data_folder', 'open_link'):
        stub(name, lambda *args: True)
    for name in ('phone_setup', 'neural_voice_setup', 'choose_project'):
        stub(name, lambda *args: str(runtime._store.root))

    def profile():
        enrolled = state['samples'] >= 3
        return {'samples': state['samples'], 'enrolled': enrolled, 'name': 'Fixture', 'active': 'fixture', 'profiles': [{'id': 'fixture', 'name': 'Fixture', 'personality': 'inherit'}] if enrolled else []}
    def enroll(*args):
        enrollment_done.clear()
        state['enrollment_cancelled'] = False
        if not enrollment_done.wait(15): raise RuntimeError('Fixture enrollment was not finished')
        if state['enrollment_cancelled']: return {'cancelled': True}
        state['samples'] += 1
        return profile()
    def forget(*args):
        state['samples'] = 0
        return profile()
    stub('microphone_status', lambda: {'name':'Fixture laptop microphone','calibrated':False,'gain':1})
    def calibrate(stage):
        time.sleep(.4)
        if stage == 'noise': return {'noise_ready':True,'name':'Fixture laptop microphone'}
        value={'device':'fixture','name':'Fixture laptop microphone','noise_rms':.0001,'speech_rms':.01,'gain':3.5}
        runtime._store.save_settings({'microphone_calibration':value})
        return {'profile':value}
    stub('calibrate_microphone', calibrate)
    stub('cancel_speaker_enrollment', profile)
    stub('speaker_status', profile)
    stub('enroll_speaker', enroll)
    stub('test_speaker', lambda: {'state': 'matched', 'name': 'Fixture', 'similarity': .9, 'threshold': .65})
    stub('personalize_speaker', lambda *args: profile())
    stub('forget_speaker', forget)

    def mobile():
        return {'enabled': state['mobile'], 'remote_ready': False, 'url': 'http://127.0.0.1:8787/#fixture'}
    def set_mobile(enabled):
        state['mobile'] = enabled
        return mobile()
    stub('mobile_status', mobile)
    stub('enable_mobile', lambda *args: set_mobile(True))
    stub('disable_mobile', lambda: set_mobile(False))
    return state


def verify(window, runtime, state):
    checks = []

    def wait(expression):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if window.evaluate_js(expression):
                return
            time.sleep(.04)
        raise AssertionError(expression)

    def click(label):
        wait(f"[...document.querySelectorAll('button')].some(b => (b.getAttribute('aria-label') === {json.dumps(label)} || b.textContent.trim() === {json.dumps(label)}) && !b.disabled)")
        window.evaluate_js(f"window.fixtureClick({json.dumps(label)})")

    def called(name, action):
        before = state['calls'].count(name)
        action()
        deadline = time.monotonic() + 8
        while state['calls'].count(name) == before and time.monotonic() < deadline:
            time.sleep(.04)
        assert state['calls'].count(name) > before, name
        checks.append(name)

    def saved_focus(value):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if runtime._store.settings()['speaker_focus']==value: return
            time.sleep(.04)
        raise AssertionError('Focused listening preference was not saved: '+value)

    def saved_setting(key,value):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if runtime._store.settings().get(key)==value:return
            time.sleep(.04)
        raise AssertionError('Setting was not saved: '+key)

    try:
        wait("!!window.bobVoiceReady && !!document.querySelector('.welcome')")
        wait("document.querySelector('.particle-canvas')?.width > 0")
        wait("(()=>{const c=document.querySelector('.particle-canvas'),d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<d.length;i+=4)if(d[i]+d[i+1]+d[i+2]>40)n++;return n>500})()")
        checks.append('particle-orb-rendered')
        window.evaluate_js("""
          Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{writeText:async text=>{window.fixtureClipboard=text;}}});
          window.fixtureClick = label => {
            const buttons = [...document.querySelectorAll('button')];
            const button = buttons.find(b => b.getAttribute('aria-label') === label || b.textContent.trim() === label);
            if (!button || button.disabled) throw Error('Unavailable control: '+label);
            button.click();
          };
          window.fixtureInput = (label, value) => {
            const target = [...document.querySelectorAll('label')].find(l=>l.textContent.startsWith(label))?.querySelector('input,select,textarea') || document.querySelector(`[aria-label="${label}"]`);
            if (!target) throw Error('Missing input: '+label);
            const prototype = target.tagName === 'SELECT' ? HTMLSelectElement.prototype : target.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
            Object.getOwnPropertyDescriptor(prototype,'value').set.call(target,value);
            target.dispatchEvent(new Event('input',{bubbles:true}));
            target.dispatchEvent(new Event('change',{bubbles:true}));
          };
        """)
        click('Customize appearance')
        wait("document.querySelector('.appearance-panel')?.open")
        assert window.evaluate_js("getComputedStyle(document.querySelector('.insight-panel')).display==='none'")
        changes={'Navigation':('compact','sidebar'),'Conversation width':('wide','chat_width'),'Spacing':('roomy','density'),
                 'Messages':('bubbles','message_style'),'Message box':('compact','composer'),'Text size':('large','font_size'),
                 'Typeface':('mono','font_family'),'Corners':('square','corners'),'Orb size':('large','orb_size'),
                 'Orb palette':('accent','orb_color'),'Orb movement':('lively','orb_speed'),'Interaction motion':('off','motion'),
                 'Background':('midnight','background'),'Sidebar surface':('graphite','sidebar_color'),'Message box surface':('black','composer_color')}
        for label,(value,key) in changes.items():
            called('appearance_update',lambda label=label,value=value:window.evaluate_js(f"window.fixtureInput({json.dumps(label)},{json.dumps(value)})"))
            wait("!document.querySelector('.appearance-panel select').disabled")
            assert runtime._store.settings()['appearance'][key]==value,label
        called('appearance_update',lambda: click('Accent mint'))
        wait("!document.querySelector('.appearance-panel select').disabled")
        assert window.evaluate_js("getComputedStyle(document.querySelector('.bob-app')).getPropertyValue('--accent').trim()==='#8de5c4'")
        for label,key in (('Assistant details','details'),('Starter suggestions','suggestions'),('Status labels','status'),('Show the orb','orb_visible')):
            before=runtime._store.settings()['appearance'][key]
            called('appearance_update',lambda label=label:window.evaluate_js("[...document.querySelectorAll('.appearance-panel label')].find(l=>l.textContent.startsWith("+json.dumps(label)+")).querySelector('input').click()"))
            wait("!document.querySelector('.appearance-panel select').disabled")
            assert runtime._store.settings()['appearance'][key] is not before
        called('appearance_update',lambda: click('Reset appearance'))
        wait("!document.querySelector('.appearance-panel select').disabled")
        from desktop.appearance import DEFAULTS
        assert runtime._store.settings()['appearance']==DEFAULTS
        called('appearance_update',lambda:window.evaluate_js("[...document.querySelectorAll('.appearance-panel label')].find(l=>l.textContent.startsWith('Starter suggestions')).querySelector('input').click()"))
        wait("!document.querySelector('.appearance-panel select').disabled")
        click('Close appearance')
        wait("!document.querySelector('.appearance-panel')")
        # Restore optional surfaces only in this isolated fixture to exercise
        # their existing controls; the real default remains uncluttered.
        called('appearance_update',lambda: click('Toggle assistant details'))
        wait("document.querySelector('.bob-app').dataset.details==='true'")
        checks.append('appearance-all-fields-save-reset-and-restore')
        assert runtime._store.settings()['finance_enabled'] is False
        assert not window.evaluate_js("!!document.querySelector('.finance-widget')")
        checks.append('finance-off-default')
        click('Finance')
        wait("!!document.querySelector('.finance-off')")
        called('finance_toggle',lambda: click('Enable Finance widget'))
        wait("!!document.querySelector('.finance-currency select')")
        called('finance_currency',lambda: window.evaluate_js("window.fixtureInput('Ledger currency','USD')"))
        wait("document.querySelector('.finance-currency select').value==='USD'")
        window.evaluate_js("window.fixtureInput('Monthly spending budget','1000')")
        called('finance_budget',lambda: click('Save budget'))
        wait("!document.querySelector('.finance-page .primary-button').disabled")
        assert runtime.finance_snapshot()['budget']==100000
        window.evaluate_js("window.fixtureInput('Transaction amount','25.50');window.fixtureInput('Transaction description','Fixture coffee');window.fixtureInput('Transaction category','Food')")
        called('finance_transaction',lambda: click('Add transaction'))
        wait("document.querySelector('.finance-table')?.textContent.includes('Fixture coffee')")
        assert runtime.finance_snapshot()['expense']==2550
        checks.append('finance-budget-and-exact-ledger')
        window.evaluate_js("window.fixtureInput('Planned purchase amount','50')")
        click('Check purchase')
        wait("document.querySelector('.finance-purchase')?.textContent.includes('924.50')")
        assert runtime.finance_snapshot()['transaction_count']==1
        checks.append('finance-purchase-preview-no-write')
        click('Edit transaction Fixture coffee')
        window.evaluate_js("window.fixtureInput('Transaction amount','30')")
        called('finance_transaction',lambda: click('Update transaction'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='Add transaction')")
        assert runtime.finance_snapshot()['expense']==3000
        checks.append('finance-edit-transaction')
        click('Portfolio')
        window.evaluate_js("window.fixtureInput('Holding name','Fixture fund');window.fixtureInput('Holding units','2.5');window.fixtureInput('Average cost per unit','100');window.fixtureInput('Manual price per unit','110')")
        called('finance_holding',lambda: click('Add holding'))
        wait("document.querySelector('.finance-table')?.textContent.includes('Fixture fund')")
        assert runtime.finance_snapshot()['portfolio']['gain']==2500
        click('Edit holding Fixture fund')
        window.evaluate_js("window.fixtureInput('Manual price per unit','120')")
        called('finance_holding',lambda: click('Update holding'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='Add holding')")
        assert runtime.finance_snapshot()['portfolio']['gain']==5000
        checks.append('finance-manual-portfolio-edit')
        click('Assistant')
        wait("!!document.querySelector('.finance-widget')")
        click('Open Finance widget')
        wait("!!document.querySelector('.finance-page')")
        checks.append('finance-widget-opens-panel')
        called('finance_toggle',lambda: window.evaluate_js("document.querySelector('.finance-switch input').click()"))
        wait("!!document.querySelector('.finance-off')")
        assert runtime.finance_snapshot()=={'enabled':False}
        click('Assistant')
        wait("!document.querySelector('.finance-widget')")
        click('Finance');click('Enable Finance widget')
        wait("!!document.querySelector('.finance-currency select')")
        assert runtime.finance_snapshot()['expense']==3000
        assert runtime.finance_snapshot()['portfolio']['gain']==5000
        checks.append('finance-toggle-preserves-data')
        click('Delete transaction Fixture coffee');click('Keep record')
        assert runtime.finance_snapshot()['transaction_count']==1
        click('Delete transaction Fixture coffee')
        called('finance_delete',lambda: click('Remove finance record'))
        wait("!document.querySelector('.finance-remove')")
        assert runtime.finance_snapshot()['transaction_count']==0
        click('Portfolio');click('Delete holding Fixture fund')
        called('finance_delete',lambda: click('Remove finance record'))
        wait("!document.querySelector('.finance-remove')")
        assert runtime.finance_snapshot()['portfolio']['value']==0
        checks.append('finance-confirm-record-deletion')
        called('finance_toggle',lambda: window.evaluate_js("document.querySelector('.finance-switch input').click()"))
        click('Assistant')
        called('setup_readiness', lambda: click('Get started'))
        wait("document.querySelector('.welcome-health')?.textContent.includes('4 of 4')")
        checks.append('setup-ready-summary')
        called('setup_readiness', lambda: click('Check again'))
        called('copy_text', lambda: click('Copy setup summary'))
        assert json.loads(state['copied_text'])['application'] == 'Bob'
        assert 'Fixture home' not in state['copied_text']
        checks.append('setup-redacted-copy')
        click('Open settings')
        wait("!!document.querySelector('.settings-page')")
        checks.append('setup-settings-recovery')
        for label, command in (('Your first action', 'Open calculator'),
                               ('A useful memory', 'Remember that I prefer concise explanations'),
                               ('A little less effort', 'Open YouTube'),
                               ('Think together', 'Help me plan a focused morning')):
            click('Get started')
            before = state['calls'].count('start_chat')
            click('Try ' + label)
            wait(f"document.querySelector('.composer textarea')?.value === {json.dumps(command)}")
            assert state['calls'].count('start_chat') == before
            checks.append('setup-prepare-only:' + label)
        for label in ('Memory', 'Capabilities', 'Settings', 'Assistant'):
            click(label)
            wait(f"document.querySelector('.topbar').textContent.includes({json.dumps(label)})")
            checks.append('navigation:' + label)
        for index, expected in enumerate(('Open calculator', 'Remember that my favorite color is blue', 'Search the web for space discoveries', 'Help me plan a productive morning')):
            window.evaluate_js(f"document.querySelectorAll('.suggestion-grid button')[{index}].click()")
            wait(f"document.querySelector('.composer textarea').value === {json.dumps(expected)}")
            checks.append('starter-card:' + str(index + 1))
        window.evaluate_js("document.querySelector('.suggestion-grid button').click()")
        wait("document.querySelector('.composer textarea').value === 'Open calculator'")
        
        called('start_chat', lambda: click('Send message'))
        wait("document.querySelector('.message.assistant')?.textContent.includes('Fixture reply.')")
        called('read_aloud', lambda: click('Read aloud'))
        called('copy_text', lambda: click('Copy reply'))
        assert state.get('copied_text') == 'Fixture reply.'
        checks.append('copy-reply')
        state['speak_error'] = True
        wait("!document.querySelector('.read-response').disabled")
        called('read_aloud', lambda: click('Read aloud'))
        wait("document.querySelector('.notice')?.textContent.includes('Fixture speech output failed') && !document.querySelector('.read-response').disabled")
        checks.append('read-aloud-error-recovery')
        state['speak_error'] = False
        click('Dismiss notification')
        called('new_conversation', lambda: click('New conversation'))
        wait("!!document.querySelector('.welcome')")
        wait("document.querySelectorAll('.delete-chat').length > 0")
        called('delete_conversation', lambda: window.evaluate_js("document.querySelector('.delete-chat').click()"))
        called('listen', lambda: click('Speak one command'))
        wait("document.querySelector('.voice-status').textContent.includes('Listening') || document.querySelector('.voice-status').textContent.includes('Ready for')")
        click('Start voice conversation')
        wait("document.querySelector('.voice-session-button').textContent.includes('End voice')")
        checks.append('upgrade-single-capture-to-hands-free')
        called('stop_voice', lambda: click('End voice conversation'))
        wait("document.querySelector('.voice-session-button').textContent.trim() === 'Voice'")
        chats_before=state['calls'].count('start_chat')
        click('Start voice conversation')
        wait("document.querySelector('.voice-session-button').textContent.includes('End voice')")
        checks.append('rapid-voice-restart-awaits-cancelled-capture')
        state['listen_result']={'text':'','confidence':0,'needs_review':False,'capture_status':'no_words',
            'message':'Speech was captured, but Bob could not decode the words. Please repeat your request; nothing was executed.'}
        wait("document.body.textContent.includes('nothing was executed.')")
        assert state['calls'].count('start_chat')==chats_before,'Empty speech must not dispatch a chat or action'
        checks.append('empty-capture-visible-recovery-no-action')
        called('stop_voice',lambda:click('End voice conversation'))
        wait("document.querySelector('.voice-session-button').textContent.trim() === 'Voice'")
        click('Memory')
        wait("!!document.querySelector('.memory-form')")
        window.evaluate_js("window.fixtureInput('Memory name','fixture-fact');window.fixtureInput('The detail to remember','test only')")
        called('save_memory', lambda: click('Save memory'))
        wait("!!document.querySelector('[aria-label=\"Forget fixture-fact\"]')")
        click('Edit fixture-fact')
        wait("document.querySelector('.memory-form input').value === 'fixture-fact'")
        window.evaluate_js("window.fixtureInput('The detail to remember','updated fixture')")
        called('save_memory', lambda: click('Save memory'))
        wait("document.querySelector('.memory-grid').textContent.includes('updated fixture')")
        checks.append('edit-memory')
        called('delete_memory', lambda: click('Forget fixture-fact'))
        click('Capabilities')
        window.evaluate_js("window.fixtureInput('Filter applications','CALC')")
        wait("document.querySelectorAll('.app-chips button').length === 1")
        called('start_chat', lambda: click('Calculator'))
        checks.append('case-insensitive-app-filter')
        click('Open settings')
        wait("!!document.querySelector('.settings-page')")
        called('ollama_status', lambda: click('Refresh'))
        called('open_link', lambda: click('Get Ollama for Windows'))
        called('read_aloud', lambda: click('Test voice output'))
        called('preview_voice', lambda: click('Listen to this voice'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='Listen to this voice' && !b.disabled)")
        called('voice_options', lambda: click('Refresh voices'))
        called('neural_voice_setup', lambda: click('Set up neural voice'))
        click('Reset traits to this personality')
        called('choose_project', lambda: click('Browse for a folder'))
        wait("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Project folder')).querySelector('input').value === "+json.dumps(str(runtime._store.root)))
        window.evaluate_js("window.fixtureInput('Conversation mode','fast')")
        wait("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Conversation mode')).querySelector('select').value === 'fast'")
        called('save_settings', lambda: click('Save settings'))
        wait("document.querySelector('.notice')?.textContent.includes('Settings saved')")
        assert runtime._store.settings()['conversation_mode'] == 'fast', 'Fast conversation mode did not persist'
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
        window.evaluate_js("window.fixtureInput('Noise suppression','2');window.fixtureInput('Action autonomy','2')")
        called('save_settings',lambda: click('Save settings'))
        wait("document.querySelector('.notice')?.textContent.includes('Settings saved')")
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
        assert runtime._store.settings()['audio_noise_level']==2, 'Noise suppression did not save'
        assert runtime._store.settings()['autonomy_level']==2, 'Autonomy did not save'
        checks.append('audio-suppression-autonomy-settings')
        for room_mode in ('quiet','balanced'):
            window.evaluate_js(f"window.fixtureInput('Room listening mode',{json.dumps(room_mode)})")
            called('save_settings',lambda: click('Save settings'))
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
            assert runtime._store.settings()['audio_room_mode']==room_mode
            checks.append('room-listening-mode:'+room_mode)
        for model in ('distil-large-v3','small.en'):
            window.evaluate_js(f"window.fixtureInput('Speech recognition model',{json.dumps(model)})")
            called('save_settings',lambda: click('Save settings'))
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
            assert runtime._store.settings()['transcription_model']==model
            checks.append('transcription-model-setting:'+model)
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
        window.evaluate_js("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Allow verified voice interruptions')).querySelector('input').click()")
        wait("![...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Allow verified voice interruptions')).querySelector('input').checked")
        called('save_settings',lambda: click('Save settings'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
        assert runtime._store.settings()['audio_verified_interruptions'] is False
        window.evaluate_js("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Allow verified voice interruptions')).querySelector('input').click()")
        wait("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Allow verified voice interruptions')).querySelector('input').checked")
        called('save_settings',lambda: click('Save settings'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
        assert runtime._store.settings()['audio_verified_interruptions'] is True
        checks.append('verified-interruption-policy-toggle')
        for expected in (False,True):
            window.evaluate_js("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Require Hey Bob for each request')).querySelector('input').click()")
            wait("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Require Hey Bob for each request')).querySelector('input').checked === "+str(expected).lower())
            called('save_settings',lambda: click('Save settings'))
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
            assert runtime._store.settings()['audio_wake_phrase_only'] is expected
        checks.append('wake-phrase-policy-toggle')
        for setting,label in (('web_enabled','Internet research'),('command_learning','Learn common voice requests'),('semantic_memory','Neural memory retrieval'),('voice_expression','Expressive voice replies')):
            for expected in (True,False):
                window.evaluate_js(f"const field=[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith({json.dumps(label)})).querySelector('input');if(field.checked!=={str(expected).lower()})field.click()")
                called('save_settings',lambda: click('Save settings'))
                wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
                assert runtime._store.settings()[setting] is expected
            checks.append('conversation-feature-toggle:'+setting)
        for tone in ('calm','bright','auto'):
            window.evaluate_js(f"window.fixtureInput('Voice expression',{json.dumps(tone)})")
            called('save_settings',lambda: click('Save settings'))
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Save settings' && !b.disabled)")
            assert runtime._store.settings()['voice_tone']==tone
            checks.append('voice-expression:'+tone)
        window.evaluate_js("[...document.querySelectorAll('summary')].find(s=>s.textContent.startsWith('Learned commands')).click()")
        called('clear_learned_commands',lambda: click('Clear learned commands'))
        called('clear_semantic_index',lambda: click('Clear neural memory index'))
        checks.append('clear-learning-and-memory-index-controls')
        called('reset_conversation_metrics',lambda: click('Reset session diagnostics'))
        click('Forget learned speaking pauses')
        window.evaluate_js("window.fixtureInput('Conversation mode','public')")
        called('save_settings',lambda: click('Save settings'))
        wait("document.querySelector('.notice')?.textContent.includes('Settings saved')")
        saved_setting('conversation_mode','public')
        checks.append('public-mode-save')
        window.evaluate_js("window.fixtureInput('Conversation mode','fast');window.fixtureInput('Action autonomy','3')")
        called('save_settings',lambda: click('Save settings'))
        called('open_data_folder', lambda: click('Open data folder'))
        called('enable_mobile', lambda: click('Enable mobile access'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='Create a new pairing link')")
        called('enable_mobile', lambda: click('Create a new pairing link'))
        called('disable_mobile', lambda: click('Disable & revoke links'))
        called('phone_setup', lambda: click('Create calling configuration'))
        called('neural_voice_setup', lambda: click('Create neural voice configuration'))
        called('calibrate_microphone', lambda: click('Measure room noise'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Record my normal voice' && !b.disabled)")
        called('calibrate_microphone', lambda: click('Record my normal voice'))
        wait("document.querySelector('.settings-page').textContent.includes('calibrated · 3.5')")
        assert runtime._store.settings()['microphone_calibration']['gain'] == 3.5
        checks.append('microphone-calibration-saved')
        window.evaluate_js("window.fixtureInput('Your name','Fixture')")
        called('enroll_speaker', lambda: click('Record sample'))
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Cancel recording' && !b.disabled)")
        called('stop_voice', lambda: click('Cancel recording'))
        wait("document.querySelector('.notice')?.textContent.includes('Recording cancelled')")
        assert state['samples'] == 0
        checks.append('cancel-enrollment-preserves-samples')
        for _ in range(3):
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Record sample' && !b.disabled)")
            called('enroll_speaker', lambda: click('Record sample'))
            wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Finish sample' && !b.disabled)")
            called('finish_enrollment', lambda: click('Finish sample'))
        checks.append('finish-enrollment-control')
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Test voice match')")
        click('Re-record Fixture')
        wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='Cancel re-recording')")
        called('cancel_speaker_enrollment', lambda: click('Cancel re-recording'))
        checks.append('re-record-cancel-preserves-profile')
        window.evaluate_js("window.fixtureInput('Focused listening','fixture')")
        called('save_settings',lambda: click('Save settings'))
        saved_focus('fixture')
        window.evaluate_js("window.fixtureInput('Focused listening','*')")
        called('save_settings',lambda: click('Save settings'))
        saved_focus('*')
        checks.append('saved-voices-only-setting')
        called('test_speaker', lambda: click('Test voice match'))
        wait("document.querySelector('.settings-page').textContent.includes('Recognized as Fixture')")
        click('Add another person')
        wait("[...document.querySelectorAll('label')].some(l=>l.textContent==='Your name')")
        called('personalize_speaker', lambda: window.evaluate_js("window.fixtureInput('Active: Fixture','friend')"))
        called('forget_speaker', lambda: click("Delete Fixture's voice"))
        called('forget_speaker', lambda: click('Delete voice profile / restart enrollment'))
        for label, field in [('Manage Ollama connection', 'Ollama address'), ('Manage local resources', 'Unload model after idle'), ('Open local resource settings', 'Unload model after idle'), ('Manage voice profiles', 'Recognize my voice')]:
            click(label)
            wait(f"document.activeElement?.closest('label')?.textContent.startsWith({json.dumps(field)})")
            checks.append('shortcut:' + label)
        called('new_conversation', lambda: click('New conversation'))
        wait("!!document.querySelector('.welcome')")
        called('listen', lambda: click('Talk to Bob'))
        wait("document.querySelector('.voice-session-button').textContent.includes('End voice')")
        called('stop_voice', lambda: click('End voice from Bob core'))
        wait("document.querySelector('.voice-session-button').textContent.trim()==='Voice'")
        for label, field in [('Choose AI model', 'Model'), ('Configure engine', 'Ollama address'), ('Configure model', 'Model'), ('Configure voice', 'Bob’s voice')]:
            click('Go to assistant')
            wait("!!document.querySelector('.composer')")
            click(label)
            wait(f"document.activeElement?.closest('label')?.textContent.startsWith({json.dumps(field)})")
            checks.append('shortcut:' + label)
        for label in ('Manage saved memory', 'Open memory from status'):
            click('Go to assistant')
            wait("!!document.querySelector('.composer')")
            click(label)
            wait("!!document.querySelector('.memory-form')")
            checks.append('shortcut:' + label)
        for title in ('Applications & folders', 'Search & explore', 'Sound & system', 'Connections & settings', 'Files, with context', 'Music & video', 'Microsoft Edge', 'Memory & notes'):
            click('Capabilities')
            wait("!!document.querySelector('.capability-grid')")
            before = state['calls'].count('start_chat')
            click('Try ' + title)
            wait("!!document.querySelector('.composer textarea') && document.querySelector('.composer textarea').value.length>0")
            assert state['calls'].count('start_chat') == before, 'Example executed without review'
            checks.append('capability-example:' + title)
        assert window.evaluate_js("getComputedStyle(document.querySelector('.bob-app')).backgroundColor === 'rgb(0, 0, 0)'")
        checks.append('plain-black-background')
        click('Settings')
        click('Personal setup')
        wait("!!document.querySelector('.personal-setup')")
        window.evaluate_js("window.fixtureInput('preferred name', 'Fixture person')")
        click('Continue')
        for _ in range(3): click('Skip question')
        called('personal_setup', lambda: click('Save selected memories'))
        wait("!document.querySelector('.personal-setup')")
        assert runtime._store.memories()[0]['value'] == 'Fixture person'
        checks.append('onboarding-selected-fact-only')
        click('Personal setup')
        called('personal_setup', lambda: click('Skip setup'))
        wait("!document.querySelector('.personal-setup')")
        click('Automations')
        wait("!!document.querySelector('.routine-builder')")
        click('Use focus template')
        click('Add step')
        click('Remove step 3')
        called('automation_save', lambda: click('Save routine'))
        wait("!!document.querySelector('.routine-card')")
        click('Edit Focus time')
        window.evaluate_js("window.fixtureInput('Daily time', '09:00')")
        called('automation_save', lambda: click('Save routine'))
        called('automations_list', lambda: click('Refresh results'))
        checks.append('routine-daily-edit')
        called('automation_save',lambda: click('Pause routine Focus time'))
        wait("document.querySelector('.routine-card').textContent.includes('daily time will not trigger')")
        assert runtime._automations.rows()[0]['enabled'] is False
        checks.append('paused-routine-warning')
        called('automation_save',lambda: click('Enable routine Focus time'))
        wait("[...document.querySelectorAll('button')].some(b=>b.getAttribute('aria-label')==='Pause routine Focus time')")
        assert runtime._automations.rows()[0]['enabled'] is True
        checks.append('enable-scheduled-routine')
        called('start_chat', lambda: click('Run Focus time'))
        wait("!!document.querySelector('.message.assistant')")
        click('Automations')
        wait("!!document.querySelector('.routine-card')")
        called('automation_delete', lambda: click('Delete routine Focus time'))
        wait("!document.querySelector('.routine-card')")
        checks.append('routine-delete')
        click('Day planner')
        wait("!!document.querySelector('.day-stop') || [...document.querySelectorAll('button')].some(b=>b.textContent==='Add stop')")
        from desktop.day_planner import day_date
        called('location_settings',lambda: click('Windows location permissions'))
        window.evaluate_js("[...document.querySelectorAll('label')].find(l=>l.textContent.startsWith('Allow current PC location')).querySelector('input').click()")
        called('location_refresh',lambda: click('Refresh current location'))
        wait("document.body.textContent.includes('accuracy about 100')")
        checks.append('location-enable-refresh')
        tomorrow = day_date('tomorrow')
        window.evaluate_js(f"window.fixtureInput('Plan date', {json.dumps(tomorrow)}); window.fixtureInput('Day start','08:00'); window.fixtureInput('Starting place or address','Fixture home, City')")
        click('Add stop')
        window.evaluate_js("window.fixtureInput('Stop 1 name','Fixture meeting'); window.fixtureInput('Stop 1 address','Fixture office, City'); window.fixtureInput('Stop 1 appointment','09:00')")
        click('Add stop')
        window.evaluate_js("window.fixtureInput('Stop 2 name','Fixture shop'); window.fixtureInput('Stop 2 address','Fixture shop, City'); window.fixtureInput('Stop 2 appointment','11:00')")
        click('Move stop 2 earlier')
        click('Order appointments by time')
        click('Remove stop 2')
        checks.append('day-stop-add-reorder-remove')
        called('day_save', lambda: click('Save day plan'))
        called('day_calculate', lambda: click('Use manual travel estimates'))
        wait("!!document.querySelector('.day-leg') && document.querySelector('.traffic-detail').textContent.includes('manually entered')")
        checks.append('day-manual-timeline')
        called('day_calculate', lambda: click('Plan with local AI'))
        wait("!!document.querySelector('.maps-attribution')")
        called('day_read', lambda: click('Read day briefing'))
        called('open_link', lambda: click('Open driving route in Google Maps ↗'))
        called('day_status', lambda: click('Refresh local model'))
        called('day_delete', lambda: click('Delete saved day'))
        wait("!document.querySelector('.day-leg')")
        click('New day')
        checks.append('day-new-delete')
        runtime._store.save_settings({'speaker_enabled':True})
        state['speaker']={'state':'matched','name':'Fixture User','profile_id':'fixture'}
        click('New conversation')
        wait("document.querySelector('.user-avatar').textContent==='FU' && document.querySelector('.sidebar-footer').textContent.includes('Fixture User')")
        checks.append('recognized-speaker-avatar')
        state['speaker']={'state':'uncertain'}
        wait("document.querySelector('.user-avatar').textContent==='?' && !document.querySelector('.sidebar-footer').textContent.includes('Fixture User')")
        checks.append('uncertain-speaker-neutral-avatar')
        state['voice_notice']='Speech captured, but the saved-voice filter could not match it.'
        wait("document.querySelector('.voice-hint').textContent.includes('saved-voice filter')")
        checks.append('voice-filter-rejection-visible')
        result = {'passed': True, 'checks': checks, 'count': len(checks), 'scope': 'Isolated UI contracts; voice, app, local LLM estimates, links, picker and phone integrations are simulated.'}
    except Exception as error:
        result = {'passed': False, 'checks': checks, 'error': str(error)}
    (runtime._store.root / 'ui-controls-test.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
