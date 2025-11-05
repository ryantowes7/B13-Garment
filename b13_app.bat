@echo off
REM Jalankan Flask app
start cmd /k python app.py

REM Tunggu sebentar agar server sempat berjalan
timeout /t 2 >nul

REM Buka halaman web app di browser default
start http://localhost:5000