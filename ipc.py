import ctypes
import json
import os
from ctypes import wintypes
from threading import Thread
from time import sleep as sl

COMMAND_FILE = os.path.expanduser('~/.batterymonitor_cmd.json')

# A named mutex tells whether an instance is listening. Windows removes it when the process
# that created it ends, no matter how it ends (a lock file would be left behind)
MUTEX_NAME = 'BatteryMonitorIPC'
SYNCHRONIZE = 0x00100000

kernel32 = ctypes.WinDLL('kernel32')
kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

def instance_running():
    """Returns True if there is an instance listening for commands"""
    handle = kernel32.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
    if not handle:
        return False
    kernel32.CloseHandle(handle)
    return True

def send_command(command_data):
    """Writes the command to a file for the running instance. Returns False if there is none"""
    try:
        if not instance_running():
            return False

        with open(COMMAND_FILE, 'w') as f:
            json.dump(command_data, f)

        return True
    except:
        return False

def start_ipc_server(callback):
    """Watches the command file for commands from other instances"""
    try:
        # A pending command with nobody listening is an old one: it's discarded without running it
        if not instance_running() and os.path.exists(COMMAND_FILE):
            os.remove(COMMAND_FILE)

        # The handle is not closed: the mutex exists as long as the process is alive
        kernel32.CreateMutexW(None, False, MUTEX_NAME)

        def monitor():
            while True:
                try:
                    if os.path.exists(COMMAND_FILE):
                        with open(COMMAND_FILE, 'r') as f:
                            command = json.load(f)
                        os.remove(COMMAND_FILE) # Before running it, so it isn't repeated if something fails
                        callback(command)
                    sl(0.5)
                except:
                    sl(0.5)

        server_thread = Thread(target=monitor, daemon=True)
        server_thread.start()
    except:
        pass
