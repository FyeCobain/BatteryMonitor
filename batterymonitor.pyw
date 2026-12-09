import subprocess
import base64
import ssl
from os import path, system, startfile
from re import match, search, sub, IGNORECASE
from sys import argv, exit
from ctypes import windll
from time import time
import uuid
from configparser import ConfigParser, DuplicateOptionError, DuplicateSectionError, Error as ConfigError
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
from webbrowser import open as openlink
import json
import winreg
from winsound import PlaySound, SND_FILENAME
from time import sleep as sl
from simplesystray import SysTrayIcon
from tplinkcloud.client import TPLinkApi
from tplinkcloud.certs import get_ca_cert_path
from tplinkcloud.exceptions import TPLinkCloudError
from tplinkcloud.signing import TAPO_ACCESS_KEY, TAPO_SECRET_KEY, get_signing_headers
import keyboard
import ipc

# Startup info for subprocesses
startupinfo = subprocess.STARTUPINFO()
startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

# Checks battery's current percent each second
running = True
paused = False
kasa_token = ""
kasa_device_ids = []
kasa_error_codes = []
kasa_lock = Lock() # Requests are performed in parallel, but only one of them renews the session

# Tapo cloud session (used for Tapo protocol devices, e.g. P100)
tapo_token = ""
tapo_app_server = ""
tapo_term_id = str(uuid.uuid4())
tapo_ssl_context = ssl.create_default_context(cafile=get_ca_cert_path()) # TP-Link's servers use their own CA
tapo_lock = Lock() # Devices are switched in parallel, but only one of them logs in
tapo_login_time = 0

def start():
    if hibernation.strip().lower() == "true":
        keyboard.listen_keybaord(hibernate)

    global running
    global paused
    while running:
        # Getting battery info
        battery_percent = get_battery_percent()
        charger_plugged = charger_is_plugged()

        # Updating tray icon's tooltip
        sysTrayIcon.update(hover_text = f'{battery_percent}%' + ('' if not charger_plugged else ' (Charging)'))

        if not paused:
            if battery_percent <= min_percent and not charger_plugged: # If min percent reached...
                plug(True)
            elif battery_percent >= max_percent and charger_plugged: # If max percent reached...
                plug(False)

        sleep(1500)

