@echo off
rem video-hub 统一入口（Windows）。用法：vh info BV1xx411c7mD
setlocal
set PYTHONUTF8=1
python "%~dp0vh.py" %*
