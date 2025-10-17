#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Хост-приложение для анонимного чата
Функции:
- Прием и отправка зашифрованных сообщений
- Логирование подключений в XLS
- Геолокация клиентов
- Удаленное удаление клиентского приложения
- Блокировка пользователей
"""

import os
import sys
import json
import base64
import time
import threading
import socket
import sqlite3
import traceback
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

from utils import get_geolocation, get_system_info, HostLogger, export_chat_to_txt

# ====================
# Конфигурация
# ====================
LISTEN_ADDR = "0.0.0.0"  # Слушаем на всех интерфейсах
LISTEN_PORT = 23456
BUFFER_SIZE = 4096
DEFAULT_POLL_INTERVAL = 3  # Интервал опроса клиента (для информации)

DATA_DIR = Path.home() / ".anon_chat_host"
DB_PATH = DATA_DIR / "chat.db"
KEY_PATH = DATA_DIR / "host_private.key"
LOG_DIR = DATA_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ====================
# Криптография
# ====================

def load_or_create_keypair(path: Path):
    """Load or create host private key"""
    if path.exists():
        try:
            raw = path.read_bytes()
            if len(raw) == 32:
                sk = PrivateKey(raw)
                return sk, sk.public_key
        except Exception as e:
            print(f"⚠️ Key load error: {e}")
    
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


SK, PK = load_or_create_keypair(KEY_PATH)

# ====================
# База данных
# ====================

def ensure_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Таблица пользователей
    c.execute("""
        CREATE TABLE IF NOT EXISTS peers (
            pub_b64 TEXT PRIMARY KEY,
            name TEXT,
            ip_address TEXT,
            geo_location TEXT,
            username TEXT,
            last_seen REAL,
            mark_delete INTEGER DEFAULT 0,
            blocked INTEGER DEFAULT 0
        )
    """)
    
    # Таблица сообщений
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            peer_pub TEXT,
            direction TEXT,
            ciphertext TEXT,
            nonce TEXT,
            timestamp REAL
        )
    """)
    
    conn.commit()
    conn.close()


ensure_db()


