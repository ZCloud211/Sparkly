from __future__ import annotations

import asyncio
import hashlib
import json
import re
from urllib.parse import urlsplit

from playwright.async_api import TimeoutError as PlaywrightTimeoutError, async_playwright
from sparkly.storage.paths import DATA

from .selectors import LOGIN_REQUIRED_MARKERS, RISK_MARKERS

PROFILE = DATA / 'browser'
CHAT = 'https://www.douyin.com/chat'
LOGIN_REQUIRED = '抖音需要登录或验证。请打开「连接与设置」完成连接。'
ROW = '[data-e2e="conversation-item"]'
LIST = '.conversationConversationListwrapper'
STREAK_FIELDS = r"""element => {
    const icon = element?.querySelector('img.commonStreakicon');
    const filter = icon ? getComputedStyle(icon).filter : '';
    return {
        flame: icon?.currentSrc || icon?.getAttribute('src') || '',
        badge: element?.textContent?.trim() || '',
        gray: /grayscale\((?:1(?:\.0+)?|100%)\)/.test(filter)
    };
}"""
SNAPSHOT = r'''() => {
    const readStreak = (''' + STREAK_FIELDS + r''');
    return [...document.querySelectorAll('.conversationConversationListwrapper [data-e2e="conversation-item"]')].map(row => {
        const avatar = row.querySelector('.commonIMAvataravatarContainer img');
        const title = row.querySelector('.conversationConversationItemtitle');
        const badge = row.querySelector('.commonStreakstreakContainer');
        return {name:title?.textContent?.trim() || '', avatar:avatar?.getAttribute('src')?.split('?')[0] || '',
          avatar_url:avatar?.src || '', ...readStreak(badge)};
    });
}'''


def streak_unlit(row):
    """Return True for an unlit streak, False for a lit streak, or None."""
    if row.get('gray') or re.match(r'^(重燃中|点亮中|未点亮|待点亮|\d+\s*天后消失)', row['badge']):
        return True
    filename = urlsplit(row['flame']).path.rsplit('/', 1)[-1].lower()
    if re.search(r'(?:^|[-_])(?:gray|grey)(?=[-_.]|$)', filename):
        return True
    if re.match(r'^(?:active[-_]|(?:normal|bosom)(?:[-_.]|$))', filename):
        return False
    return None


def eligibility(row):
    return bool(row['name'] and row['avatar'] and streak_unlit(row) is True)


def identity(row):
    return hashlib.sha256((row['name'] + '\0' + row['avatar']).encode('utf-8')).hexdigest()


async def scan(page, *, all_personal=False):
    panel = page.locator(LIST)
    await panel.wait_for(timeout=20000)
    await panel.evaluate('(e) => e.scrollTop = 0')
    seen = {}
    for _ in range(1000):
        await page.wait_for_timeout(200)
        for row in await page.evaluate(SNAPSHOT):
            if eligibility(row) or (all_personal and row['name'] and row['avatar']):
                seen[identity(row)] = row
        pos = await panel.evaluate('e => ({top:e.scrollTop, height:e.scrollHeight, client:e.clientHeight})')
        if pos['top'] + pos['client'] >= pos['height'] - 2:
            return seen
        await panel.evaluate('(e) => e.scrollTop += Math.max(100, e.clientHeight * .75)')
    raise RuntimeError('聊天列表过长或加载异常，已停止。')


def same_conversation(row, key, target):
    if identity(row) == key:
        return True
    if not target or not row['avatar'] or row['name'] != target['name']:
        return False
    # The image CDN may rotate hosts as a virtualized row is remounted.
    path = urlsplit(row['avatar']).path
    return bool(path and path == urlsplit(target['avatar']).path)


async def find_row(page, key, target=None):
    panel = page.locator(LIST)
    for _ in range(2):
        await panel.evaluate('(e) => e.scrollTop = 0')
        for _ in range(1000):
            await page.wait_for_timeout(250)
            values = await page.evaluate(SNAPSHOT)
            matches = [row for row in values if same_conversation(row, key, target)]
            if len(matches) == 1:
                row = matches[0]
                avatar = json.dumps(row['avatar'], ensure_ascii=False)
                avatar_with_query = json.dumps(row['avatar'] + '?', ensure_ascii=False)
                exact_title = page.locator('.conversationConversationItemtitle').and_(
                    page.get_by_text(row['name'], exact=True))
                return panel.locator(ROW).filter(has=exact_title).filter(
                    has=page.locator(f'img[src={avatar}], img[src^={avatar_with_query}]'))
            pos = await panel.evaluate('e => ({top:e.scrollTop, height:e.scrollHeight, client:e.clientHeight})')
            if pos['top'] + pos['client'] >= pos['height'] - 2:
                break
            await panel.evaluate('(e) => e.scrollTop += Math.max(1, e.clientHeight * .75)')
    return None


