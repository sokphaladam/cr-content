@echo off
cd /d "%~dp0"
..\.venv\Scripts\python place.py --video "E:\ShortStudio\output\20261216-010743-km-video\video.mp4" --bird out\mantis_km_bird.mov --out out\mantis_km_streamer.mp4
if errorlevel 1 pause
