"""Pass only Windows runtime and profile paths to Type T's child processes."""
import os

_WINDOWS=frozenset("""
    SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC PATH PATHEXT TEMP TMP
    PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 PROGRAMDATA COMMONPROGRAMFILES
    COMMONPROGRAMFILES(X86) COMMONPROGRAMW6432 APPDATA LOCALAPPDATA USERPROFILE
    HOMEDRIVE HOMEPATH USERNAME USERDOMAIN COMPUTERNAME PUBLIC ALLUSERSPROFILE
    PROCESSOR_ARCHITECTURE NUMBER_OF_PROCESSORS OS
""".split())

def child_env():
    return {key:value for key,value in os.environ.items() if key.upper() in _WINDOWS}

def codex_env():
    env=child_env()
    for key in ('CODEX_HOME','HOME'):
        if key in os.environ:env[key]=os.environ[key]
    return env
