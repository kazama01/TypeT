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

## Data and checks

Review microphone, capture and action permissions before use. Depending on the selected features, audio, screen content and conversation context can go to external services and incur usage charges. Local history, settings, downloaded models and media are excluded from Git.

Run individual checks from `work` with the same virtual environment, for example `.\.venv\Scripts\python.exe check_affinity.py`. Some checks open windows, register hotkeys or contact live services. Audio and UI fixtures such as `47-0.wav` and `fake.png` must be supplied locally.
