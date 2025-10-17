# 📝 ИНСТРУКЦИЯ ПО КОМПИЛЯЦИИ В .EXE

## Подготовка

### 1. Установите Python 3.8+
Скачайте с https://www.python.org/downloads/

### 2. Установите зависимости

```bash
cd desktop_chat
pip install -r requirements.txt
pip install pyinstaller
```

## Компиляция хост-приложения

### Простая версия (один файл):

```bash
pyinstaller --onefile --name="ChatHost" host_app.py
```

### С иконкой и без консоли:

```bash
pyinstaller --onefile --windowed --name="ChatHost" --icon=icon.ico host_app.py
```

### Полная версия (рекомендуется):

```bash
pyinstaller --onefile --windowed --noupx --name="ChatHost" --add-data="utils.py;." host_app.py
```

## Компиляция клиент-приложения

### Простая версия:

```bash
pyinstaller --onefile --name="ChatClient" client_app.py
```

### С иконкой и без консоли:

```bash
pyinstaller --onefile --windowed --name="ChatClient" --icon=icon.ico client_app.py
```

### Полная версия (рекомендуется):

```bash
pyinstaller --onefile --windowed --noupx --name="ChatClient" --add-data="utils.py;." client_app.py
```

## Опции PyInstaller

| Опция | Описание |
|-------|----------|
| `--onefile` | Создать один .exe файл |
| `--windowed` | Без консоли (только GUI) |
| `--noupx` | Не использовать UPX (меньше детекций антивируса) |
| `--icon=icon.ico` | Добавить иконку |
| `--name="Name"` | Имя выходного файла |
| `--add-data` | Добавить дополнительные файлы |

## После компиляции

Файлы будут в папке `dist/`:

```
dist/
├── ChatHost.exe      # Хост-приложение
└── ChatClient.exe    # Клиент-приложение
```

## Создание spec файла (для продвинутых)

### host_app.spec:

```python
# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['host_app.py'],
    pathex=[],
    binaries=[],
    datas=[('utils.py', '.')],
    hiddenimports=['PyQt5', 'nacl', 'cryptography', 'openpyxl'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ChatHost',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico'
)
```

Компиляция через spec:
```bash
pyinstaller host_app.spec
```

## Решение проблем

### Проблема: Антивирус блокирует .exe

**Решение 1:** Используйте `--noupx`
```bash
pyinstaller --onefile --windowed --noupx --name="ChatClient" client_app.py
```

**Решение 2:** Добавьте в исключения антивируса

**Решение 3:** Подпишите .exe цифровой подписью

### Проблема: Ошибка "Failed to execute script"

**Решение:** Компилируйте без `--windowed` чтобы увидеть ошибку:
```bash
pyinstaller --onefile --name="ChatClient" client_app.py
```

### Проблема: Большой размер .exe

**Решение:** Используйте виртуальное окружение:
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pyinstaller --onefile client_app.py
```

### Проблема: PyQt5 не находится

**Решение:** Явно добавьте в hiddenimports:
```bash
pyinstaller --onefile --hidden-import="PyQt5" client_app.py
```

## Тестирование .exe

1. Скопируйте `ChatHost.exe` на чистый компьютер (без Python)
2. Запустите и проверьте работу
3. Проверьте создание файлов в `~/.anon_chat_host/`
4. То же самое для `ChatClient.exe`

## Распространение

### Вариант 1: Отдельные файлы
Отдайте клиентам только `ChatClient.exe`

### Вариант 2: Установщик (Inno Setup)

Создайте установщик с помощью Inno Setup:
https://jrsoftware.org/isinfo.php

### Вариант 3: Архив
```bash
zip AnonymousChat.zip ChatClient.exe README.md
```

## Обфускация кода (опционально)

Для защиты исходного кода:

```bash
pip install pyarmor
pyarmor pack --onefile client_app.py
```

## Минимизация размера

1. Используйте виртуальное окружение
2. Установите только необходимые зависимости
3. Используйте UPX (но антивирус может детектировать)
4. Исключите ненужные модули:

```bash
pyinstaller --onefile --exclude-module matplotlib --exclude-module numpy client_app.py
```

## Контрольный список перед релизом

- [ ] Все зависимости установлены
- [ ] HOST_ADDR и HOST_PUB_B64 настроены в client_app.py
- [ ] Компиляция без ошибок
- [ ] Тестирование на чистой системе
- [ ] Проверка антивирусом (VirusTotal)
- [ ] Работает геолокация
- [ ] Работает экспорт логов
- [ ] Работает удаленное удаление
- [ ] XLS файл создается корректно

## Готово! 🎉

Теперь у вас есть два .exe файла:
- `ChatHost.exe` - для сервера
- `ChatClient.exe` - для клиентов

Можно распространять!
