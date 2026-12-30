# Bob 0.12.0 • Start here

Open Bob.exe and keep its _internal folder beside it. Try typing “Open Calculator.” Click the orb to start voice. If Settings requires a wake phrase, begin each request with “Hey Bob.” Check the setup page if the microphone or local model is unavailable.

## Try hands-free conversation

1. End any running voice conversation. Open Settings → Recognize my voice. Turn it on, set Focused listening to your saved name, enable verified interruptions and save. This is optional. Without a saved voice match, spoken interruptions are disabled.
2. Expand **Test interruptions with your microphone**. Click **Test room noise** and tap the desk during playback. Bob should finish speaking. Click **Test my interruption** and say “Hey Bob, please stop talking” while Bob speaks. These tests never execute commands.
3. Start voice again. Ask “Hey Bob, tell me a short story.” Try the stop phrase halfway through. In strict wake mode, if Bob misses a request, repeat the entire request including “Hey Bob” during the retry.
4. For quicker replies, use small.en on this PC. Bob can start speaking complete sentences while a compatible chat reply is still being generated. The room setting can adapt to changing noise. A quiet room still requires a deliberate spoken interruption.

### Personal speaking pace

Choose Natural timing and turn on **Learn my speaking pauses**. Speak normally, including short pauses within a sentence. Bob learns only from accepted, confident requests by a recognized speaker. He saves small timing statistics when you end the session and uses them the next time the same profile is selected. Other timing choices take priority. Learning cannot change who may interrupt.

Turn learning off to ignore those timings. To remove them, choose **Forget learned speaking pauses** and save. You can undo the reset before saving. Removing a voice profile also removes its learned timing.

If the sound check reports no microphone signal, check mute and the Windows default input device. For the voice test, say the full stop phrase during the first sentence. A different request that stops playback does not pass that test.

## What changed and how to test it

* **Voice** — Enable recognition, select a saved profile and enable verified interruptions. Ask for a story. Tap the table and cough. The reply should continue. Say “Hey Bob, please stop talking.” Bob checks the saved voice and the full phrase before stopping. A new short-phrase recovery path can check the original microphone signal in memory when echo cancellation distorts the voiceprint. It cannot unlock other commands. Recognition is approximate. Pause learning and memory can be turned off in Settings.
* **Edge** — Open two Edge windows with different tabs. Say “What tabs do I have open?” Then “Go back to the second one.” Bob uses the last numbered list for five minutes and checks the tab is still there. Try “Switch to my GitHub tab” or “In Edge, make the page bigger.” Similar titles may require a choice. Tab controls use Windows accessibility. Private, sleeping or minimized tabs may be unavailable.
* **Local conversation** — Start Ollama and select a downloaded chat model in Settings. Common navigation runs locally. Unusual requests use the configured AI model and validated actions. No model can guarantee every request.
* **Optional connections** — Open Settings → Email & messages. For voice, first enroll your voice, enable recognition and speak once to activate your profile. Use the same profile for setup and requests. Typed access works in the general workspace. Do not share your Windows login. Identity matching is approximate.

### Gmail

1. At https://console.cloud.google.com/ create a project and enable the Gmail API. Configure Google Auth Platform branding and audience. For an external testing app add yourself as a test user. Add the Gmail modify scope under Data Access.
2. In Clients create a Desktop app and download the JSON file. Click Connect Gmail, select the file and approve Google sign-in. Do not paste the file in chat. A commercial rollout needs the appropriate Google review.
3. Try “Summarize my unread emails”, “Read the second email”, “Reply to the second email saying I’ll check tomorrow”, then “Cancel”. Try “Draft an email to me@example.com about Friday saying See you at noon” with your own address. Confirm only after checking the preview.
4. Ask for “Show Gmail labels”, “Star the first email”, “Archive the second email”, “Mark the first email unread”, “Apply the Work label to the first email”, or “Move the first email to trash”. To restore, search Gmail for in:trash then ask to restore a listed email. Changes require approval. Results cover up to six messages with limited text. No attachment handling or permanent deletion.

### Personal Instagram

Choose Enable and open Direct, sign in to Instagram in Microsoft Edge, then select a conversation. Keep that tab active. Ask “Summarize this Instagram chat” and “Reply on Instagram saying I’ll check later.” Verify the selected chat and exact reply. Say “cancel” to test without sending. If sending is unverified, check the chat before trying again. Bob uses visible English accessibility controls. Sidebar previews can appear and full history is unavailable. Opening chats may mark them seen.

### Privacy and limits

The configured local AI endpoint receives message text. Use a trusted offline model without cloud forwarding and local speech output. Previews and summaries enter chat history and can be spoken aloud. Delete the chat to clear that history. Google credentials use Windows account encryption. Disconnect in Bob, revoke access in Google and sign out in Edge separately. No real accounts or customer messages were used in development tests.
