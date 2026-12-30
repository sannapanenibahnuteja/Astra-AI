import { useCallback, useEffect, useState } from 'react';

export default function VoicePicker({ draft, setDraft, invoke }) {
  const [catalog, setCatalog] = useState({ windows: [], neural: [] });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const refresh = useCallback(() => invoke('voice_options').then(data => { if (data) { setCatalog(data); setMessage(''); } else setMessage('Voice list unavailable. Check the notice above and try Refresh voices.'); }), [invoke]);
  useEffect(() => { refresh().catch(() => setMessage('Voice list unavailable. Try again.')); }, [refresh]);
  const provider = draft.voice_provider || 'auto';
  const preview = async () => {
    setBusy(true); setMessage('Playing preview…');
    try {
      const played = await invoke('preview_voice', { voice_provider: provider, windows_voice: draft.windows_voice || '', neural_voice: draft.neural_voice || '', voice_rate: draft.voice_rate || 0, voice_expression: draft.voice_expression !== false, voice_tone: draft.voice_tone || 'auto' });
      setMessage(played === null ? 'Preview failed. Check the error notice above.' : played ? 'Preview finished. Save settings to use this voice.' : 'Preview stopped.');
    } catch (error) { setMessage(error.message || String(error)); }
    finally { setBusy(false); }
  };
  return <div>
    <label>Bob’s voice<select value={provider} onChange={e => setDraft({ ...draft, voice_provider: e.target.value, neural_voice: '' })}>
      <option value="auto">Automatic · offline Kokoro, otherwise Windows</option>
      <option value="kokoro">Kokoro neural · natural English · offline</option>
      <option value="azure">Azure neural · more natural speech · online</option>
      <option value="windows">Windows · installed voices · offline</option>
    </select></label>
    {provider !== 'windows' && <label>Natural voice<select value={draft.neural_voice || ''} onChange={e => setDraft({ ...draft, neural_voice: e.target.value })}>
      <option value="">Default voice</option>
      {(provider === 'azure' ? catalog.neural : (catalog.kokoro || [])).map(v => <option key={v.id} value={v.id}>{v.label}</option>)}
    </select></label>}
    <label>{provider === 'windows' ? 'Offline voice' : 'Offline fallback voice'}<select value={draft.windows_voice || ''} onChange={e => setDraft({ ...draft, windows_voice: e.target.value })}>
      <option value="">Windows system default</option>
      {catalog.windows.map(v => <option key={v.id} value={v.id}>{v.label}</option>)}
    </select></label>
    <button type="button" className="text-button" disabled={busy} onClick={preview}>{busy ? 'Previewing…' : 'Listen to this voice'}</button>
    <button type="button" className="text-button" disabled={busy} onClick={() => refresh().catch(() => setMessage('Could not refresh voices.'))}>Refresh voices</button>
    <button type="button" className="text-button" disabled={busy} onClick={async () => { const path = await invoke('neural_voice_setup'); if (path) { setMessage(`Edit ${path}: enter your Azure Speech region and key, set enabled to true, then refresh voices.`); await invoke('open_data_folder'); } }}>Set up neural voice</button>
    <p className="field-help">{message || catalog.error || (provider !== 'azure' ? (catalog.kokoro_ready ? 'Offline neural model installed. Preview to choose a voice.' : 'Offline model not installed; automatic mode uses Windows speech.') : (catalog.azure_ready ? 'Azure configuration found. Preview to check connectivity.' : 'Azure requires separate credentials and may incur charges.'))}</p>
    <p className="field-help">Azure sends reply text to Microsoft and may incur charges. Windows speech stays offline. Voice choice also applies to private phone webpage replies; carrier calls use the calling provider’s voice. Stop voice conversation before previewing.</p>
  </div>;
}
