@echo off
setlocal
cd /d "%~dp0"

python -m PyInstaller --clean --noconfirm --onefile --console --name PadRemote ^
  --hidden-import psutil ^
  --hidden-import pynvml ^
  --collect-all winrt.windows.media.control ^
  --collect-all winrt.windows.storage.streams ^
  --collect-all pycaw ^
  --collect-all comtypes ^
  --collect-all pystray ^
  --collect-all PIL ^
  --collect-all qrcode ^
  --collect-all zeroconf ^
  --collect-all PySide6 ^
  --collect-all cryptography ^
  --add-data "padstudio\data;padstudio\data" ^
  --hidden-import pystray._win32 ^
  --hidden-import PIL.ImageTk ^
  --hidden-import PIL.ImageDraw ^
  --hidden-import tkinter ^
  --hidden-import tkinter.font ^
  launcher.py
if errorlevel 1 exit /b %errorlevel%
