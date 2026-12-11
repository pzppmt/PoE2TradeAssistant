@echo off
cd /d "%~dp0"
python -m pip install --upgrade PySide6
python poe2_trade_alert.py
pause
