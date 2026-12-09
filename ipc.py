import json
import os
from threading import Thread
from time import sleep as sl

COMMAND_FILE = os.path.expanduser('~/.batterymonitor_cmd.json')

def send_command(command_data):
    """Escribe comando en archivo para la instancia existente. Retorna True si la instancia lo procesó"""
    try:
        if not os.path.exists(COMMAND_FILE.replace('.json', '.lock')):
            return False

        with open(COMMAND_FILE, 'w') as f:
            json.dump(command_data, f)

        return True
    except:
        return False

def start_ipc_server(callback):
    """Monitorea cambios en el archivo de comandos desde otras instancias"""
    lock_file = COMMAND_FILE.replace('.json', '.lock')

    try:
        with open(lock_file, 'w') as f:
            f.write('1')

        def monitor():
            while True:
                try:
                    if os.path.exists(COMMAND_FILE):
                        with open(COMMAND_FILE, 'r') as f:
                            command = json.load(f)
                            callback(command)
                        os.remove(COMMAND_FILE)
                    sl(0.5)
                except:
                    sl(0.5)

        server_thread = Thread(target=monitor, daemon=True)
        server_thread.start()
    except:
        pass
