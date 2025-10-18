#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Тестовый скрипт для проверки расшифровки сообщений
Позволяет вручную расшифровать сообщение из БД хоста
"""

import sys
import sqlite3
import base64
from pathlib import Path
from nacl.public import PrivateKey
from nacl.bindings import crypto_scalarmult
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Путь к данным хоста
DATA_DIR = Path.home() / ".anon_chat_host"
DB_PATH = DATA_DIR / "chat.db"
KEY_PATH = DATA_DIR / "host_private.key"

def load_host_key():
    """Загрузить приватный ключ хоста"""
    if not KEY_PATH.exists():
        print("❌ Приватный ключ хоста не найден!")
        print(f"   Ожидаемый путь: {KEY_PATH}")
        sys.exit(1)
    
    raw = KEY_PATH.read_bytes()
    sk = PrivateKey(raw)
    return sk

def derive_shared_key(my_priv_bytes: bytes, their_pub_bytes: bytes) -> bytes:
    shared_secret = crypto_scalarmult(my_priv_bytes, their_pub_bytes)
    hkdf = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"chat")
    return hkdf.derive(shared_secret)

def decrypt_with_pubkey(my_priv, their_pub_b64: str, ciphertext_b64: str, nonce_b64: str) -> str:
    their_pub_bytes = base64.b64decode(their_pub_b64)
    shared_key = derive_shared_key(bytes(my_priv), their_pub_bytes)
    aesgcm = AESGCM(shared_key)
    nonce = base64.b64decode(nonce_b64)
    ciphertext = base64.b64decode(ciphertext_b64)
    plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, None)
    return plaintext_bytes.decode('utf-8')

def show_all_peers():
    """Показать всех клиентов"""
    if not DB_PATH.exists():
        print("❌ База данных не найдена!")
        print(f"   Ожидаемый путь: {DB_PATH}")
        sys.exit(1)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    peers = c.execute("SELECT pub_b64, username FROM peers").fetchall()
    
    if not peers:
        print("⚠️ Нет подключенных клиентов")
        conn.close()
        return None
    
    print("\n📋 Список клиентов:")
    print("=" * 70)
    for i, (pub, username) in enumerate(peers, 1):
        print(f"{i}. {username or 'Unknown'}")
        print(f"   Public Key: {pub[:32]}...")
    print("=" * 70)
    
    conn.close()
    return peers

def show_messages(peer_pub, sk):
    """Показать все сообщения с клиентом"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    messages = c.execute(
        "SELECT id, direction, ciphertext, nonce, timestamp FROM messages WHERE peer_pub=? ORDER BY timestamp",
        (peer_pub,)
    ).fetchall()
    
    if not messages:
        print(f"\n⚠️ Нет сообщений с этим клиентом")
        conn.close()
        return
    
    print(f"\n💬 Все сообщения (всего: {len(messages)}):")
    print("=" * 70)
    
    for msg_id, direction, ct, nonce, ts in messages:
        try:
            plaintext = decrypt_with_pubkey(sk, peer_pub, ct, nonce)
            
            if direction == 'in':
                emoji = "📨 Получено от клиента:"
            else:
                emoji = "📤 Отправлено клиенту:"
            
            print(f"\n{emoji}")
            print(f"ID: {msg_id}")
            print(f"Сообщение: {plaintext}")
            print(f"Время: {ts}")
            print("-" * 70)
        except Exception as e:
            print(f"\n❌ Ошибка расшифровки сообщения ID {msg_id}:")
            print(f"   {e}")
            print(f"   Ciphertext: {ct[:50]}...")
            print(f"   Nonce: {nonce}")
            print("-" * 70)
    
    conn.close()

def show_outgoing_messages(peer_pub, sk):
    """Показать только исходящие сообщения (которые ждут доставки)"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    messages = c.execute(
        "SELECT id, ciphertext, nonce, timestamp FROM messages WHERE peer_pub=? AND direction='out' ORDER BY timestamp",
        (peer_pub,)
    ).fetchall()
    
    if not messages:
        print(f"\n✅ Нет ожидающих доставки сообщений")
        conn.close()
        return
    
    print(f"\n📮 Сообщения ожидающие доставки (всего: {len(messages)}):")
    print("=" * 70)
    
    for msg_id, ct, nonce, ts in messages:
        try:
            plaintext = decrypt_with_pubkey(sk, peer_pub, ct, nonce)
            
            print(f"\nID: {msg_id}")
            print(f"Сообщение: {plaintext}")
            print(f"Время: {ts}")
            print(f"Будет отправлено при следующем poll запросе клиента")
            print("-" * 70)
        except Exception as e:
            print(f"\n❌ Ошибка расшифровки сообщения ID {msg_id}: {e}")
    
    conn.close()

def main():
    print("🔐 Тестовый скрипт расшифровки сообщений хоста")
    print("=" * 70)
    
    # Загрузка ключа хоста
    try:
        sk = load_host_key()
        pk = sk.public_key
        host_id = base64.b64encode(bytes(pk)).decode()
        print(f"✅ Приватный ключ хоста загружен")
        print(f"🔑 Host ID: {host_id}")
    except Exception as e:
        print(f"❌ Ошибка загрузки ключа: {e}")
        sys.exit(1)
    
    # Показать список клиентов
    peers = show_all_peers()
    
    if not peers:
        sys.exit(0)
    
    # Выбор клиента
    while True:
        try:
            choice = input("\nВыберите номер клиента (или 'q' для выхода): ").strip()
            
            if choice.lower() == 'q':
                break
            
            idx = int(choice) - 1
            if 0 <= idx < len(peers):
                peer_pub, username = peers[idx]
                print(f"\n✅ Выбран клиент: {username or 'Unknown'}")
                
                # Показать меню
                print("\nЧто сделать?")
                print("1. Показать все сообщения")
                print("2. Показать только ожидающие доставки")
                print("3. Вернуться к списку клиентов")
                
                action = input("Выберите действие: ").strip()
                
                if action == '1':
                    show_messages(peer_pub, sk)
                elif action == '2':
                    show_outgoing_messages(peer_pub, sk)
                elif action == '3':
                    continue
                else:
                    print("❌ Неверный выбор")
            else:
                print("❌ Неверный номер")
        except ValueError:
            print("❌ Введите число или 'q'")
        except KeyboardInterrupt:
            print("\n\n👋 До свидания!")
            break

if __name__ == '__main__':
    main()
