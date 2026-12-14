@echo off
cd /d "%~dp0"
start "AICS2 Test Report Server" /B python report_server.py
start "" "http://127.0.0.1:8767/report.html"
