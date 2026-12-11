@echo off
cd /d "%~dp0"
python -m pip install --upgrade PySide6 pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name PoE2TradeAssistant --icon icon.ico ^
  --add-data "watcher.js;." --add-data "icon.png;." poe2_trade_alert.py
if errorlevel 1 goto fim
copy /Y README.md dist\PoE2TradeAssistant\ >nul
powershell -NoProfile -Command "Compress-Archive -Path 'dist\PoE2TradeAssistant' -DestinationPath 'dist\PoE2TradeAssistant-windows.zip' -Force"
echo.
echo Pronto!
echo   Para usar:      dist\PoE2TradeAssistant\PoE2TradeAssistant.exe
echo   Para os amigos: dist\PoE2TradeAssistant-windows.zip
:fim
pause
