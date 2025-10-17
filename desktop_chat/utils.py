#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Утилиты для анонимного чата
- Геолокация по IP
- Логирование в XLS
- Работа с системной информацией
"""

import os
import sys
import json
import requests
import getpass
import platform
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict
import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def get_geolocation(ip_address: str) -> Dict[str, str]:
    """
    Получить геолокацию по IP адресу используя бесплатный API
    """
    try:
        # Используем бесплатный API без ключей
        response = requests.get(
            f"http://ip-api.com/json/{ip_address}?fields=status,country,countryCode,region,regionName,city,lat,lon,timezone,isp",
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get('status') == 'success':
                return {
                    'country': data.get('country', 'Unknown'),
                    'region': data.get('regionName', 'Unknown'),
                    'city': data.get('city', 'Unknown'),
                    'latitude': str(data.get('lat', '')),
                    'longitude': str(data.get('lon', '')),
                    'timezone': data.get('timezone', 'Unknown'),
                    'isp': data.get('isp', 'Unknown'),
                    'full_location': f"{data.get('city', '')}, {data.get('regionName', '')}, {data.get('country', '')}"
                }
    except Exception as e:
        print(f"Ошибка геолокации: {e}")
    
    return {
        'country': 'Unknown',
        'region': 'Unknown',
        'city': 'Unknown',
        'latitude': '',
        'longitude': '',
        'timezone': 'Unknown',
        'isp': 'Unknown',
        'full_location': 'Location unavailable'
    }


def get_windows_username() -> str:
    """
    Получить имя пользователя Windows
    """
    try:
        return getpass.getuser()
    except:
        return "Unknown"


def get_system_info() -> Dict[str, str]:
    """
    Получить информацию о системе
    """
    return {
        'os': platform.system(),
        'os_version': platform.version(),
        'machine': platform.machine(),
        'processor': platform.processor(),
        'username': get_windows_username()
    }


class HostLogger:
    """
    Класс для логирования информации о подключениях в XLS файл
    """
    
    def __init__(self, log_dir: Path):
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.xls_path = self.log_dir / "host_connections.xlsx"
        self._init_workbook()
    
    def _init_workbook(self):
        """Инициализировать или загрузить рабочую книгу"""
        if self.xls_path.exists():
            try:
                self.wb = openpyxl.load_workbook(self.xls_path)
                self.ws = self.wb.active
            except:
                self._create_new_workbook()
        else:
            self._create_new_workbook()
    
    def _create_new_workbook(self):
        """Создать новую рабочую книгу с заголовками"""
        self.wb = Workbook()
        self.ws = self.wb.active
        self.ws.title = "Connections"
        
        # Заголовки
        headers = [
            'Timestamp',
            'IP Address',
            'Public Key',
            'Username',
            'Country',
            'Region',
            'City',
            'ISP',
            'Timezone',
            'Status'
        ]
        
        # Стилизация заголовков
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        
        for col, header in enumerate(headers, 1):
            cell = self.ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Автоширина колонок
        for col in range(1, len(headers) + 1):
            self.ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 20
        
        self.wb.save(self.xls_path)
    
    def log_connection(self, ip: str, public_key: str, username: str, geo_info: Dict[str, str], status: str = "Connected"):
        """Залогировать подключение"""
        try:
            row = [
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                ip,
                public_key[:32] + "...",  # Сокращаем ключ для читаемости
                username,
                geo_info.get('country', 'Unknown'),
                geo_info.get('region', 'Unknown'),
                geo_info.get('city', 'Unknown'),
                geo_info.get('isp', 'Unknown'),
                geo_info.get('timezone', 'Unknown'),
                status
            ]
            
            self.ws.append(row)
            self.wb.save(self.xls_path)
            print(f"✓ Logged connection: {username} from {geo_info.get('full_location', 'Unknown')}")
        except Exception as e:
            print(f"Ошибка логирования: {e}")
    
    def update_status(self, public_key: str, new_status: str):
        """Обновить статус подключения"""
        try:
            # Ищем строку с данным ключом
            for row in range(2, self.ws.max_row + 1):
                cell_value = self.ws.cell(row=row, column=3).value
                if cell_value and public_key[:32] in cell_value:
                    self.ws.cell(row=row, column=10, value=new_status)
                    self.wb.save(self.xls_path)
                    break
        except Exception as e:
            print(f"Ошибка обновления статуса: {e}")


def export_chat_to_txt(messages: list, output_path: Path) -> bool:
    """
    Экспортировать историю чата в TXT файл
    """
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("ИСТОРИЯ ЧАТА\n")
            f.write(f"Экспортировано: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Всего сообщений: {len(messages)}\n")
            f.write("=" * 80 + "\n\n")
            
            for msg in messages:
                direction = "➤ ИСХОДЯЩЕЕ" if msg['direction'] == 'out' else "➤ ВХОДЯЩЕЕ"
                f.write(f"{direction}\n")
                f.write(f"Время: {msg['timestamp']}\n")
                f.write(f"Сообщение: {msg['text']}\n")
                f.write("-" * 80 + "\n\n")
        
        return True
    except Exception as e:
        print(f"Ошибка экспорта: {e}")
        return False
