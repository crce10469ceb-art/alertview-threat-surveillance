@echo off
REM Starts the AlertView backend with the environment that has the face stack
REM (insightface + onnxruntime). Do NOT run this from .venv-1: face matching
REM silently degrades to "Unknown" there.
setlocal
cd /d "%~dp0"
set CAMERA_SOURCE=0
"C:\Users\Aditi\Downloads\Major-Project\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000
endlocal