def store_peer(pub_b64: str, name: str, ip: str = "", geo_location: str = "", username: str = ""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO peers (pub_b64, name, ip_address, geo_location, username, last_seen, blocked)
        VALUES (?, ?, ?, ?, ?, ?, 0)
        ON CONFLICT(pub_b64) DO UPDATE SET
            name=excluded.name,
            ip_address=excluded.ip_address,
            geo_location=excluded.geo_location,
            username=excluded.username,
            last_seen=excluded.last_seen
    """, (pub_b64, name, ip, geo_location, username, time.time()))
    conn.commit()
    conn.close()


def mark_peer_for_deletion(pub_b64: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE peers SET mark_delete=1 WHERE pub_b64=?", (pub_b64,))
    conn.commit()
    conn.close()


def block_peer(pub_b64: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE peers SET blocked=1 WHERE pub_b64=?", (pub_b64,))
    conn.commit()
    conn.close()


def unblock_peer(pub_b64: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE peers SET blocked=0 WHERE pub_b64=?", (pub_b64,))
    conn.commit()
    conn.close()


def clear_delete_flag(pub_b64: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE peers SET mark_delete=0 WHERE pub_b64=?", (pub_b64,))
    conn.commit()
    conn.close()


def store_message(peer_pub_b64: str, direction: str, ciphertext: str, nonce: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (peer_pub, direction, ciphertext, nonce, timestamp) VALUES (?,?,?,?,?)",
        (peer_pub_b64, direction, ciphertext, nonce, time.time())
    )
    conn.commit()
    conn.close()


def get_messages(pub_b64: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    rows = c.execute(
        "SELECT direction, ciphertext, nonce, timestamp FROM messages WHERE peer_pub=? ORDER BY timestamp",
        (pub_b64,)
    ).fetchall()
    conn.close()
    
    result = []
    for direction, ct, nonce, ts in rows:
        try:
            plaintext = decrypt_with_pubkey(SK, pub_b64, ct, nonce)
            result.append({
                'direction': direction,
                'text': plaintext,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
            })
        except Exception as e:
            result.append({
                'direction': direction,
                'text': f"<decrypt error: {e}>",
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
            })
    return result


def get_all_peers():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    rows = c.execute(
        "SELECT pub_b64, name, ip_address, geo_location, username, last_seen, blocked FROM peers ORDER BY last_seen DESC"
    ).fetchall()
    conn.close()
    return rows


# ====================
# Сервер
# ====================

# Глобальный логгер
host_logger = HostLogger(LOG_DIR)


def handle_conn(conn, addr):
    """Обработка входящего подключения"""
    try:
        # Получение данных
        data = conn.recv(BUFFER_SIZE)
        if not data:
            print(f"⚠️ [{addr[0]}] Пустое подключение")
            conn.close()
            return
        
        # Парсинг JSON
        try:
            envelope = json.loads(data.decode('utf-8'))
        except json.JSONDecodeError as e:
            print(f"❌ [{addr[0]}] JSON decode error: {e}")
            print(f"   Raw data: {data[:100]}")
            conn.send(b'ERR')
            conn.close()
            return
        
        sender_pub = envelope.get('sender_pub')
        
        if not sender_pub:
            print(f"❌ [{addr[0]}] Missing sender_pub")
            conn.send(b'ERR')
            conn.close()
            return
        
        # Проверяем блокировку
        db_conn = sqlite3.connect(DB_PATH)
        c = db_conn.cursor()
        blocked = c.execute("SELECT blocked FROM peers WHERE pub_b64=?", (sender_pub,)).fetchone()
        db_conn.close()
        
        if blocked and blocked[0] == 1:
            print(f"🚫 [{addr[0]}] Blocked user attempted connection: {sender_pub[:16]}...")
            conn.send(b'BLOCKED')
            conn.close()
            return
        
        # Обработка poll запроса
        if envelope.get('type') == 'poll':
            db_conn = sqlite3.connect(DB_PATH)
            c = db_conn.cursor()
            mark = c.execute("SELECT mark_delete FROM peers WHERE pub_b64=?", (sender_pub,)).fetchone()
            
            # Проверка команды удаления
            if mark and mark[0] == 1:
                print(f"🗑️ [{addr[0]}] Sending DELETE command to {sender_pub[:16]}...")
                conn.send(b'DELETE')
                db_conn.close()
                clear_delete_flag(sender_pub)
                conn.close()
                return
            
            # Получаем непрочитанные исходящие сообщения для этого клиента
            messages = c.execute(
                "SELECT id, ciphertext, nonce FROM messages WHERE peer_pub=? AND direction='out' ORDER BY timestamp LIMIT 10",
                (sender_pub,)
            ).fetchall()
            db_conn.close()
            
            if messages:
                # Отправляем сообщения клиенту
                response_data = {
                    'status': 'MESSAGES',
                    'messages': [
                        {
                            'id': msg_id,
                            'ciphertext': ct,
                            'nonce': nonce
                        }
                        for msg_id, ct, nonce in messages
                    ]
                }
                conn.send(json.dumps(response_data).encode('utf-8'))
                print(f"📤 [{addr[0]}] Sent {len(messages)} message(s) to {sender_pub[:16]}...")
            else:
                conn.send(b'OK')
            
            conn.close()
            return
        
        # Обработка информации о клиенте
        if envelope.get('type') == 'client_info':
            client_info = envelope.get('info', {})
            username = client_info.get('username', 'Unknown')
            
            # Геолокация
            ip = addr[0]
            # Для localhost не делаем запрос геолокации
            if ip in ['127.0.0.1', 'localhost', '::1']:
                geo_info = {
                    'full_location': 'localhost',
                    'city': 'Local',
                    'region': 'Local',
                    'country': 'Local',
                    'isp': 'Local',
                    'timezone': 'Local'
                }
            else:
                geo_info = get_geolocation(ip)
            
            # Сохраняем в БД
            store_peer(
                sender_pub,
                username,
                ip,
                geo_info.get('full_location', 'Unknown'),
                username
            )
            
            # Логируем в XLS
            host_logger.log_connection(ip, sender_pub, username, geo_info)
            
            print(f"✅ [{ip}] Client connected: {username} from {geo_info.get('full_location', 'Unknown')}")
            
            conn.send(b'OK')
            conn.close()
            return
        
        # Обработка сообщения
        payload = envelope.get('payload')
        if not payload:
            print(f"❌ [{addr[0]}] Missing payload")
            conn.send(b'ERR')
            conn.close()
            return
        
        ct = payload.get('ciphertext')
        nonce = payload.get('nonce')
        
        if not ct or not nonce:
            print(f"❌ [{addr[0]}] Missing ciphertext or nonce")
            conn.send(b'ERR')
            conn.close()
            return
        
        # Расшифровываем
        try:
            plaintext = decrypt_with_pubkey(SK, sender_pub, ct, nonce)
            store_message(sender_pub, 'in', ct, nonce)
            
            print(f"\n📨 [СООБЩЕНИЕ ОТ {sender_pub[:16]}...]: {plaintext}")
            
            conn.send(b'OK')
            conn.close()
        except Exception as decrypt_err:
            print(f"❌ [{addr[0]}] Decryption error: {decrypt_err}")
            conn.send(b'ERR')
            conn.close()
            return
        
    except Exception as e:
        print(f"❌ Handle error from {addr}:")
        print(f"   Error type: {type(e).__name__}")
        print(f"   Error message: {e}")
        print(f"   Traceback:")
        traceback.print_exc()
        try:
            conn.send(b'ERR')
            conn.close()
        except:
            pass


class ServerThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.running = True
        self.server_socket = None
    
    def run(self):
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((LISTEN_ADDR, LISTEN_PORT))
            self.server_socket.listen(5)
            print(f"✅ Server listening on {LISTEN_ADDR}:{LISTEN_PORT}")
            
            while self.running:
                try:
                    self.server_socket.settimeout(1.0)  # Timeout для возможности остановки
                    try:
                        conn, addr = self.server_socket.accept()
                        threading.Thread(target=handle_conn, args=(conn, addr), daemon=True).start()
                    except socket.timeout:
                        continue
                except Exception as e:
                    if self.running:
                        print(f'❌ Accept error: {e}')
                        time.sleep(1)
        except Exception as e:
            print(f'❌ Server error: {e}')
            traceback.print_exc()
    
    def stop(self):
        """Остановить сервер"""
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass


# ====================
# GUI
# ====================

class ChatItemWidget(QtWidgets.QWidget):
    def __init__(self, name, subtitle, pub_key, ip, geo, blocked):
        super().__init__()
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(10, 5, 10, 5)
        
        # Информация
        info_layout = QtWidgets.QVBoxLayout()
        
        # Имя + статус
        name_label = QtWidgets.QLabel(name)
        name_label.setStyleSheet("font-weight: bold; font-size: 14px; color: white;")
        
        # Геолокация + IP
        geo_label = QtWidgets.QLabel(f"🌍 {geo}")
        geo_label.setStyleSheet("font-size: 11px; color: #00d4ff;")
        
        ip_label = QtWidgets.QLabel(f"📍 IP: {ip}")
        ip_label.setStyleSheet("font-size: 10px; color: #888;")
        
        # Статус блокировки
        if blocked:
            blocked_label = QtWidgets.QLabel("⛔ BLOCKED")
            blocked_label.setStyleSheet("font-size: 10px; color: red; font-weight: bold;")
            info_layout.addWidget(blocked_label)
        
        info_layout.addWidget(name_label)
        info_layout.addWidget(geo_label)
        info_layout.addWidget(ip_label)
        info_layout.addStretch()
        
        layout.addLayout(info_layout)
        layout.addStretch()
        
        self.setLayout(layout)
        self.pub_key = pub_key


class HostWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🔒 Анонимный Чат - Хост")
        self.setGeometry(100, 100, 1200, 700)
        
        self.selected_peer = None
        
        # Главный виджет
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main_layout = QtWidgets.QHBoxLayout(central)
        
        # ===== Левая панель =====
        left_panel = QtWidgets.QWidget()
        left_panel.setFixedWidth(400)
        left_layout = QtWidgets.QVBoxLayout(left_panel)
        
        # Заголовок
        header_label = QtWidgets.QLabel("👥 Подключенные клиенты")
        header_label.setStyleSheet("font-size: 16px; font-weight: bold; color: white; padding: 10px;")
        left_layout.addWidget(header_label)
        
        # Поиск
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("🔍 Поиск...")
        left_layout.addWidget(self.search)
        
        # Список клиентов
        self.chat_list = QtWidgets.QListWidget()
        self.chat_list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.chat_list.customContextMenuRequested.connect(self.show_context_menu)
        self.chat_list.itemClicked.connect(self.on_chat_selected)
        left_layout.addWidget(self.chat_list)
        
        # Кнопка обновления
        refresh_btn = QtWidgets.QPushButton("🔄 Обновить")
        refresh_btn.clicked.connect(self.refresh_chat_list)
        left_layout.addWidget(refresh_btn)
        
        main_layout.addWidget(left_panel)
        
        # ===== Правая панель =====
        right_panel = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_panel)
        
        # Заголовок чата
        self.chat_header = QtWidgets.QLabel("Выберите чат")
        self.chat_header.setStyleSheet("font-size: 16px; font-weight: bold; padding: 10px; color: white;")
        right_layout.addWidget(self.chat_header)
        
        # Окно сообщений
        self.msg_view = QtWidgets.QTextBrowser()
        self.msg_view.setOpenExternalLinks(False)
        right_layout.addWidget(self.msg_view)
        
        # Панель ввода
        input_layout = QtWidgets.QHBoxLayout()
        self.msg_input = QtWidgets.QLineEdit()
        self.msg_input.setPlaceholderText("Введите сообщение...")
        self.msg_input.returnPressed.connect(self.on_send)
        
        send_btn = QtWidgets.QPushButton("📤 Отправить")
        send_btn.clicked.connect(self.on_send)
        
        input_layout.addWidget(self.msg_input)
        input_layout.addWidget(send_btn)
        right_layout.addLayout(input_layout)
        
        main_layout.addWidget(right_panel)
        
        # Статус бар
        statusbar = self.statusBar()
        host_id = base64.b64encode(bytes(PK)).decode()
        statusbar.showMessage(f"🔑 Host ID: {host_id} | 🟢 Listening on {LISTEN_ADDR}:{LISTEN_PORT}")
        
        # Стили
        self.setStyleSheet(dark_style())
        
        # Запуск сервера
        self.server_thread = ServerThread()
        self.server_thread.start()
        
        # Загрузка чатов
        self.refresh_chat_list()
    
    def show_context_menu(self, position):
        item = self.chat_list.itemAt(position)
        if not item:
            return
        
        widget = self.chat_list.itemWidget(item)
        if not widget:
            return
        
        menu = QtWidgets.QMenu()
        
        # Проверяем статус блокировки
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        blocked = c.execute("SELECT blocked FROM peers WHERE pub_b64=?", (widget.pub_key,)).fetchone()
        conn.close()
        
        is_blocked = blocked and blocked[0] == 1
        
        if is_blocked:
            unblock_action = menu.addAction("✅ Разблокировать")
            unblock_action.triggered.connect(lambda: self.unblock_peer(widget.pub_key))
        else:
            block_action = menu.addAction("⛔ Блокировать")
            block_action.triggered.connect(lambda: self.block_peer(widget.pub_key))
        
        delete_app_action = menu.addAction("🗑️ Удалить приложение клиента")
        delete_app_action.triggered.connect(lambda: self.delete_client_app(widget.pub_key))
        
        clear_action = menu.addAction("🧹 Очистить локальные сообщения")
        clear_action.triggered.connect(lambda: self.clear_local_messages(widget.pub_key))
        
        menu.exec_(self.chat_list.viewport().mapToGlobal(position))
    
    def block_peer(self, pub_key):
        reply = QtWidgets.QMessageBox.question(
            self,
            'Блокировка',
            'Заблокировать этого пользователя?',
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            block_peer(pub_key)
            host_logger.update_status(pub_key, "Blocked")
            self.refresh_chat_list()
            QtWidgets.QMessageBox.information(self, 'Готово', 'Пользователь заблокирован!')
    
    def unblock_peer(self, pub_key):
        unblock_peer(pub_key)
        host_logger.update_status(pub_key, "Unblocked")
        self.refresh_chat_list()
        QtWidgets.QMessageBox.information(self, 'Готово', 'Пользователь разблокирован!')
    
    def delete_client_app(self, pub_key):
        reply = QtWidgets.QMessageBox.warning(
            self,
            '⚠️ Удаление приложения',
            'Вы уверены, что хотите удалить приложение на компьютере клиента?\nЭто действие нельзя отменить!',
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            mark_peer_for_deletion(pub_key)
            host_logger.update_status(pub_key, "Marked for deletion")
            QtWidgets.QMessageBox.information(
                self,
                'Готово',
                'Команда удаления отправлена!\nПриложение будет удалено при следующем подключении клиента.'
            )
    
    def clear_local_messages(self, pub_key):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("DELETE FROM messages WHERE peer_pub=?", (pub_key,))
        conn.commit()
        conn.close()
        
        if self.selected_peer == pub_key:
            self.msg_view.clear()
        
        QtWidgets.QMessageBox.information(self, 'Готово', 'Сообщения удалены!')
    
    def refresh_chat_list(self):
        self.chat_list.clear()
        peers = get_all_peers()
        
        for pub, name, ip, geo, username, last_seen, blocked in peers:
            subtitle = "Online" if (time.time() - last_seen < 300) else f"Last seen: {time.strftime('%H:%M', time.localtime(last_seen))}"
            
            item = QtWidgets.QListWidgetItem()
            widget = ChatItemWidget(name or username or "Unknown", subtitle, pub, ip or "N/A", geo or "Unknown", blocked)
            
            item.setSizeHint(widget.sizeHint())
            self.chat_list.addItem(item)
            self.chat_list.setItemWidget(item, widget)
    
    def on_chat_selected(self, item):
        widget = self.chat_list.itemWidget(item)
        if not widget:
            return
        
        self.selected_peer = widget.pub_key
        self.chat_header.setText(f"💬 Чат с: {widget.findChild(QtWidgets.QLabel).text()}")
        
        # Загрузка сообщений
        messages = get_messages(self.selected_peer)
        self.msg_view.clear()
        
        for msg in messages:
            self.add_message_to_view(msg['direction'], msg['text'], msg['timestamp'])
    
    def add_message_to_view(self, direction, text, timestamp):
        if direction == 'out':
            color = "#00d4ff"
            label = "You"
        else:
            color = "#888"
            label = "Client"
        
        html = f"""
        <div style='margin: 10px; padding: 10px; background: #2a2a2a; border-radius: 8px;'>
            <div style='color: {color}; font-weight: bold;'>{label}</div>
            <div style='color: white; margin-top: 5px;'>{escape_html(text)}</div>
            <div style='color: #666; font-size: 10px; margin-top: 5px;'>{timestamp}</div>
        </div>
        """
        self.msg_view.append(html)
    
    def on_send(self):
        if not self.selected_peer:
            QtWidgets.QMessageBox.warning(self, 'Ошибка', 'Выберите чат!')
            return
        
        text = self.msg_input.text().strip()
        if not text:
            return
        
        # Шифруем и сохраняем
        ct, nonce = encrypt_with_pubkey(SK, self.selected_peer, text)
        store_message(self.selected_peer, 'out', ct, nonce)
        
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        self.add_message_to_view('out', text, timestamp)
        
        self.msg_input.clear()
        
        self.statusBar().showMessage(f"✓ Сообщение отправлено! Клиент получит при следующем опросе (макс. {DEFAULT_POLL_INTERVAL}с)", 3000)
    
    def closeEvent(self, event):
        """Обработка закрытия приложения"""
        self.server_thread.stop()
        event.accept()


def escape_html(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def dark_style():
    return """
    QMainWindow, QWidget {
        background-color: #1e1e1e;
        color: white;
    }
    QListWidget {
        background-color: #2a2a2a;
        border: none;
        outline: none;
    }
    QListWidget::item:selected {
        background-color: #0d47a1;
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
    print(f"🔐 Анонимный Чат - Хост v1.0")
    print(f"=" * 50)
    
    # Показываем Host ID в консоли
    host_id = base64.b64encode(bytes(PK)).decode()
    print(f"🔑 HOST ID (скопируйте в client_app.py):")
    print(f"   {host_id}")
    print(f"=" * 50)
    
    app = QtWidgets.QApplication(sys.argv)
    window = HostWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
