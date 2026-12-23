# Type T

A Windows desktop companion that listens in English and replies in Japanese with English subtitles. The floating character supports voice activity detection, mixed expressions, local conversation memory, optional screen context and configurable desktop actions.

This is a source snapshot. A fresh clone needs local artwork and speech resources before the UI can launch.

## Local setup

1. On Windows, open PowerShell in `work`. Use Python 3.12 with Tk support. Run `py -3.12 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Install the VOICEVOX Core 0.17.1 Python wheel in that environment. Supply the VOICEVOX ONNX runtime DLL, Open JTalk dictionary including `sys.dic`, and `11.vvm` under `work/voicevox_core/`. Voice credit — VOICEVOX ナースロボ＿タイプＴ. Follow the respective voice and character usage terms.
3. Supply your own compatible `pet.png` (1068 × 1472), `faces.png` (1254 × 1254 sprite sheet), `portrait.png` (565 × 756) and `type.ico` in `work`. The animation coordinates depend on the art layout.
4. Run `.\.venv\Scripts\python.exe install_speech.py` for local English transcription. Optional local vision uses `downloadvision.py` and a compatible llama.cpp server in `vision/runtime/`.
5. For API mode, set OPENAI_API_KEY in the ignored `.env.local` at the repository root. For Codex tasks, install and sign in to the Codex CLI.
6. Start with `.\.venv\Scripts\python.exe desktop.py`. The optional Windows launcher in `launcher.cs` expects to run from a sibling `outputs` directory.

## Voice and text commands

Ask naturally, for example “Rider would be perfect for this. Fire it up, please.” In the normal chat call, Luna decides whether to answer, propose a command or request screen context. It interprets the whole message, including what you want to do, any conditions on acting, and what you are referring to. The Codex fallback uses the same instructions.

Type T applies **Settings → Permissions** on your PC. **Blocked** prevents the action. **Ask first** always prompts. **Automatic** lets a direct request run when Luna indicates it can proceed and the proposed action passes validation. For a note, typing, a file search or a Skydive task, the proposed content must appear verbatim in your message. Quotes are optional. Luna can request confirmation even in Automatic mode. If it identifies a refusal, an unmet condition or an unclear instruction, Type T skips the action.

Chat and Astra accept up to 900 characters per message. If you exceed the limit, Type T keeps the entire draft for editing. For an automatic click, point at the target before submitting and keep the pointer there. Type T checks the Windows UI Automation identity of the control before routing and again before clicking. A missing or changed control cancels the click, even if it occupies the same spot in the same window.

Ordinary requests, including the contents of notes and typing requests, go to the chat model. For local actions without a chat request, type one of these shortcuts:

- `/save`, `/open Rider`, `/copy`, `/volume down`, `/click`
- `/find PlayerController`, `/note Fix shaders`, `/type Hello`, `/handoff Check the layout`

These local shortcuts still respect permissions. Voice transcription has its own local or cloud setting. `/look` requests an image for GPT.

### Web and Astra

By default, for `/web question` or `/astra question`, Luna first interprets the current text without screenshots or saved messages. With an API key this check uses paid tokens even if you decline the next step. The usual Codex fallback applies. Ordinary conversation already includes this decision in the chat call.

- `/web` uses Codex Web with Luna for the search. It clears a pending Astra request for the next question.
- `/astra` on its own selects Astra for your next question. Type T asks you to review that question before sending it with recent chat and relevant memories to Astra via Codex. The chat model receives the findings for spoken delivery.
- Conversational requests, automatically sent transcripts and multiword shortcuts get a review before dispatch unless you opt into **No privacy** for web searches. Only an unchanged single term typed manually, such as `/astra Unity` or `/web Unity`, can skip review. If Luna recognizes an instruction to wait for a signal, the request stops. Submit a new request when ready.

### Screen access

The first routing request excludes the current image and Local Vision text. The question itself still goes to the chat model. Selecting a preview chooses which image to share. **Ask first** prompts for every screen upload, including previews. **Automatic** can skip that prompt when Luna interprets your request as permission to share. Use **Blocked** to disable sharing regardless of how Luna interprets a message.

**Save screenshot** and **Send screen to GPT** are separate permissions. For example, “Take a screenshot but do not upload it” requests a local save only. Luna interprets restrictions on capture, saving, sharing and the use of screen text in context. Quoting an error message such as “Offline” lets you distinguish it from an instruction to stay offline.

When the desktop or pet chat is busy, **Cancel** replaces **Settings** for the current request. You can also press **Esc** with Type T focused. While Astra checks whether it needs the screen, clicking its cancel label or pressing **Esc** stops the pending request. During a manual screen preview, **Esc** restores the windows and discards the pending image. An existing Local Vision session stays on. Press **Esc** again when idle to stop Local Vision.

Type T checks that the original saved chat still exists before sending conversation data. This applies to regular chat, screen context, Astra analysis and summaries, fallback requests and web searches that reuse a saved topic. If another window deleted the chat or the database cannot confirm it, Type T cancels the send. Switching chats still lets a text-only Astra request finish in the original chat.

If another window has locked the history database, **Delete chat** retries for about a second. Closing History stops pending retries. If deletion fails, the dialog tells you and preserves your draft.

Subtitles appear once speech preparation finishes and Type T verifies the chat and permissions. If speech synthesis fails, Copy uses the new subtitle and Replay is disabled. Astra notes and web sources remain available. Type T keeps the draft for retry when the entry is empty, preserves any newer draft, and leaves this partial reply out of history. Cancelling a request or deleting the chat in another window before delivery discards the pending reply. A network request already underway may take time to finish. Type T still records reported usage. Cancellation cannot recall data already sent or undo a completed desktop action.

Local Vision pauses capture during screen, Astra and web confirmation dialogs. After approval, Type T checks a new frame against the approved view before sending screen text. A slow response can finish after the observation expires. Stopping Local Vision revokes pending requests that use its observations. Closing Type T also prevents new fallback calls.

## Web search privacy

By default, Type T shows the exact proposed search before sending a conversational request or an automatically submitted transcript to Codex Web. This applies even if transcription omitted a pause or the model recognized a direct search command. If the proposed query includes something private, decline and edit your draft. The initial chat request still includes the original message.

In the standard review modes, Luna decides whether a question needs a previous subject. For a `/web` follow-up only, Type T may make a second paid interpretation call with the current text and the immediately preceding user message. In normal chat Luna already has recent context. Type T can insert one subject copied from that message, then shows the exact query for approval. If the reference cannot be resolved, include the name in your question.

After “Tell me about Rider”, “How much does it cost?” can become “How much does Rider cost?” A standalone query such as `/web Will it rain in Tokyo tomorrow?` needs no prior subject. For a typed shortcut, everything after `/web` goes to Luna and can appear in the proposed search, so leave out private notes. Titles such as `/web Before Sunrise` and quoted errors such as `/web Windows "no internet access" error` are search content.

- **Keyword only** requires Luna to identify an explicit online search request, or you can use `/web`.
- **Automatic** also suggests searches for time-sensitive questions.
- **Ask first** prompts even for plain `/web` shortcuts.
- **No privacy** is opt-in under **Settings → Permissions → Web search · Codex**. Luna can search automatically for typed or spoken questions and rewrite follow-ups using recent messages, replies, and relevant older matches from the active chat. This includes `/web` shortcuts. For example, after Type T recommends a CPU, “How much is it now?” can search for the CPU by name without a popup. Ask explicitly for confirmation if you want to review a particular query. Type T still skips denied or unclear requests.
- **Blocked** disables web searches.

With **No privacy**, the interpretation call can send chat context to Luna and use more API tokens. Codex Web receives the generated query, which can disclose details from your chat to search providers. The model may misunderstand a reference. This setting leaves Astra, microphone, desktop actions and screen sharing permissions unchanged.

The API meter includes paid interpretation calls. The separate Codex Web counter includes completed searches even if the command later times out, gets cancelled or fails to return a usable answer. If Type T cannot access the usage database, the costs window shows “Usage unavailable” for web searches. You can still receive verified answers. While a web or screen reply waits for delivery, it stays out of saved history and future prompts. Changing the relevant permission before delivery cancels the pending reply.

## Data and checks

Review microphone, capture and action permissions before use. Depending on the selected features, audio, screen content and conversation context can go to external services and incur usage charges. Local history, settings, downloaded models and media are excluded from Git.

Run `check_policy.py` for offline authorization tests, `check_intent.py --offline` for simulated model selections through local validation, and `check_actions.py` for desktop integration checks. Running `check_intent.py` without `--offline` contacts the live model. Run individual checks from `work` with the same virtual environment, for example `.\.venv\Scripts\python.exe check_affinity.py`. Some checks open windows, register hotkeys or contact live services. Audio and UI fixtures such as `47-0.wav` and `fake.png` must be supplied locally.
