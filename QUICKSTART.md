# 🚀 БЫСТРАЯ ИНСТРУКЦИЯ ПО ЗАПУСКУ

## ✅ ШАГ 1: Установите зависимости

```bash
pip install PyQt5 PyNaCl cryptography requests openpyxl
```

## ✅ ШАГ 2: Запустите ХОСТ

```bash
python host_app.py
```

**СКОПИРУЙТЕ Host ID из консоли!** Он выглядит так:
```
🔑 HOST ID (скопируйте в client_app.py):
   XSGNKY6Xf0+RO+6f1665jwp+ZEzTn/GUbDTn/fqxYnTc=
```

## ✅ ШАГ 3: Настройте КЛИЕНТА

Откройте файл `client_app.py` и найдите эти строки (примерно строки 38-42):

```python
# Для локального тестирования (на одном ПК):
HOST_ADDR = ("127.0.0.1", 23456)  # localhost

# Для удаленного подключения (с другого ПК):
# HOST_ADDR = ("192.168.1.100", 23456)  # Замените на IP хоста

HOST_PUB_B64 = ""  # ВСТАВЬТЕ СЮДА Host ID!
```

**Вставьте скопированный Host ID в `HOST_PUB_B64`**

Например:
```python
HOST_PUB_B64 = "XSGNKY6Xf0+RO+6f1665jwp+ZEzTn/GUbDTn/fqxYnTc="
```

## ✅ ШАГ 4: Запустите КЛИЕНТА

```bash
python client_app.py
```

## 🎉 ГОТОВО!

Теперь вы можете отправлять зашифрованные сообщения!

---

## 🐛 Если что-то не работает:

### Ошибка "HOST_PUB_B64 не настроен"
➜ Вставьте Host ID из шага 2 в `client_app.py`

### Ошибка "Connection refused [WinError 10061]"
➜ Убедитесь, что `host_app.py` запущен

### Ошибка "Хост недоступен"
➜ Проверьте IP-адрес в `HOST_ADDR` (для тестирования используйте `127.0.0.1`)

---

## 📝 Для удаленного подключения (разные компьютеры):

1. На ПК с хостом узнайте IP:
   ```bash
   # Windows:
   ipconfig
   
   # Linux/Mac:
   ifconfig
   ```

2. В `client_app.py` замените:
   ```python
   HOST_ADDR = ("192.168.1.100", 23456)  # IP хоста
   ```

3. Откройте порт 23456 в Firewall на ПК с хостом

---

Полная документация → **README.md**
