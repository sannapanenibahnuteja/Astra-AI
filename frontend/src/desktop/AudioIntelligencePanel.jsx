import { useEffect, useState } from 'react';
import SpeechModelPanel from './SpeechModelPanel';
import LearningPanel from './LearningPanel';

export default function AudioIntelligencePanel({ draft, setDraft, invoke }) {
  const [status, setStatus] = useState(null);
  const [voice, setVoice] = useState(null);
  useEffect(() => {
    let alive = true;
    const refresh = async () => {
      const [policy, audio] = await Promise.all([invoke('conversation_status'), invoke('voice_status')]);
      if (alive) { setStatus(policy); setVoice(audio); }
    };
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => { alive = false; clearInterval(timer); };
  }, [invoke]);
  const toggle = (key, label, help, fallback = true) => <div key={key}>
    <label className="toggle-row">{label}<input type="checkbox" checked={draft[key] ?? fallback} onChange={e => { const checked = e.target.checked; setDraft(current => ({ ...current, [key]: checked })); }} /></label>
    <p className="field-help">{help}</p>
  </div>;
  return <section className="glass-card settings-section" aria-label="Conversational audio">
    <div className="settings-title"><div><h2>Conversational audio</h2><p>Local processing, natural turns, visible diagnostics.</p></div></div>
    <SpeechModelPanel draft={draft} setDraft={setDraft} invoke={invoke} />
    <LearningPanel draft={draft} setDraft={setDraft} invoke={invoke} />
    <label>Room listening mode<select value={draft.audio_room_mode || 'balanced'} onChange={e => setDraft(current => ({ ...current, audio_room_mode: e.target.value }))}>
      <option value="balanced">Balanced · mixed environments</option><option value="quiet">Quiet room · softer, more relaxed speech</option>
    </select></label>
    <p className="field-help">Listening adapts automatically: sustained quiet relaxes speech capture; rising room noise restores stricter detection. Quiet room adapts after one second of measured quiet, Balanced after two. Playback and nearby speech cannot establish quiet. Saved-voice matching, deliberate wake phrases and transcript checks still filter background voices and unintended requests. End the conversation before saving a different mode.</p>
    {draft.audio_wake_phrase_only === false && toggle('audio_hands_free_followups', 'Hands-free follow-ups', 'Optional open conversation mode. Nearby speech can be mistaken for requests. Bob returns to standby after 20 seconds without a request.', false)}
    {toggle('audio_wake_phrase_only', 'Require Hey Bob for each request', 'Recommended. Returns to standby after a request; a fresh wake phrase starts the next one. Verified interruptions remain available. This overrides hands-free follow-ups.')}
    {toggle('audio_background_ducking', 'Lower background app volume while listening', 'Lowers active playback sessions during capture and restores their previous volume afterward. Bob’s own audio and microphone are excluded. Does not suppress physical room noise.')}
    {toggle('audio_verified_interruptions', 'Allow verified voice interruptions', 'Requires sustained speech confirmed by a separate local neural detector, your saved voice, and a completed confident request such as “Hey Bob, please stop talking”. During replies, “Hey Bob” alone does not stop playback. Provisional words cannot stop or lower the reply. Off disables voice interruptions entirely. Matching is approximate; completed-speech verification adds delay.')}
    {!draft.speaker_enabled && (draft.audio_verified_interruptions ?? true) && <p className="field-help">Enable Recognize my voice and select your enrolled profile to use voice interruptions. Until then, Bob keeps speaking; the Stop button still works.</p>}
    <p className="field-help">Sound-only playback lowering is disabled. Live provisional captions pause during replies to reduce CPU contention; the microphone and final interruption recognition remain active.</p>
    {toggle('audio_streaming_preview', 'Live provisional captions', 'Incremental local Whisper previews help captions and detect unfinished thoughts. Final transcription alone reaches commands. Uses extra CPU while speaking; disable for lighter operation.')}
    {toggle('audio_pause_learning', 'Learn my speaking pauses', 'Learns only from accepted, confident requests by a matched profile after activation checks. Stores small pause statistics, never recordings or transcripts. It cannot change neural model weights, identity thresholds or interruption rules. Patient or Thinking time takes priority; forget learned pauses below.')}
    {toggle('audio_group_mode', 'Group attention filter', 'Adds a conservative check for speech directed at Bob. Use Recognize my voice and focused listening for primary-user preference. Overlapping voices cannot reliably be separated.', false)}
    <label>Standby wake sensitivity<select value={draft.audio_wake_threshold ?? .80} onChange={e => {const value=Number(e.target.value);setDraft(current=>({...current,audio_wake_threshold:value}));}}><option value={.75}>More sensitive · may false wake</option><option value={.80}>Balanced · recommended</option><option value={.90}>Fewer false wakes · may miss speech</option></select></label>
    <div className="field-grid"><label>Noise suppression<select value={draft.audio_noise_level ?? 1} onChange={e => { const value = Number(e.target.value); setDraft(current => ({ ...current, audio_noise_level: value })); }}>
      <option value={0}>Light · preserve detail</option><option value={1}>Moderate · recommended</option><option value={2}>Stronger · noisy room</option>
    </select></label><label>Action autonomy<select value={draft.autonomy_level ?? 3} onChange={e => { const value = Number(e.target.value); setDraft(current => ({ ...current, autonomy_level: value })); }}>
      <option value={0}>0 · answer and inspect only</option><option value={1}>1 · suggest changes</option><option value={2}>2 · confirm changes</option><option value={3}>3 · automatic low-risk actions</option><option value={4}>4 · trusted routines, same safety checks</option>
    </select></label></div>
    <p className="field-help">Save settings. Noise processing and captions restart with the next voice conversation. Native confirmations still apply to sensitive actions at every level. Camera attention and overlapping-speaker extraction are unavailable. Microphone arrays require calibrated channel delays; a laptop microphone remains supported.</p>
    <div className="connection-banner" role="status">
      {voice?.aec === 'active' ? '10 ms frames · echo cancellation active' : 'Start a voice conversation to inspect live audio'}
      <br />Environment: {voice?.environment || 'not measured'} · estimated SNR: {voice?.snr_db == null ? 'not measured' : `${voice.snr_db} dB`}
      <br />Attention: {status?.attention?.state || 'IDLE'} · playback ducks: {voice?.playback_ducks || 0} · background audio: {voice?.background_audio || 'idle'}
    </div>
    <p className="field-help">Signal labels and attention scores are heuristics. Latencies below are observed processing times, not recognition accuracy or a guarantee.</p>
    <details><summary>Latency targets and measured tail latency</summary>
      {Object.entries(status?.latency_budget || {}).map(([key, row]) => <p className="field-help" key={key} title={row.definition}>
        {key.replaceAll('_', ' ')} · target {row.target_ms} ms · {row.observed ? `p50 ${row.observed.p50} / p95 ${row.observed.p95} / p99 ${row.observed.p99} ms (${row.observed.samples} samples)` : 'not measured'}
      </p>)}
      <p className="field-help">Targets are engineering goals. Driver estimates and controlled VAD timing are not physical microphone-to-speaker measurements. Speech separation, array steering, multilingual ASR and calibrated accuracy rates remain unavailable.</p>
    </details>
    {Object.entries(status?.quality?.latency_ms || {}).map(([key, row]) => <p className="field-help" key={key}>{key.replaceAll('_', ' ')}: {Math.round(row.mean)} ms average · {row.samples} samples</p>)}
    {Object.entries(status?.audio_quality?.latency_ms || {}).map(([key, row]) => <p className="field-help" key={key}>{key.replaceAll('_', ' ')}: {Math.round(row.mean)} ms average · {row.samples} samples</p>)}
    <p className="field-help">Actions completed: {status?.quality?.counts?.actions_completed || 0} · tool failures: {status?.quality?.counts?.tool_failures || 0} · verified interruptions: {status?.quality?.counts?.verified_interruptions || 0}</p>
    <button type="button" className="text-button" onClick={async () => setStatus(await invoke('reset_conversation_metrics'))}>Reset session diagnostics</button>
    <button type="button" className="text-button" aria-pressed={!!draft.forgetPauses} onClick={() => setDraft(current => ({ ...current, forgetPauses: !current.forgetPauses }))}>{draft.forgetPauses ? 'Pauses will be forgotten when you save · Undo' : 'Forget learned speaking pauses'}</button>
  </section>;
}
