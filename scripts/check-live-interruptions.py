"""Interactive opt-in verification. Store only outcomes, never speech or profile IDs."""
import json
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop.runtime import Runtime

runtime=Runtime()
# The user chooses an enrolled profile for this isolated test only.
runtime._voice.speaker_enabled=True
runtime._voice.audio_options['audio_verified_interruptions']=True
root=tk.Tk()
root.title('Bob · Test hands-free interruptions')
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
def complete(stage,result,error):
    for button in buttons.winfo_children():button.configure(state='normal')
    picker.configure(state='readonly')
    if error:
        report[stage]={'passed':False,'error':'Audio check incomplete'}
    else:
        report[stage]={key:result[key] for key in ('passed','stopped','reason','seconds')}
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
        try:result=runtime.test_interruption(owner,stage)
        except Exception as error:root.after(0,complete,stage,None,str(error));return
        root.after(0,complete,stage,result,None)
    threading.Thread(target=run,daemon=True).start()
picker.bind('<<ComboboxSelected>>',lambda _:report.clear())
for stage,title in [('noise','1. Test room noise'),('voice','2. Test my voice')]:
    ttk.Button(buttons,text=title,command=lambda s=stage:start(s)).pack(side='left',padx=10)
label(textvariable=status,font=('Segoe UI',12))
label('No commands run. No audio or transcripts are saved.',font=('Segoe UI',10))
root.mainloop()
