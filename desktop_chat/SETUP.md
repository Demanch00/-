# ⚠️ ВАЖНО: НАСТРОЙКА ПЕРЕД КОМПИЛЯЦИЕЙ

## Шаг 1: Запустите хост и получите Host ID

```bash
python host_app.py
```

В статус-баре появится что-то вроде:
```
🔑 Host ID: Kw3mF8HYZTpxJ+l9v3QKnN2rW8oB4cXjE6hP1sA5gD0=
```

**СКОПИРУЙТЕ ЭТОТ ID!**

## Шаг 2: Настройте client_app.py

Откройте `client_app.py` и найдите эти строки (примерно строка 25-27):

```python
HOST_ADDR = ("127.0.0.1", 12345)  # ⚠️ ИЗМЕНИТЕ IP АДРЕС!
HOST_PUB_B64 = ""  # ⚠️ ВСТАВЬТЕ HOST ID СЮДА!
```

Измените на:

```python
HOST_ADDR = ("192.168.1.100", 12345)  # IP вашего сервера
HOST_PUB_B64 = "Kw3mF8HYZTpxJ+l9v3QKnN2rW8oB4cXjE6hP1sA5gD0="  # Host ID из шага 1
```

## Шаг 3: Узнайте IP адрес сервера

На компьютере где будет запущен хост:

**Windows:**
```bash
ipconfig
```
Ищите "IPv4 Address"

**Linux/Mac:**
```bash
ifconfig
```

## Шаг 4: Откройте порт в файерволе

**Windows:**
```bash
netsh advfirewall firewall add rule name="Anonymous Chat" dir=in action=allow protocol=TCP localport=12345
```

**Linux:**
```bash
sudo ufw allow 12345/tcp
```

## Шаг 5: Проверьте настройки

✅ HOST_ADDR содержит правильный IP
✅ HOST_PUB_B64 содержит Host ID
✅ Порт 12345 открыт
✅ IP адрес доступен из локальной сети

## Теперь можно компилировать!

Смотрите BUILD_INSTRUCTIONS.md

## 🌐 Для интернет-доступа

Если хотите чтобы клиенты подключались через интернет:

1. Узнайте ваш внешний IP:
   ```bash
   curl ifconfig.me
   ```

2. Настройте проброс портов на роутере:
   - Внешний порт: 12345
   - Внутренний IP: IP вашего компьютера
   - Внутренний порт: 12345

3. Используйте внешний IP в HOST_ADDR:
   ```python
   HOST_ADDR = ("123.456.789.012", 12345)  # Ваш внешний IP
   ```

## 🔒 Безопасность

⚠️ НИКОГДА НЕ ПУБЛИКУЙТЕ:
- Файл `host_private.key`
- Файл `client_private.key`
- Host ID в публичных местах

✅ МОЖНО ПУБЛИКОВАТЬ:
- Скомпилированные .exe файлы (с настроенными параметрами)
- README файлы

## Готово!

Теперь все настроено правильно и можно компилировать!
