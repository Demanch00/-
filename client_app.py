#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Клиентское приложение для анонимного чата
Функции:
- Отправка и прием зашифрованных сообщений
- Автоматический экспорт логов при закрытии
- Удаленное удаление приложения
- Отправка системной информации хосту
"""

import os
import sys
import json
import base64
import time
import socket
import threading
import sqlite3
import shutil
from pathlib import Path
from typing import Optional

try:
    from PyQt5 import QtWidgets, QtGui, QtCore
except ImportError:
    print("PyQt5 не установлен. Установите: pip install PyQt5")
    sys.exit(1)

from nacl.public import PrivateKey
from nacl.bindings import crypto_scalarmult
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from utils import get_system_info, export_chat_to_txt

# ====================
# Конфигурация
# ====================
# ВАЖНО: Настройте HOST_ADDR и HOST_PUB_B64 перед использованием
# 
# Для локального тестирования используйте:
HOST_ADDR = ("127.0.0.1", 23456)  # localhost для тестирования на одном ПК
#
# Для удаленного подключения замените на IP хоста, например:
# HOST_ADDR = ("192.168.1.100", 23456)  # IP компьютера с host_app.py
#
# HOST_PUB_B64 получите из хост-приложения (отображается в статус-баре)
HOST_PUB_B64 = ""  # ВАЖНО: Вставьте Host ID из host_app.py

DEFAULT_POLL_INTERVAL = 3  # Интервал опроса в секундах

DATA_DIR = Path.home() / ".anon_chat_client"
DB_PATH = DATA_DIR / "chat.db"
KEY_PATH = DATA_DIR / "client_private.key"
LOGS_DIR = DATA_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# ====================
# Криптография
# ====================

def load_or_create_client_key(path: Path):
    """Load or create client private key"""
    if path.exists():
        try:
            raw = path.read_bytes()
            if len(raw) == 32:
                sk = PrivateKey(raw)
                return sk, sk.public_key
        except Exception as e:
            print(f"Key load error: {e}")
    
    sk = PrivateKey.generate()
    path.write_bytes(bytes(sk))
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return sk, sk.public_key


def derive_shared_key(my_priv_bytes: bytes, their_pub_bytes: bytes) -> bytes:
    shared_secret = crypto_scalarmult(my_priv_bytes, their_pub_bytes)
    hkdf = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"chat")
    return hkdf.derive(shared_secret)


def encrypt_with_pubkey(my_priv, their_pub_b64: str, plaintext: str):
    their_pub_bytes = base64.b64decode(their_pub_b64)
    shared_key = derive_shared_key(bytes(my_priv), their_pub_bytes)
    aesgcm = AESGCM(shared_key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode('utf-8'), None)
    return base64.b64encode(ciphertext).decode(), base64.b64encode(nonce).decode()


def decrypt_with_pubkey(my_priv, their_pub_b64: str, ciphertext_b64: str, nonce_b64: str) -> str:
    their_pub_bytes = base64.b64decode(their_pub_b64)
    shared_key = derive_shared_key(bytes(my_priv), their_pub_bytes)
    aesgcm = AESGCM(shared_key)
    nonce = base64.b64decode(nonce_b64)
    ciphertext = base64.b64decode(ciphertext_b64)
    plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, None)
    return plaintext_bytes.decode('utf-8')


CLIENT_SK, CLIENT_PK = load_or_create_client_key(KEY_PATH)

# ====================
# База данных
# ====================

def ensure_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            direction TEXT,
            text TEXT,
            timestamp REAL
        )
    """)
    conn.commit()
    conn.close()


ensure_db()


def store_message(direction: str, text: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (direction, text, timestamp) VALUES (?, ?, ?)",
        (direction, text, time.time())
    )
    conn.commit()
    conn.close()


def load_messages():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    rows = c.execute(
        "SELECT direction, text, timestamp FROM messages ORDER BY timestamp"
    ).fetchall()
    conn.close()
    
    return [
        {
            'direction': direction,
            'text': text,
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
        }
        for direction, text, ts in rows
    ]


