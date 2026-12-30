"""Interactive opt-in verification. Store only outcomes, never speech or profile IDs."""
import json
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop.runtime import Runtime
from desktop.voice import Voice
from desktop.interruption import reply_stop_control
from desktop.voice_triggers import split_wake
from unittest.mock import patch


class DiagnosticVoice(Voice):
    """Collect bounded numeric evidence only in this opt-in test process."""
    def __init__(self, stats):
        super().__init__()
        self.stats=stats
        self.match_rows=[]

    def _match_speaker(self, audio, rate, target=None):
        result=super()._match_speaker(audio,rate,target)
        row={k:result[k] for k in ('similarity','threshold','speech_seconds') if k in result}
        row['matched']=result.get('state')=='matched'
        self.match_rows.append(row)
        return result

    def _decode_interruption(self,turn,partial):
        result=super()._decode_interruption(turn,partial)
        if result:
            text=result.get('text','')
            self.stats['decoded_stop']=bool(split_wake(text)[0] and reply_stop_control(text))
            self.stats['review']=bool(result.get('needs_review',True))
        return result

    def close(self):
        engine=self._duplex
        if engine:
            self.stats.update(frames=engine.dsp_frames,signal=engine.input_signal_frames,
                              glitches=engine.stream_glitches,turns=engine.turn_serial,
                              pending=engine.pending_verifications)
        self.stats['matches']=self.match_rows[-8:]
        super().close()

runtime=Runtime()
# The user chooses an enrolled profile for this isolated test only.
runtime._voice.speaker_enabled=True
runtime._voice.audio_options['audio_verified_interruptions']=True
root=tk.Tk()
root.title('Bob · Voice and playback diagnostic')
root.geometry('730x420')
root.configure(bg='#101217')
root.attributes('-topmost',True)
people=runtime.speaker_status()['profiles']
status=tk.StringVar(value='Select your profile. Voice matching is on for this test only. Wait for playback.' if people else 'No saved voice. Enroll in Bob → Settings → Recognize my voice.')
report={}
def label(text=None,**kw):
    tk.Label(root,text=text,wraplength=675,bg='#101217',fg='#e8ecff',**kw).pack(pady=10)

label('Can Bob hear you over his own voice?',font=('Segoe UI',19))
label('End other voice sessions first. The microphone runs only during each sample.\n1. Tap the table and cough while the first sample plays.\n2. During the next sample say “Hey Bob, please stop talking.”',font=('Segoe UI',12))
picker=ttk.Combobox(root,values=[row['name'] for row in people],state='readonly',width=36)
picker.pack()
if people:picker.current(0)
buttons=tk.Frame(root,bg='#101217')
buttons.pack(pady=16)
def complete(stage,result,error,stats):
    for button in buttons.winfo_children():button.configure(state='normal')
    picker.configure(state='readonly')
    if error:
        report[stage]={'passed':False,'error':stats.pop('failure','Audio check incomplete')}
    else:
        report[stage]={key:result[key] for key in ('passed','stopped','reason','seconds')}
    report[stage]['diagnostic']=stats
    output=Path(__file__).resolve().parents[1]/'.cache/current-upgrade/live-results.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report),encoding='utf-8')
    if error:status.set(error);return
    if all(report.get(key,{}).get('passed') for key in ('noise','voice')):
        hint='Both tests passed. You can close this window.'
    elif result['passed']:
        hint='Now click Test my voice.' if stage=='noise' else 'Now click Test room noise.'
    else:
        hint=result['reason'] or 'No verified speech detected.'
    status.set(' · '.join(k.title()+(' passed' if v['passed'] else ' failed') for k,v in report.items())+'\n'+hint)
def start(stage):
    if not people:return
    report.pop(stage,None)
    owner=people[picker.current()]['id']
    picker.configure(state='disabled')
    for button in buttons.winfo_children():button.configure(state='disabled')
    status.set('Preparing the local models. Wait for Bob to start talking…')
    def run():
        stats={}
        try:
            with patch('desktop.live_check.Voice',lambda:DiagnosticVoice(stats)):
                result=runtime.test_interruption(owner,stage)
        except Exception as error:
            stats['failure']=type(error).__name__
            root.after(0,complete,stage,None,str(error),stats)
            return
        root.after(0,complete,stage,result,None,stats)
    threading.Thread(target=run,daemon=True).start()
picker.bind('<<ComboboxSelected>>',lambda _:report.clear())
for stage,title in [('noise','1. Test room noise'),('voice','2. Test my voice')]:
    ttk.Button(buttons,text=title,command=lambda s=stage:start(s)).pack(side='left',padx=10)
label(textvariable=status,font=('Segoe UI',12))
label('Only results, match scores and signal statistics are saved. No commands run.',font=('Segoe UI',10))
root.mainloop()
