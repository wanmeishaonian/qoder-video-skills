@echo off
rem bilibili-full wrapper: same as  python "%~dp0bili.py" %*
rem usage: bili.cmd status    /    bili.cmd video BV1xxx --subtitle
python "%~dp0bili.py" %*