# Returns the current battery percent
def get_battery_percent():
    process = subprocess.Popen(['powershell', '-Command', '(Get-WmiObject win32_battery).estimatedChargeRemaining'], startupinfo=startupinfo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return int(search(r"\d+", str(process.stdout.read())).group(0))

# Returns true if the charger is plugged in
def charger_is_plugged():
    process = subprocess.Popen(['powershell', '-Command', '(Get-WmiObject win32_battery).BatteryStatus'], startupinfo=startupinfo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return (search(r"\d+", str(process.stdout.read())).group(0)) == '2'

# Custom sleep function, to sleep only if battery monitor is running
def sleep(miliseconds):
    start_time = round(time() * 1000)
    while running and round(time() * 1000) - start_time < miliseconds:
        continue

# Retuns the login response from the Kasa cloud
def kasa_login():
    return post(f"https://wap.tplinkcloud.com", {
        "method": "login",
        "params": {
            "appType": "Kasa",
            "cloudUserName": kasa_email,
            "cloudPassword": kasa_password,
            "terminalUUID": str(uuid.uuid4())
        }
    })

# Returns the devices list response from Kasa Cloud
def kasa_get_device_ids():
    return post(f"https://wap.tplinkcloud.com?token={kasa_token}", {
        "method": "getDeviceList"
    })

# Renews the Kasa session if the given expired token is still the current one and returns the current token.
# When several requests find the token expired at the same time, only the first one logs in and the rest reuse its token
def kasa_renew_token(expired_token):
    with kasa_lock:
        if kasa_token == expired_token:
            kasa_login()
        return kasa_token

# Logs in to the Tapo cloud and gets the URL of its app server.
# Tapo protocol devices (e.g. P100) appear as offline in the Kasa cloud, so they are switched through this server
def tapo_login():
    global tapo_token
    global tapo_app_server

    try:
        api = TPLinkApi(cloud_type="tapo", term_id=tapo_term_id)
        tapo_token = api.login(kasa_email, kasa_password).get("token") or ""
        response = api._request_post_v2(api.host, "/api/v2/common/getAppServiceUrl", {
            "serviceIds": ["nbu.iot-app-server.app-v2"]
        }, tapo_token)
        tapo_app_server = response.result["serviceUrls"]["nbu.iot-app-server.app-v2"]
    except Exception as error:
        tapo_token = ""
        if isinstance(error, TPLinkCloudError): # Not shown for connection errors
            error_code = error.error_code or -8
            if not error_code in kasa_error_codes:
                kasa_error_codes.append(error_code)
                windll.user32.MessageBoxTimeoutW(0, f"Tapo login failed: { error }", "Tapo error - BatteryMonitor", 0x10, 0, 30000)

# Returns the Tapo session token, logging in if there is none or if it is the given expired token.
# When several devices need a session at the same time, only the first one logs in and the rest reuse its token
def tapo_get_token(expired_token = None):
    global tapo_login_time

    with tapo_lock:
        needs_login = not tapo_token or tapo_token == expired_token
        if needs_login and time() - tapo_login_time > 5: # Avoids repeating a failed login for each device
            tapo_login_time = time()
            tapo_login()
        return tapo_token

# Performs a signed request to the Tapo app server and returns the response data
def tapo_request(method, url_path, body = None, query = ""):
    body_json = json.dumps(body) if body is not None else ""
    headers = {
        "Authorization": f"ut|{tapo_token}",
        "app-cid": f"app:TP-Link_Tapo_Android:{tapo_term_id}",
        "x-app-name": "TP-Link_Tapo_Android",
        "x-app-version": "3.20.753",
        "User-Agent": "TP-Link_Tapo_Android/3.20.753(Pixel/;Android 14)",
        **get_signing_headers(body_json, url_path, TAPO_ACCESS_KEY, TAPO_SECRET_KEY)
    }
    if body is not None:
        headers["Content-Type"] = "application/json"

    request = Request(
        tapo_app_server + url_path + query,
        data=body_json.encode("utf-8") if body is not None else None,
        headers=headers,
        method=method
    )
    with urlopen(request, timeout = 10, context = tapo_ssl_context) as response:
        return json.loads(response.read().decode("utf-8"))

# Returns the shadow of a Tapo device (its desired and reported states, and their version), None if not found
def tapo_get_shadow(device_id):
    shadows = tapo_request("GET", "/v1/things/shadows", query = f"?thingNames={device_id}")["shadows"]
    return shadows[0] if shadows else None

# Turns a Tapo device on/off. Returns True if the cloud accepted the change
# (the charger state is validated afterwards by plug(), as with the Kasa devices)
def tapo_set_power(device_id, on, retry = True):
    token = tapo_get_token()
    if not token:
        return False

    try:
        shadow = tapo_get_shadow(device_id)
        version = shadow["version"] if shadow else 0

        # Updating the desired state, the new version must be greater than the current one
        tapo_request("PATCH", f"/v1/things/{device_id}/shadows", {
            "version": version + 1,
            "state": { "desired": { "on": on } }
        })
    except HTTPError as error:
        # 401/403: expired token, 400: the version changed in the meantime
        if not retry or error.code not in (400, 401, 403):
            return False
        if error.code != 400:
            tapo_get_token(token) # Renewed only once, even if several devices fail at the same time
        return tapo_set_power(device_id, on, False)
    except:
        return False

    return True

# Set plug state
def plug(on, shuting_down = False):
    sleepTime = 5000

    if not len(kasa_device_ids) and kasa_email and kasa_password:
        kasa_login()
        if kasa_token:
            kasa_get_device_ids()

    # Performing POST requests for each device
    if kasa_token and len(kasa_device_ids):
        state = "1" if on else "0"

        # Kasa devices: passthrough request through the Kasa cloud
        requests = [(f"https://wap.tplinkcloud.com/?token={kasa_token}", {
                "method": "passthrough",
                "params": {
                    "deviceId": device[0],
                    "requestData": "{\"system\":{\"set_relay_state\":{\"state\":" + state + "}}}"
                }
            }) for device in kasa_device_ids if not device[1]]

        # Tapo devices: switched through the Tapo cloud
        tapo_device_ids = [device[0] for device in kasa_device_ids if device[1]]

        # All the devices (Kasa and Tapo) are switched at the same time, waiting for all of them to finish before validating
        responses = []
        tapo_results = []
        with ThreadPoolExecutor(max_workers=len(kasa_device_ids)) as executor:
            futures = [
                executor.submit(post, url, body) for url, body in requests
            ]
            tapo_futures = [
                executor.submit(tapo_set_power, device_id, on) for device_id in tapo_device_ids
            ]
            responses = [ future.result() for future in futures ]
            tapo_results = [ future.result() for future in tapo_futures ]

        if not watch:
            return

        # If at least one device was switched, waits and checks whether the charger state changed
        switched = any(tapo_results) or any(
            response and response[0] == 200 and response[1]["error_code"] == 0 for response in responses
        )

        if switched:
            kasa_error_codes.clear()
            if not shuting_down:
                sleep(sleepTime)
            sleepTime = 0

            # When shutting down there is no time to wait, so the charger is checked several times
            # during a few seconds instead (Windows takes about 1 second to detect the change)
            deadline = time() + (3 if shuting_down else 0)
            while True:
                charger_plugged = charger_is_plugged()
                if on and charger_plugged or not on and not charger_plugged:
                    return
                if time() >= deadline:
                    break
                sl(.3)

    if on:
        PlaySound(scr_path + r'\assets\sounds\low.wav', SND_FILENAME)
    else:
        PlaySound(scr_path + r'\assets\sounds\hight.wav', SND_FILENAME)

    if watch and not shuting_down:
        sleep(sleepTime)

# Performs a POST request and returns the response data as a tuple
def post(url, body, retry = True):
    global kasa_token
    global kasa_device_ids

    try:
        request = Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urlopen(request, timeout = 5) as response:
            body_data = json.loads(response.read().decode("utf-8"))
            error_code = body_data["error_code"]
            if error_code != 0:
                msg = body_data["msg"]
                if kasa_email and kasa_password and "token expired" in msg.lower():
                    # Renewing the session and resending the same request once with the new token
                    expired_token = search(r"token=([^&]+)", url)
                    if retry and expired_token:
                        expired_token = expired_token.group(1)
                        new_token = kasa_renew_token(expired_token)
                        if new_token and new_token != expired_token:
                            return post(url.replace(expired_token, new_token), body, False)
                    return None
                elif error_code != -20571 and not error_code in kasa_error_codes:
                    kasa_error_codes.append(error_code)
                    if error_code != -20601:
                        windll.user32.MessageBoxTimeoutW(0, f"Error { error_code }: { msg }", "Kasa error - BatteryMonitor", 0x10, 0, 30000)
                    else:
                        windll.user32.MessageBoxW(0, f"Error { error_code }: { msg }", "Kasa error - BatteryMonitor", 0x10)
            elif "result" in body_data:
                result = body_data["result"]
                if "token" in result:
                    kasa_token = result["token"]
                elif "deviceList" in result:

                    # Getting all the device IDs
                    device_ids = []
                    index = 1
                    while True:
                        current_device_var_name = 'kasa_device_' + str(index)
                        if not current_device_var_name in globals():
                            break

                        current_device_name = globals()[current_device_var_name].strip().lower()
                        for d in result["deviceList"]:
                            # Tapo protocol devices (e.g. P100, deviceType "SMART.TAPOPLUG") are switched through the Tapo cloud
                            is_tapo = d.get("deviceType", "").upper().startswith("SMART.")

                            # Some devices (e.g. the Tapo ones) have their alias in base64, so both the raw and the decoded alias are compared
                            aliases = [d["alias"]]
                            try:
                                aliases.append(base64.b64decode(d["alias"], validate=True).decode("utf-8"))
                            except:
                                None

                            if current_device_name in (alias.lower() for alias in aliases):
                                device_ids.append([d["deviceId"], is_tapo])
                                break
                        index += 1

                    if not len(device_ids):
                        error_code = -7
                        if not error_code in kasa_error_codes:
                            kasa_error_codes.append(error_code)
                            windll.user32.MessageBoxTimeoutW(0, f'The specified Kasa devices were not found in your account', "Error - BatteryMonitor", 0x10, 0, 30000)
                    else:
                        kasa_device_ids = device_ids

            return (response.status, body_data)
    except:
        return None

# When closing, stop battery monitor and run "caller" file (if not None)
def on_closing(sysTrayIcon):
    global running
    global caller
    running = False
    if caller:
        startfile(caller)
        caller = None

# Getting current script path
scr_path = sub(r'\\[^\\]*$', '', path.realpath(__file__))

# Getting config as variables from the "config.ini" file
config = ConfigParser()
try:
    config.read(scr_path + r'\config.ini')
except DuplicateOptionError as error:
    message = f'"{ error.option }" is repeated in the [{ error.section }] section of config.ini (line { error.lineno }).\n\nEach option can only appear once.'
    if error.option.lower().startswith("kasa_device_"):
        message += " To add another device, use the next number (kasa_device_2, kasa_device_3, ...)."
    windll.user32.MessageBoxW(0, message, "Config error - BatteryMonitor", 0x10)
    exit(1)
except DuplicateSectionError as error:
    windll.user32.MessageBoxW(0, f'The [{ error.section }] section is repeated in config.ini (line { error.lineno }).\n\nEach section can only appear once.', "Config error - BatteryMonitor", 0x10)
    exit(1)
except ConfigError as error:
    error_text = str(error).replace("\\\\", "\\") # The file path comes with escaped backslashes
    windll.user32.MessageBoxW(0, f"config.ini could not be read:\n\n{ error_text }", "Config error - BatteryMonitor", 0x10)
    exit(1)
min_percent = int(config['BATTERY_RANGE']['min_percent'])
max_percent = int(config['BATTERY_RANGE']['max_percent'])
locals().update(config['PING_DOMAIN'])  
locals().update(config['HOTKEYS'])
locals().update(config['KASA'])

# Returns true if the script will run at start
def does_run_at_start():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_ALL_ACCESS) as key:
            value = winreg.QueryValueEx(key, "BatteryMonitor")[0]
            return value.strip().lower() == __file__.strip().lower()
        return False
    except:
        return False

# Toggles the "Run at start" option
def toggle_run_at_start():
    try:
        if not does_run_at_start():
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as new_key:
                winreg.SetValueEx(new_key, "BatteryMonitor", 0, winreg.REG_SZ, __file__)
        else:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "BatteryMonitor")
    except:
        None

    sysTrayIcon.update(menu_options = get_menu_options())