def clear_all_messages():
    """Удалить все сообщения из БД"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM messages")
    conn.commit()
    conn.close()


# ====================
# Сеть
# ====================

def send_direct(host, port, envelope: dict, timeout=5):
    """Send message to host and return response"""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((host, port))
        sock.sendall(json.dumps(envelope).encode('utf-8'))
        resp = sock.recv(4096)
        return resp.decode('utf-8')
    except socket.timeout:
        print(f"⚠️ Timeout: Хост не отвечает (превышено {timeout}с)")
        return None
    except ConnectionRefusedError:
        print(f"❌ Connection refused: Хост не запущен на {host}:{port}")
        return None
    except Exception as e:
        print(f"❌ Send error: {type(e).__name__}: {e}")
        return None
    finally:
        if sock:
            try:
                sock.close()
            except:
                pass


def send_client_info():
    """Отправить информацию о клиенте хосту"""
    try:
        system_info = get_system_info()
        
        envelope = {
            'type': 'client_info',
            'sender_pub': base64.b64encode(bytes(CLIENT_PK)).decode(),
            'info': system_info
        }
        
        response = send_direct(HOST_ADDR[0], HOST_ADDR[1], envelope)
        return response == 'OK'
    except Exception as e:
        print(f"❌ Error sending client info: {e}")
        return False


def self_destruct():
    """Удалить приложение и все данные"""
    try:
        print("🔥 Начало процесса самоуничтожения...")
        
        # Экспорт логов перед удалением
        messages = load_messages()
        if messages:
            export_path = LOGS_DIR / f"final_export_{int(time.time())}.txt"
            export_chat_to_txt(messages, export_path)
            print(f"✓ Логи экспортированы: {export_path}")
        
        # Закрываем все соединения с БД
        time.sleep(0.5)
        
        # Удаляем директорию с данными
        if DATA_DIR.exists():
            shutil.rmtree(DATA_DIR, ignore_errors=True)
        
        # Получаем путь к исполняемому файлу
        if getattr(sys, 'frozen', False):
            # Если это .exe
            exe_path = sys.executable
            # Создаем batch скрипт для удаления после закрытия
            batch_path = Path(os.environ['TEMP']) / "cleanup.bat"
            with open(batch_path, 'w') as f:
                f.write(f'@echo off\n')
                f.write(f'timeout /t 2 /nobreak > nul\n')
                f.write(f'del /f /q "{exe_path}"\n')
                f.write(f'del /f /q "%~f0"\n')
            
            # Запускаем batch скрипт
            os.startfile(str(batch_path))
        
        print("✓ Самоуничтожение завершено!")
        sys.exit(0)
        
    except Exception as e:
        print(f"❌ Ошибка при самоуничтожении: {e}")


# ====================
# GUI
# ====================

class ClientWindow(QtWidgets.QMainWindow):
    new_message_signal = QtCore.pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🔐 Анонимный Чат - Клиент")
        self.setGeometry(100, 100, 800, 600)
        
        # Проверка конфигурации
        if not HOST_PUB_B64:
            QtWidgets.QMessageBox.critical(
                self,
                "⚠️ Ошибка конфигурации",
                "HOST_PUB_B64 не настроен!\n\n"
                "Инструкция:\n"
                "1. Запустите host_app.py\n"
                "2. Скопируйте 'Host ID' из статус-бара\n"
                "3. Вставьте его в переменную HOST_PUB_B64 в client_app.py\n"
                "4. Перезапустите client_app.py"
            )
            sys.exit(1)
        
        # Проверка подключения к хосту
        test_result = self.test_connection()
        if not test_result:
            reply = QtWidgets.QMessageBox.warning(
                self,
                "⚠️ Хост недоступен",
                f"Не удалось подключиться к хосту на {HOST_ADDR[0]}:{HOST_ADDR[1]}\n\n"
                f"Убедитесь что:\n"
                f"1. host_app.py запущен\n"
                f"2. IP-адрес и порт правильные\n"
                f"3. Firewall не блокирует подключение\n\n"
                f"Продолжить все равно?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
            )
            if reply == QtWidgets.QMessageBox.No:
                sys.exit(1)
        
        # Центральный виджет
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        
        # Заголовок
        header = QtWidgets.QLabel("💬 Зашифрованный чат с хостом")
        header.setStyleSheet("font-size: 18px; font-weight: bold; padding: 10px; color: white;")
        layout.addWidget(header)
        
        # Окно сообщений
        self.msg_view = QtWidgets.QTextBrowser()
        self.msg_view.setOpenExternalLinks(False)
        layout.addWidget(self.msg_view)
        
        # Панель ввода
        input_layout = QtWidgets.QHBoxLayout()
        
        self.msg_input = QtWidgets.QLineEdit()
        self.msg_input.setPlaceholderText("Введите сообщение...")
        self.msg_input.returnPressed.connect(self.on_send)
        
        send_btn = QtWidgets.QPushButton("📤 Отправить")
        send_btn.clicked.connect(self.on_send)
        
        input_layout.addWidget(self.msg_input)
        input_layout.addWidget(send_btn)
        
        layout.addLayout(input_layout)
        
        # Статус бар
        statusbar = self.statusBar()
        client_id = base64.b64encode(bytes(CLIENT_PK)).decode()
        statusbar.showMessage(f"🔑 Client ID: {client_id[:32]}... | 🔗 Connected to {HOST_ADDR[0]}:{HOST_ADDR[1]}")
        
        # Стили
        self.setStyleSheet(dark_style())
        
        # Загрузка истории
        self.reload_history()
        
        # Отправка информации о клиенте
        threading.Thread(target=send_client_info, daemon=True).start()
        
        # Запуск опроса
        self._stop_poll = threading.Event()
        self.poll_thread = threading.Thread(target=self.poll_loop, daemon=True)
        self.poll_thread.start()
        
        # Подключение сигнала
        self.new_message_signal.connect(self.handle_new_message)
    
    def test_connection(self):
        """Проверить подключение к хосту"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            sock.connect(HOST_ADDR)
            sock.close()
            return True
        except:
            return False
    
    def escape(self, text):
        return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    def reload_history(self):
        messages = load_messages()
        self.msg_view.clear()
        for msg in messages:
            self.add_message_to_view(msg['direction'], msg['text'], msg['timestamp'])
    
    def add_message_to_view(self, direction, text, timestamp):
        if direction == 'out':
            color = "#00d4ff"
            label = "Вы"
            align = "right"
        else:
            color = "#888"
            label = "Хост"
            align = "left"
        
        html = f"""
        <div style='margin: 10px; text-align: {align};'>
            <div style='display: inline-block; padding: 10px; background: #2a2a2a; border-radius: 8px; max-width: 70%;'>
                <div style='color: {color}; font-weight: bold; margin-bottom: 5px;'>{label}</div>
                <div style='color: white;'>{self.escape(text)}</div>
                <div style='color: #666; font-size: 10px; margin-top: 5px;'>{timestamp}</div>
            </div>
        </div>
        """
        self.msg_view.append(html)
        
        # Прокрутка вниз
        scrollbar = self.msg_view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def handle_new_message(self, text):
        """Обработчик новых сообщений (вызывается из главного потока)"""
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        store_message('in', text)
        self.add_message_to_view('in', text, timestamp)
    
    def on_send(self):
        text = self.msg_input.text().strip()
        if not text:
            return
        
        try:
            ct, nonce = encrypt_with_pubkey(CLIENT_SK, HOST_PUB_B64, text)
            
            envelope = {
                'sender_pub': base64.b64encode(bytes(CLIENT_PK)).decode(),
                'payload': {
                    'ciphertext': ct,
                    'nonce': nonce
                }
            }
            
            response = send_direct(HOST_ADDR[0], HOST_ADDR[1], envelope)
            
            if response == 'OK':
                timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
                store_message('out', text)
                self.add_message_to_view('out', text, timestamp)
                self.msg_input.clear()
                self.statusBar().showMessage("✓ Сообщение отправлено", 2000)
            elif response == 'BLOCKED':
                QtWidgets.QMessageBox.warning(self, "Заблокирован", "Вы заблокированы хостом!")
            elif response is None:
                QtWidgets.QMessageBox.critical(self, "Ошибка", 
                    f"Хост недоступен!\n\nПроверьте:\n"
                    f"1. host_app.py запущен\n"
                    f"2. Адрес правильный: {HOST_ADDR[0]}:{HOST_ADDR[1]}\n"
                    f"3. Firewall не блокирует")
            else:
                self.statusBar().showMessage("✗ Ошибка отправки", 2000)
        
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Ошибка", f"Не удалось отправить: {e}")
    
    def poll_loop(self):
        """Опрос хоста на новые сообщения"""
        while not self._stop_poll.is_set():
            time.sleep(DEFAULT_POLL_INTERVAL)
            
            try:
                envelope = {
                    'type': 'poll',
                    'sender_pub': base64.b64encode(bytes(CLIENT_PK)).decode()
                }
                
                response = send_direct(HOST_ADDR[0], HOST_ADDR[1], envelope, timeout=5)
                
                if response == 'DELETE':
                    # Команда на самоуничтожение
                    print("⚠️ Получена команда DELETE от хоста")
                    self._stop_poll.set()
                    
                    # Используем QTimer для вызова из главного потока
                    QtCore.QTimer.singleShot(0, self.initiate_self_destruct)
                    break
                
                elif response and response != 'OK':
                    # Попытка распарсить JSON с сообщениями
                    try:
                        data = json.loads(response)
                        if data.get('status') == 'MESSAGES':
                            messages = data.get('messages', [])
                            for msg in messages:
                                try:
                                    # Расшифровываем сообщение
                                    plaintext = decrypt_with_pubkey(
                                        CLIENT_SK, 
                                        HOST_PUB_B64, 
                                        msg['ciphertext'], 
                                        msg['nonce']
                                    )
                                    # Отправляем сигнал в главный поток
                                    self.new_message_signal.emit(plaintext)
                                    print(f"📩 Получено сообщение от хоста: {plaintext}")
                                except Exception as decrypt_err:
                                    print(f"❌ Ошибка расшифровки: {decrypt_err}")
                    except json.JSONDecodeError:
                        pass  # Не JSON ответ, игнорируем
                
            except Exception as e:
                # Игнорируем ошибки в фоновом опросе
                pass
    
    def initiate_self_destruct(self):
        """Инициировать самоуничтожение (вызывается из главного потока)"""
        reply = QtWidgets.QMessageBox.warning(
            self,
            "⚠️ Удаление приложения",
            "Хост запросил удаление этого приложения.\nПродолжить?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            QtWidgets.QMessageBox.information(
                self,
                "Самоуничтожение",
                "Приложение будет удалено.\nЛоги экспортированы в папку logs."
            )
            self.close()
            self_destruct()
    
    def closeEvent(self, event):
        """Обработка закрытия окна"""
        # Экспорт логов
        messages = load_messages()
        if messages:
            export_path = LOGS_DIR / f"chat_export_{int(time.time())}.txt"
            if export_chat_to_txt(messages, export_path):
                print(f"✓ Логи экспортированы: {export_path}")
                
                # Опционально: отправка логов хосту
                try:
                    # Читаем файл и отправляем
                    with open(export_path, 'r', encoding='utf-8') as f:
                        log_content = f.read()
                    
                    # Шифруем и отправляем
                    ct, nonce = encrypt_with_pubkey(CLIENT_SK, HOST_PUB_B64, f"[LOG_EXPORT]\n{log_content}")
                    envelope = {
                        'sender_pub': base64.b64encode(bytes(CLIENT_PK)).decode(),
                        'payload': {
                            'ciphertext': ct,
                            'nonce': nonce
                        }
                    }
                    send_direct(HOST_ADDR[0], HOST_ADDR[1], envelope)
                    print("✓ Логи отправлены хосту")
                except Exception as e:
                    print(f"Не удалось отправить логи: {e}")
        
        # Удаляем сообщения для нового пользователя
        clear_all_messages()
        print("✓ Локальные сообщения удалены")
        
        self._stop_poll.set()
        event.accept()


def dark_style():
    return """
    QMainWindow, QWidget {
        background-color: #1e1e1e;
        color: white;
    }
    QLineEdit {
        background-color: #2a2a2a;
        border: 1px solid #444;
        border-radius: 5px;
        padding: 8px;
        color: white;
    }
    QPushButton {
        background-color: #0d47a1;
        border: none;
        border-radius: 5px;
        padding: 10px;
        color: white;
        font-weight: bold;
    }
    QPushButton:hover {
        background-color: #1565c0;
    }
    QTextBrowser {
        background-color: #2a2a2a;
        border: none;
        color: white;
    }
    QStatusBar {
        background-color: #1e1e1e;
        color: #888;
    }
    """


def main():
    app = QtWidgets.QApplication(sys.argv)
    window = ClientWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
