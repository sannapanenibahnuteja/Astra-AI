import { useEffect, useState } from 'react';

export default function MessagePanel({ invoke, setNotice, prepareCommand }) {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const pending = status?.services.gmail.state === 'authorizing';
  useEffect(() => {
    let live = true;
    const refresh = async () => {
      const result = await invoke('message_connections');
      if (live && result) setStatus(result);
    };
    refresh();
    const timer = pending && setInterval(refresh, 2500);
    return () => { live = false; clearInterval(timer); };
  }, [invoke, pending]);
  async function run(method, ...args) {
    setBusy(true);
    try {
      const result = await invoke(method, ...args);
      if (typeof result === 'string') setNotice(result);
      setStatus(await invoke('message_connections'));
    } finally { setBusy(false); }
  }
  return <section className="glass-card settings-section">
    <h2>Email &amp; messages</h2>
    <p className="field-help">Optional · {status?.scope === 'workspace' ? 'General workspace' : 'Active voice profile'}. For voice access, enroll and test your voice first. You can also type. Bob previews changes before you confirm them. Summaries and previews stay in your chat history.</p>
    <h3>Gmail</h3>
    <p aria-live="polite">{status?.services.gmail.message || status?.services.gmail.name || 'Not connected'}</p>
    <details><summary>How do I get the Google file?</summary>
      <ol>
        <li>In Google Cloud Console, create a project and enable Gmail API.</li>
        <li>In Google Auth Platform, set up the consent screen and add your Gmail address as a test user.</li>
        <li>Under Clients, create a Desktop app. Download its JSON file.</li>
        <li>Choose Connect Gmail below, select that file and sign in with Google. Keep the file private.</li>
      </ol>
      <button type="button" className="secondary-button" onClick={() => invoke('open_link', 'https://console.cloud.google.com/')}>Open Google Cloud</button>
    </details>
    {pending || status?.services.gmail.connected ?
      <button type="button" className="secondary-button" disabled={busy} onClick={() => run('disconnect_messages','gmail')}>{pending ? 'Cancel sign-in' : 'Disconnect Gmail'}</button> :
      <button type="button" className="secondary-button" disabled={busy} onClick={() => run('connect_mail')}>Connect Gmail</button>}
    {status?.services.gmail.connected && <button type="button" className="secondary-button" onClick={() => prepareCommand('Summarize my unread emails')}>Try an inbox summary</button>}
    <h3>Instagram Direct</h3>
    <p className="field-help">Open Direct in Edge, sign in and choose a chat. Bob can read only visible, accessible text, including sidebar previews. Check the selected chat before sending.</p>
    <button type="button" className="secondary-button" disabled={busy} onClick={() => run('enable_instagram')}>{status?.services.instagram.connected ? 'Reopen Direct' : 'Enable and open Direct'}</button>
    {status?.services.instagram.connected && <>
      <button type="button" className="secondary-button" onClick={() => prepareCommand('Summarize the current Instagram chat')}>Try a chat summary</button>
      <button type="button" className="secondary-button" disabled={busy} onClick={() => run('disconnect_messages','instagram')}>Disable Instagram</button></>}
    <p className="field-help">Use a trusted local Ollama model. Your configured AI server processes message text. Disconnecting removes access in Bob. Sign out separately in Edge or revoke access in Google.</p>
  </section>;
}
