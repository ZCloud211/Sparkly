"""Local settings and history. Browser login data stays in the existing profile."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from douyin_session import DATA

DEFAULT = {
    'friends': {},
    'strategy': {
        'schedule': False, 'time': '20:30', 'delay_min': 3, 'delay_max': 10,
        'retries': 1, 'pool': [{'kind': 'sticker', 'value': '续火花'}],
    },
    'settings': {'theme': 'system', 'startup': False, 'tray': True},
    'last_scheduled_day': '',
}


class Store:
    def __init__(self, directory: Path = DATA):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.config = copy.deepcopy(DEFAULT)
        stored = self._read('config.json', {})
        for key in ('strategy', 'settings', 'friends'):
            self.config[key].update(stored.get(key, {}))
        self.config['last_scheduled_day'] = stored.get('last_scheduled_day', '')
        self.logs = self._read('execution-log.json', [])
        if not (directory / 'config.json').exists():
            self.save()

    def _read(self, name, default):
        try:
            value = json.loads((self.directory / name).read_text(encoding='utf-8'))
            if not isinstance(value, type(default)):
                raise ValueError(f'{name} 的数据格式无效')
            return value
        except FileNotFoundError:
            return default

    def _write(self, name, value):
        path = self.directory / name
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
        os.replace(temp, path)

    def save(self):
        self._write('config.json', self.config)

    def save_logs(self):
        self._write('execution-log.json', self.logs)


def friend_record():
    return {'enabled': True, 'days': None, 'unlit': None, 'avatar': '', 'last_success': ''}


def parse_pool(text):
    pool = []
    for line in text.splitlines():
        value = line.strip()
        if not value:
            continue
        kind = 'text'
        if value.startswith('表情:') or value.startswith('表情：'):
            kind, value = 'sticker', value[3:].strip()
        if not value or len(value) > 500:
            raise ValueError('每条预设需有内容，且最多 500 个字符。')
        pool.append({'kind': kind, 'value': value})
    if not pool:
        raise ValueError('请至少填写一条文字或表情预设。')
    return pool
