# `Battery Monitor`

_**Version** 14.1_

A Python script for **Windows** that monitors and controls the laptop's battery percentage, optionally with a smart plug; preventing it from getting too low or too high, thus helping to extend battery life. It works as an icon in the system tray.

[![menu.png](./assets/screenshots/menu.png)](https://raw.githubusercontent.com/FyeCobain/BatteryMonitor/main/assets/screenshots/menu.png)

#### **[Source code](https://github.com/FyeCobain/BatteryMonitor)**

### Requirements
##### Windows 7+
##### **[pynput](https://pynput.readthedocs.io)**
##### **[simplesystray](https://github.com/actorpus/systrayv2)**
##### **[tplink-cloud-api](https://github.com/piekstra/tplink-cloud-api)**
```console
pip install pynput simplesystray tplink-cloud-api
```

### Usage

> To configure the script edit the _config.ini_ file

- You can set a **domain** to ping. Useful for gaming.

- If the **hibernation hotkey** is set to True, you can hibernate your computer by pressing **_Windows_ + _Insert_**.

- You can set a any number of Kasa / Tapo (TP-Link) smart plugs so that the script turns them on or off when the battery percentage falls below the minimum or exceeds the maximum allowed limit.

[![kasa_devices.png](./assets/screenshots/kasa_devices.png)](https://raw.githubusercontent.com/FyeCobain/BatteryMonitor/main/assets/screenshots/kasa_devices.png)

[![kasa_devices_config.png](./assets/screenshots/kasa_devices_config.png)](https://raw.githubusercontent.com/FyeCobain/BatteryMonitor/main/assets/screenshots/kasa_devices_config.png)

> The script will play a sound when the battery needs to be connected or disconnected.

- You can open the script and pass it the desired initial device state so the script will turn on / off the device upon startup.
Also you can pass the "watch" argument with a value of False, so the script will terminate immediately after starting.
If BatteryMonitor is already running, the command is sent to that instance.

```
# on, 1, True, Yes / off, 0, False, no
batterymonitor.pyw --state=on --watch=False
```

- You can tell a running BatteryMonitor to shut down or hibernate the computer with the "action" argument. It requires "watch" to be False.
```
# shutdown / hibernate
batterymonitor.pyw --action=hibernate --watch=False
```

- You can open the script and pass it the path to a file. Closing the script will launch that file.
```
batterymonitor.pyw --onexit="C:\LaunchOnExit.exe"
```

### Attributions    

#### Icons

[Plug icons created by Pixel perfect - Flaticon](https://www.flaticon.com/free-icons/plug)

<a href="https://www.flaticon.com/free-icons/ui" title="ui icons">Ui icons created by Yudhi Restu - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/folder" title="folder icons">Folder icons created by Freepik - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/pause-button" title="pause button icons">Pause button icons created by Anggara - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/pause" title="pause icons">Pause icons created by IYAHICON - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/off" title="off icons">Off icons created by Freepik - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/clock" title="clock icons">Clock icons created by dmitri13 - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/right" title="right icons">Right icons created by Pixel perfect - Flaticon</a>

<a href="https://www.flaticon.com/free-icons/cat" title="cat icons">Cat icons created by Dave Gandy - Flaticon</a>

#### Sounds

<a href="https://freesound.org/people/FoolBoyMedia/sounds/352650/">Piano Notification 4</a> by <a href="https://freesound.org/people/FoolBoyMedia/">FoolBoyMedia</a> | License: <a href="https://creativecommons.org/licenses/by-nc/4.0/">Attribution NonCommercial 4.0</a>

<a href="https://freesound.org/people/ricemaster/sounds/278142/">effect_notify.wav</a> by <a href="https://freesound.org/people/ricemaster/">ricemaster</a> | License: <a href="http://creativecommons.org/publicdomain/zero/1.0/">Creative Commons 0</a>
