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

Ask naturally, for example “Rider would be perfect for this. Fire it up, please.” Luna chooses a reply, one action, or a request for screen context in the normal chat call. The same structured choices apply to the Codex fallback. Type T checks each proposed desktop action locally and applies **Settings → Permissions**. This check adds no model call.

**Automatic** can skip confirmation for a simple instruction like “Open Rider” when the full request and the quoted instruction agree on the action and target. For notes, typing, file searches and Skydive tasks, the proposed text must also match the complete argument. Indirect requests, extra sentences and uncertain text boundaries can trigger a confirmation. Review the proposed action and text before approving. Use **Ask first** for sensitive operations.

Ordinary requests, including the contents of notes and typing requests, go to the chat model. For local actions without a chat request, type one of these shortcuts:

- `/save`, `/open Rider`, `/copy`, `/volume down`, `/click`
- `/find PlayerController`, `/note Fix shaders`, `/type Hello`, `/handoff Check the layout`

These shortcuts still respect permissions. Voice transcription has its own local or cloud setting. `/look` requests an image for GPT. `/web question` sends the query directly to Codex search. `/astra question` requests Codex reasoning and uses the configured chat backend for spoken delivery. Plain language routing can incur an API charge even if the selected action is blocked or the search itself runs on Codex.

The first routing request excludes the current image and Local Vision text. For a visual answer Type T checks the sharing decision and permissions before a second request. Send + screen approves the selected preview. A request to ask before sharing can still prompt. A recognized restriction on capture or sharing blocks the image and OCR, including attached previews. A local-only decision withholds screen data and can show the local description when Local Vision is running. The question itself still goes to the chat model. Use Blocked to disable sharing or Ask first to review automatic captures.

## Data and checks

Review microphone, capture and action permissions before use. Depending on the selected features, audio, screen content and conversation context can go to external services and incur usage charges. Local history, settings, downloaded models and media are excluded from Git.

Run `check_policy.py` for offline authorization tests and `check_actions.py` for desktop integration checks. Run individual checks from `work` with the same virtual environment, for example `.\.venv\Scripts\python.exe check_affinity.py`. Some checks open windows, register hotkeys or contact live services. Audio and UI fixtures such as `47-0.wav` and `fake.png` must be supplied locally.
