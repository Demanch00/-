@echo off
REM ===================================================================
REM Скрипт для компиляции ОБОИХ приложений в .exe
REM ===================================================================

echo.
echo ========================================
echo   Компиляция Анонимного Чата в .exe
echo ========================================
echo.

REM Проверка установки PyInstaller
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [!] PyInstaller не установлен!
    echo [*] Устанавливаю PyInstaller...
    pip install pyinstaller
)

echo.
echo [1/2] Компиляция хост-приложения...
echo ========================================
pyinstaller --onefile --windowed --noupx --name="ChatHost" --add-data="utils.py;." host_app.py

if errorlevel 1 (
    echo [X] Ошибка при компиляции хоста!
    pause
    exit /b 1
)

echo.
echo [OK] ChatHost.exe создан!
echo.

echo [2/2] Компиляция клиентского приложения...
echo ========================================
pyinstaller --onefile --windowed --noupx --name="ChatClient" --add-data="utils.py;." client_app.py

if errorlevel 1 (
    echo [X] Ошибка при компиляции клиента!
    pause
    exit /b 1
)

echo.
echo [OK] ChatClient.exe создан!
echo.

echo ========================================
echo   ВСЕ ГОТОВО!
echo ========================================
echo.
echo Файлы находятся в папке dist\
echo.
echo - dist\ChatHost.exe      (для сервера)
echo - dist\ChatClient.exe    (для клиентов)
echo.
echo ВАЖНО: Не забудьте настроить HOST_ADDR и HOST_PUB_B64 
echo        в client_app.py перед компиляцией клиента!
echo.

pause
