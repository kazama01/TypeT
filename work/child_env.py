"""Environment shared by Type T's subprocess launchers."""
import os


def child_env():
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith(('OPENAI_', 'CODEX_API_KEY','LLAMA_API_KEY','LLAMA_ARG_API_KEY'))}
