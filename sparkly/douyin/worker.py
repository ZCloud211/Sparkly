"""Background work shares the existing Edge profile and Douyin sender."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
import random
import re
import subprocess
from time import monotonic
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QThread, Signal

from sparkly.storage.paths import DATA

from .chat import DouyinChat, PageOperationError
from .models import Sticker
from .sender import send_douyin_sticker, send_text
from .session import BrowserSession, identity, open_conversation, scan, selected_streak, streak_unlit


async def send_one(page, nickname, text, target, *, sticker=False):
    """Send the chosen text or sticker to one matched personal conversation."""
    key = identity(target)
    if target['name'] != nickname or not await open_conversation(page, key, target):
        raise PageOperationError('未能重新定位好友会话')
    title = page.locator('.RightPanelHeadertitle').filter(has_text=re.compile(r'^' + re.escape(nickname) + r'$'))
    await title.wait_for(state='visible', timeout=5000)
    unlit = await selected_streak(page, key, target)
    target['checked_unlit'] = unlit
    if unlit is None:
        if not (target['badge'] or target['flame'] or target.get('gray')):
            return False
        raise PageOperationError('未读到火花亮灭状态')
    if not unlit:
        return False
    chat = DouyinChat(page)
    if sticker:
        await send_douyin_sticker(page, Sticker(text), retry_failed=False)
    else:
        editor = await chat.message_input()
        if await editor.evaluate("element => !!element.innerText.replace(/[\\s\\u200B\\uFEFF]/g, '') || !!element.querySelector('img')"):
            raise PageOperationError('聊天输入框中有草稿')
        await send_text(chat, text)
    return True


AVATAR_HOSTS = ('douyinpic.com', 'byteimg.com', 'douyinstatic.com', 'bytednsdoc.com', 'bytecdn.cn', 'douyincdn.com')


async def cache_avatar(page, row):
    url = row['avatar_url']
    parts = urlsplit(url)
    if parts.scheme != 'https' or not any(
        parts.hostname and (parts.hostname == host or parts.hostname.endswith('.' + host))
        for host in AVATAR_HOSTS
    ):
        return ''
    filename = f'{identity(row)}.avatar'
    path = DATA / 'avatars' / filename
    if path.exists() and path.stat().st_size:
        return filename
    try:
        response = await page.request.get(url, timeout=3500, max_redirects=0)
        try:
            if response.ok and response.headers.get('content-type', '').startswith('image/'):
                data = await response.body()
                if 0 < len(data) <= 2_000_000:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    return filename
        finally:
            await response.dispose()
    except Exception:
        pass
    return ''


class DriverEventLoop(asyncio.ProactorEventLoop):
    async def subprocess_exec(self, protocol_factory, program, *args, creationflags=0, **kwargs):
        # Playwright hides its Node driver's console. Suppress console creation
        # so Windows cannot briefly display it when starting the driver.
        return await super().subprocess_exec(
            protocol_factory, program, *args,
            creationflags=creationflags | subprocess.CREATE_NO_WINDOW, **kwargs,
        )


class SessionWorker(QThread):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._loop = None
        self._jobs = None

    def submit(self, job):
        if self._loop is None:
            self._loop = DriverEventLoop()
            self._jobs = asyncio.Queue()
            self.start()
        self._loop.call_soon_threadsafe(self._jobs.put_nowait, job)

    def shutdown(self):
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._jobs.put_nowait, None)
            self.wait()
            self._loop = self._jobs = None

    def run(self):
        with asyncio.Runner(loop_factory=lambda: self._loop) as runner:
            runner.run(self._serve())

    async def _serve(self):
        session = BrowserSession()
        try:
            while (job := await self._jobs.get()) is not None:
                try:
                    job.outcome.emit(await job.execute(session))
                except Exception as exc:
                    detail = str(exc).partition('\n')[0][:240] or type(exc).__name__
                    job.outcome.emit({'error': detail})
                finally:
                    job.finished.emit()
        finally:
            await session.close()


class Job(QObject):
    status = Signal(str)
    progress = Signal(int, int)
    metadata = Signal(dict)
    entry = Signal(dict)
    connection = Signal(bool, str)
    outcome = Signal(dict)
    finished = Signal()

    def __init__(self, kind, names, strategy, trigger, parent=None):
        super().__init__(parent)
        self.kind, self.names, self.strategy, self.trigger = kind, tuple(names), strategy, trigger

    async def execute(self, session):
        started = monotonic()
        try:
            page, reused = await session.get_page(self.status.emit, allow_interaction=self.trigger != '定时')
        except Exception as exc:
            self.connection.emit(False, str(exc).partition('\n')[0] or type(exc).__name__)
            raise
        self.connection.emit(True, '网页已连接 · 已复用后台会话' if reused else
                             f'网页已连接，耗时 {monotonic() - started:.1f} 秒')
        if self.kind == 'connection':
            return {}
        return await self.process_friends(page)

    async def process_friends(self, page):
        self.status.emit('正在读取抖音好友和火花状态…')
        rows = await scan(page, all_personal=True)
        by_name = defaultdict(dict)
        for row in rows.values():
            by_name[row['name']][urlsplit(row['avatar']).path] = row
        matches = {n: next(iter(items.values())) for n, items in by_name.items() if len(items) == 1}
        names = self.names
        if self.kind == 'sync' and self.trigger == '同步':
            names = tuple(dict.fromkeys([
                *names, *(n for n, r in matches.items() if r['badge'] or r['flame'])
            ]))
        if self.kind == 'sync':
            found = {n: matches[n] for n in names if n in matches}
            await self.collect_metadata(page, found)
            return {'synced': len(found), 'missing': [n for n in names if n not in matches]}
        # Avatar work follows the batch so it cannot delay the first send.
        result = await self.send_batch(page, matches, names, by_name)
        try:
            self.status.emit('正在更新火花状态与头像…')
            final_rows = await scan(page, all_personal=True)
            for row in final_rows.values():
                previous = matches.get(row['name'])
                if previous and urlsplit(previous['avatar']).path == urlsplit(row['avatar']).path:
                    if streak_unlit(row) is None and 'checked_unlit' in previous:
                        row['checked_unlit'] = previous['checked_unlit']
                    elif previous.get('checked_unlit') is False and streak_unlit(row) is True:
                        row['checked_unlit'] = False
                    matches[row['name']] = row
            await self.collect_metadata(page, {n: matches[n] for n in names if n in matches})
        except Exception:
            pass
        return result

    def emit_metadata(self, name, row, avatar):
        badge = row['badge']
        day_count = re.fullmatch(r'(\d+)\s*天?', badge)
        days = int(day_count[1]) if day_count else None
        self.metadata.emit({
            'name': name, 'days': days, 'avatar': avatar,
            'unlit': row['checked_unlit'] if 'checked_unlit' in row else streak_unlit(row),
        })

    async def collect_metadata(self, page, rows):
        limit = asyncio.Semaphore(6)

        async def collect(name, row):
            async with limit:
                self.emit_metadata(name, row, await cache_avatar(page, row))

        await asyncio.gather(*(collect(name, row) for name, row in rows.items()))

    async def send_batch(self, page, matches, names, by_name):
        counts = {'成功': 0, '失败': 0, '跳过': 0}
        total = len(names)
        last_attempt = None
        for index, name in enumerate(names, 1):
            target = matches.get(name)
            unlit = streak_unlit(target) if target is not None else None
            state, detail, content = '跳过', '聊天列表未显示火花', ''
            if target is None:
                state = '失败'
                detail = '有同名会话，无法通过昵称唯一定位' if name in by_name else '聊天列表中未找到该好友'
            elif unlit is False and self.trigger != '单人':
                detail = '聊天列表显示火花已点亮'
            elif self.trigger == '单人' or target['flame'] or target['badge'] or unlit is True:
                item = random.choice(self.strategy['pool'])
                content = f'表情：{item["value"]}' if item['kind'] == 'sticker' else item['value']
                for attempt in range(self.strategy['retries'] + 1):
                    if last_attempt is not None:
                        gap = random.uniform(self.strategy['delay_min'], self.strategy['delay_max'])
                        wait = gap - (monotonic() - last_attempt)
                        if wait > 0:
                            self.status.emit(f'{index}/{total}  {name} · 等待发送间隔')
                            await asyncio.sleep(wait)
                    self.status.emit(f'{index}/{total}  {name} · 第 {attempt + 1} 次尝试')
                    last_attempt = monotonic()
                    try:
                        sent = await send_one(page, name, item['value'], target, sticker=item['kind'] == 'sticker')
                        if sent:
                            state, detail = '成功', '抖音页面已确认发送'
                        else:
                            state = '跳过'
                            detail = ('打开会话后确认火花已点亮' if target.get('checked_unlit') is False
                                      else '聊天列表和会话均未显示火花')
                        break
                    except Exception as exc:
                        state = '失败'
                        detail = str(exc).splitlines()[0][:200] or type(exc).__name__
                        # Retry only errors known to precede sending or explicitly failed.
                        if not isinstance(exc, PageOperationError) or not any(
                            s in detail for s in ('未能重新定位', '未能写入', '页面提示可以重试')
                        ):
                            break
                        if attempt < self.strategy['retries']:
                            self.log(name, content, state, detail, attempt + 1)
                    finally:
                        last_attempt = monotonic()
            counts[state] += 1
            self.log(name, content, state, detail, attempt + 1 if content else 0)
            self.progress.emit(index, total)
        return {'counts': counts}

    def log(self, name, content, state, detail, attempts):
        self.entry.emit({
            'time': datetime.now().isoformat(timespec='seconds'),
            'name': name, 'content': content, 'status': state, 'detail': detail,
            'source': self.trigger, 'attempts': attempts,
        })
