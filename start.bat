@echo off
setlocal
cd /d "%~dp0"
title LiveSub

if not exist ".venv\Scripts\livesub.exe" (
    echo  LiveSub is not installed yet. Running install.bat first...
    call install.bat
    if not exist ".venv\Scripts\livesub.exe" exit /b 1
)

:menu
cls
echo.
echo  LiveSub - live translated subtitles on your phone
echo  ==================================================
echo.
echo   1. Try the demo (no game needed)
echo   2. Start live subtitles (English to Turkish)
echo   3. Start live subtitles (choose languages)
echo   4. Pick the subtitle area again
echo   5. Exit
echo.
set "choice="
set /p "choice=  Choose 1-5: "

if "%choice%"=="1" ".venv\Scripts\livesub.exe" demo & goto :end
if "%choice%"=="2" ".venv\Scripts\livesub.exe" run --from en --to tr & goto :end
if "%choice%"=="3" goto :custom
if "%choice%"=="4" ".venv\Scripts\livesub.exe" run --reselect & goto :end
if "%choice%"=="5" exit /b 0
goto :menu

:custom
echo.
echo  Language codes: en English, tr Turkish, es Spanish, pt Portuguese, de German,
echo                  fr French, it Italian, ru Russian, ar Arabic, ...
set /p "src=  Game subtitle language (e.g. en): "
set /p "tgt=  Language to show on your phone (e.g. tr): "
".venv\Scripts\livesub.exe" run --from %src% --to %tgt%

:end
echo.
pause