# tries to turn off the smart plug and shutdowns the computer
def shutdown():
    global running
    running = False
    if charger_is_plugged():
        plug(False, True)
    subprocess.Popen('shutdown -s -t 0', startupinfo=startupinfo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

# tries to turn off the smart plug, pauses the battery monitor and hibernates the computer
def hibernate():
    global paused
    paused = True
    charger_plugged = charger_is_plugged()
    if charger_plugged:
        plug(False, True)
    subprocess.Popen('shutdown -h', startupinfo=startupinfo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    sl(3.5)
    paused = False

# Parses the boolean type argument
def parse_boolean_argument(arg, fallback):
    arg = arg.lower()
    if arg == "1" or arg == "true" or arg == "on" or arg == "yes":
        return True
    elif arg == "0" or arg == "false" or arg == "off" or arg == "no":
        return False
    return fallback

# Checking arguments
caller = None
init_state = None
watch = True
ipc_command = {}
argument_regex = r'--([^=\"]+)=\"?([^\"]+)'
for i, arg in enumerate(argv):
    if i == 0:
        continue
    match_result = match(argument_regex, arg, IGNORECASE)
    if (match_result):
        arg_type = match_result.groups()[0].lower()
        arg_value = match_result.groups()[1]
        if arg_type == "onexit":
            if path.exists(arg_value):
                caller = path.realpath(arg_value)
            else:
                print("Invalid argument value", f'"{arg_value}"')
        elif arg_type == "state":
            init_state = parse_boolean_argument(arg_value, init_state)
            ipc_command["state"] = init_state
            if "action" not in ipc_command:
                ipc_command["action"] = "plug"
        elif arg_type == "action":
            ipc_command["action"] = arg_value.lower()
        elif arg_type == "watch":
            watch = parse_boolean_argument(arg_value, watch)
        else:
            print("Invalid argument type", f'"{arg_type}"')
    else:
        print("Invalid argument", f'"{arg}"')

# Si no estamos en modo watch y hay un comando, intentar enviarlo a una instancia existente
if not watch and ipc_command:
    if ipc.send_command(ipc_command):
        print(f"Comando enviado a instancia existente: {ipc_command}")
        exit(0)
    else:
        print("No hay instancia existente escuchando. Ejecutando localmente.")

# Maneja comandos recibidos desde otra instancia mediante IPC
def handle_ipc_command(command):
    action = command.get("action")

    if action == "plug" and "state" in command:
        plug(command["state"], not watch)
    elif action == "shutdown":
        shutdown()
    elif action == "hibernate":
        hibernate()

# Toggles the paused state
def toggle_pause():
    global paused
    paused = not paused
    sysTrayIcon.update(menu_options = get_menu_options())
    if paused and not charger_is_plugged():
        plug(True)

def get_menu_options():
    if ping_domain:
        return (
            (f"Ping to {ping_domain}", scr_path + r'\assets\icons\web.ico', lambda systray, num: system(f'ping {ping_domain} & TIMEOUT /T 6')),
            ("Open script dir", scr_path + r'\assets\icons\folder.ico', lambda systray, num: startfile(scr_path)),
            ("Source code", scr_path + r'\assets\icons\github.ico', lambda systray, num: openlink("https://github.com/FyeCobain/BatteryMonitor")),
            ("Pause" if not paused else "Resume", scr_path + (r'\assets\icons\pausa.ico' if not paused else r'\assets\icons\play.ico'), lambda systray, num: toggle_pause()),
            ("Shutdown", scr_path + r'\assets\icons\shutdown.ico', lambda systray, num: shutdown()),
            ("Hibernate", scr_path + r'\assets\icons\clock.ico', lambda systray, num: hibernate()),
            ("Run at start", scr_path + r'\assets\icons\check.ico' if does_run_at_start() else None, lambda systray, num: toggle_run_at_start())
        )
    else:
        return (
            ("Open script dir", scr_path + r'\assets\icons\folder.ico', lambda systray, num: startfile(scr_path)),
            ("Source code", scr_path + r'\assets\icons\github.ico', lambda systray, num: openlink("https://github.com/FyeCobain/BatteryMonitor")),
            ("Pause" if not paused else "Resume", scr_path + (r'\assets\icons\pausa.ico' if not paused else r'\assets\icons\play.ico'), lambda systray, num: toggle_pause()),
            ("Shutdown", scr_path + r'\assets\icons\shutdown.ico', lambda systray, num: shutdown()),
            ("Hibernate", scr_path + r'\assets\icons\clock.ico', lambda systray, num: hibernate()),
            ("Run at start", scr_path + r'\assets\icons\check.ico' if does_run_at_start() else None, lambda systray, num: toggle_run_at_start())
        )

# Setting initial state
if init_state is not None:
    plug(init_state, not watch)

# Starting the battery monitor
if watch:
    # Login y escaneo de dispositivos antes de iniciar el monitor
    if kasa_email and kasa_password:
        kasa_login()
        if kasa_token:
            kasa_get_device_ids()
            # Solo hacer login de Tapo si hay dispositivos Tapo
            if any(device[1] for device in kasa_device_ids):
                tapo_login()

    # Iniciar servidor IPC para recibir comandos de otras instancias
    ipc.start_ipc_server(handle_ipc_command)

    sysTrayIcon = SysTrayIcon(scr_path + r'\assets\icons\plug.ico', 'Battery Monitor', menu_options = get_menu_options(), on_quit = on_closing, default_menu_index = 0)
    sysTrayIcon.start()
    start()
elif caller:
    on_closing(None)
