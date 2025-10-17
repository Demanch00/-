#!/bin/bash
# ===================================================================
# Скрипт для компиляции ОБОИХ приложений в .exe (Linux/Mac)
# ===================================================================

echo ""
echo "========================================"
echo "  Компиляция Анонимного Чата в .exe"
echo "========================================"
echo ""

# Проверка установки PyInstaller
if ! python3 -c "import PyInstaller" 2>/dev/null; then
    echo "[!] PyInstaller не установлен!"
    echo "[*] Устанавливаю PyInstaller..."
    pip3 install pyinstaller
fi

echo ""
echo "[1/2] Компиляция хост-приложения..."
echo "========================================"
pyinstaller --onefile --windowed --noupx --name="ChatHost" --add-data="utils.py:." host_app.py

if [ $? -ne 0 ]; then
    echo "[X] Ошибка при компиляции хоста!"
    exit 1
fi

echo ""
echo "[OK] ChatHost.exe создан!"
echo ""

echo "[2/2] Компиляция клиентского приложения..."
echo "========================================"
pyinstaller --onefile --windowed --noupx --name="ChatClient" --add-data="utils.py:." client_app.py

if [ $? -ne 0 ]; then
    echo "[X] Ошибка при компиляции клиента!"
    exit 1
fi

echo ""
echo "[OK] ChatClient.exe создан!"
echo ""

echo "========================================"
echo "  ВСЕ ГОТОВО!"
echo "========================================"
echo ""
echo "Файлы находятся в папке dist/"
echo ""
echo "- dist/ChatHost      (для сервера)"
echo "- dist/ChatClient    (для клиентов)"
echo ""
echo "ВАЖНО: Не забудьте настроить HOST_ADDR и HOST_PUB_B64"
echo "       в client_app.py перед компиляцией клиента!"
echo ""