async def open_conversation(page, key, target):
    for _ in range(2):
        row = await find_row(page, key, target)
        if row is None:
            return False
        try:
            await row.click(timeout=3000)
            return True
        except PlaywrightTimeoutError:
            # Another message can reorder or remount the list before the click.
            continue
    return False


async def session_state(page, timeout_seconds):
    """Check only visible UI: do not mistake a blank, slow page for a login."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_seconds
    while loop.time() < deadline:
        if page.is_closed():
            raise RuntimeError('登录窗口已关闭，任务停止。')
        for marker in (*RISK_MARKERS, *LOGIN_REQUIRED_MARKERS):
            try:
                if await page.locator(marker).first.is_visible(timeout=500):
                    return 'interaction'
            except Exception:
                pass
        try:
            if await page.locator(LIST).is_visible(timeout=500):
                return 'ready'
        except Exception:
            pass
        await asyncio.sleep(.5)
    return 'unavailable'


async def open_session(pw, status, *, allow_interaction=True, needs_interaction=False):
    """Use a hidden browser; show a window only for explicit login/verification."""
    async def launch(headless):
        context = await pw.chromium.launch_persistent_context(
            str(PROFILE), channel='msedge', headless=headless,
            viewport={'width':1200, 'height':800})
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(CHAT, wait_until='domcontentloaded', timeout=60000)
            return context, page
        except BaseException:
            await context.close()
            raise

    if not needs_interaction:
        context, page = await launch(True)
        try:
            state = await session_state(page, 25)
        except BaseException:
            await context.close()
            raise
        if state == 'ready':
            return context, page
        await context.close()
        if state != 'interaction':
            raise RuntimeError('后台抖音页面未能加载，请检查网络后重试。')
    if not allow_interaction:
        raise RuntimeError(LOGIN_REQUIRED)

    status('需要登录或验证：请在打开的窗口完成操作，随后自动转入后台。')
    context, page = await launch(False)
    try:
        # Login prompts may be visible before or during loading; wait until
        # they disappear and the chat list is actually ready.
        deadline = asyncio.get_running_loop().time() + 180
        while asyncio.get_running_loop().time() < deadline:
            state = await session_state(page, 2)
            if state == 'ready':
                break
            await asyncio.sleep(.5)
        else:
            raise RuntimeError('等待登录或验证超时，请重新点击按钮。')
    finally:
        await context.close()

    status('登录完成，正在切换到后台…')
    context, page = await launch(True)
    try:
        state = await session_state(page, 25)
        if state != 'ready':
            raise RuntimeError('后台页面仍要求登录或验证，未发送消息；请稍后重试。')
        return context, page
    except BaseException:
        await context.close()
        raise


class BrowserSession:
    """Own the browser profile on one asyncio loop for the application's lifetime."""

    def __init__(self):
        self.driver = None
        self.context = None
        self.page = None

    async def get_page(self, status, *, allow_interaction):
        state = 'unavailable'
        if self.page is not None and not self.page.is_closed():
            try:
                state = await session_state(self.page, 2)
            except RuntimeError:
                # A page can close while the readiness probe is in flight.
                if not self.page.is_closed():
                    raise
            if state == 'ready':
                return self.page, True
        if state == 'interaction' and not allow_interaction:
            raise RuntimeError(LOGIN_REQUIRED)

        status('正在重新连接抖音网页…' if self.context else '正在连接抖音网页…')
        await self.close()
        self.driver = await async_playwright().start()
        try:
            self.context, self.page = await open_session(
                self.driver, status, allow_interaction=allow_interaction,
                needs_interaction=state == 'interaction',
            )
        except BaseException:
            await self.close()
            raise
        return self.page, False

    async def close(self):
        driver, context = self.driver, self.context
        self.driver = self.context = self.page = None
        try:
            if context is not None:
                await context.close()
        finally:
            if driver is not None:
                await driver.stop()


async def selected_streak(page, key, target):
    """Resolve the current streak from the opened chat and its matching row."""
    header = page.locator('.RightPanelHeaderconvHeader .commonStreakstreakContainer')
    header_row = await header.evaluate(STREAK_FIELDS) if await header.count() == 1 else None
    if header_row is not None:
        unlit = streak_unlit(header_row)
        if unlit is not None:
            return unlit
    current = [row for row in await page.evaluate(SNAPSHOT)
               if same_conversation(row, key, target)]
    return streak_unlit(current[0]) if len(current) == 1 else None
