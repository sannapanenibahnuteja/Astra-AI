# Bob 0.12.0 verification

## What the tests cover

* **Packaged audio** — Both local Whisper models transcribed three generated Windows speech samples (27 words each across the three samples) with zero word errors. The synthetic speaker matched a different phrase and survived encrypted profile reload. Simulated echo reduction was 17.7 dB with 10 ms frames at 48 kHz. This does not establish live microphone accuracy.

* **Final regression** — 696 automated tests passed. The packaged UI passed 211 isolated checks and a simulated interruption-to-command round trip. These checks do not exercise every live integration.
* **Final offline replay** — Zero stops in six chair, desk and combined noise scenarios. Echo, taps, a different speaker using the same phrase and ordinary enrolled speech also left playback running. All four deliberate stop requests from the synthetic enrolled speaker succeeded. Verification took 1.65–1.71 seconds after the endpoint.
* **Real-time replay** — A difference of just 0.5 ms between expected and actual playback delay broke recovery in a simulated test. The updated recovery measures the remaining delay within one 10 ms frame and checks for consistent echo before using it. Seven timing cases passed. The actual audio callback and worker threads processed synthetic microphone input at 10 ms intervals. Short and long replies stopped with 60 ms simulated echo. With 63 ms echo, Bob stopped for the enrolled voice and continued for another voice saying the same phrase. The combined noise sample ran to completion. The three positive decisions took 2.02–2.11 seconds after the endpoint. These results do not establish live microphone accuracy.
* **Speaking pace** — Tests check matched-speaker timing, explicit timing overrides, learning off, saving unrelated preferences and resetting learned timings. The diagnostic now rejects a silent input and checks the addressed stop phrase.

* **Real laptop microphone and speakers** — The room-noise stage finished after 16.1 seconds without stopping the reply before the last mechanical filter change. The updated live voice test ran for 16.1 seconds and rejected the speaker match. A subsequent attempt returned an incomplete audio check. Personal voice interruption is still unverified. The standalone diagnostic can now record numeric match results, signal counts and whether the stop phrase was decoded. It does not save recordings, names or transcripts.
* **Noise during generation and playback** — The offline replay mixes synthetic chair squeaks, resonating desk knocks and a combination of both into separate runs with and without speaker playback. It uses an artificial voice profile and simulated echo. It also checks playback alone, repeated taps, a different voice saying the stop phrase, ordinary speech from the enrolled voice and four deliberate requests to stop.
* **Timing** — A simulated speech onset is only the first stage. Bob waits for a complete request, checks speech and speaker identity and transcribes the interruption before cancellation. In replay the verification alone took roughly 1.5–1.7 seconds after the endpoint in one run. A 200–300 ms stop is still out of reach in this configuration.
* **Edge** — 14 checks passed on a local test page in a guest window after fixing field focus. These included filling and checking a field, clicking a button, selecting numbered tabs and navigating. Actual sites, browser prompts and changing accessibility labels can behave differently.
* **Ollama** — Qwen3 8B produced the expected plan on four sample requests, including a two-step command and a negation. No actions ran in the planner test. The first took 10.69 seconds and the rest took 0.97–1.17 seconds.
* **Messages** — Tests use fixtures. No live Gmail or Instagram account was connected and no real message was sent.

## How to check your own room

In Settings, enable **Recognize my voice**, choose the person in **Focused listening**, enable verified interruptions and save. End voice chat before opening **Test interruptions with your microphone**.

1. Run **Test room noise**. During the sample, shift in your chair, tap the desk and type normally. Playback should continue.
2. Run **Test my interruption**. While Bob speaks, say “Hey Bob, please stop talking” at a normal distance. Playback should stop.
3. Start a conversation and ask for a long story. Repeat the noise test while the response is being prepared and while it is spoken. There should be no “Response stopped” from the noise. Then try the full stop phrase.

Do not rely on a voice match alone for authentication. A small test cannot measure all accents, speakers, rooms or sound systems.
