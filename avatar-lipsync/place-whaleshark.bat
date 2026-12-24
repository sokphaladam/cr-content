@echo off
cd /d "%~dp0"
..\.venv\Scripts\python place.py --video "E:/ShortStudio/output/20261222-234810-en-whale-sharks-dive-almost-2-km-deep-here-/video.mp4" --bird out\whaleshark_en_bird.mov --out out\whaleshark_en_streamer2.mp4 --y 1440
if errorlevel 1 pause
