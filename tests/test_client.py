"""Local regression for the Fluent shell and the background job bindings."""
import asyncio
import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace

import win32con
import win32gui
from PySide6.QtCore import QEvent, QObject, QPoint, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QStyle, QStyleOptionButton
from qfluentwidgets import AvatarWidget, PushButton, SwitchButton, isDarkTheme, setFontFamilies

from sparkly.douyin import session, worker
from sparkly.douyin.chat import PageOperationError
from sparkly.windows.integration import caption_button_bounds
from sparkly.storage.store import Store, friend_record
from sparkly.ui import window as main


class StreakIconWindowCheck(QObject):
    def __init__(self):
        super().__init__()
        self.top_level_shows = 0

    def eventFilter(self, widget, event):
        if (event.type() == QEvent.Type.Show and widget.objectName() == 'streakFlame'
                and widget.isWindow()):
            self.top_level_shows += 1
        return False


def check_button_text(button):
    option = QStyleOptionButton()
    button.initStyleOption(option)
    content = button.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, button)
    metrics = button.fontMetrics()
    assert content.width() >= metrics.horizontalAdvance(button.text()), button.text()
    assert content.height() >= metrics.height(), button.text()


def check_native_caption(window):
    hwnd = int(window.winId())
    QTest.qWait(140)
    left, top, width, height = caption_button_bounds(hwnd)
    center = max(0, top) + height / 2
    for fraction, hit in ((1/6, win32con.HTMINBUTTON), (1/2, win32con.HTMAXBUTTON), (5/6, win32con.HTCLOSE)):
        x, y = win32gui.ClientToScreen(hwnd, (round(left + width * fraction), round(center)))
        point = (x & 0xffff) | ((y & 0xffff) << 16)
        actual = win32gui.SendMessage(hwnd, win32con.WM_NCHITTEST, 0, point)
        assert actual == hit, (actual, hit, (left, top, width, height), window.isMaximized())
    title_bar = window.titleBar
    for widget in (title_bar.iconLabel, title_bar.titleLabel):
        assert widget.isVisible()
        assert abs(widget.y() + widget.height() / 2 - title_bar.height() / 2) <= 1.0
    assert not any(button.isVisible() for button in title_bar.findChildren(QAbstractButton))


def check_sidebar(window, expected):
    QApplication.processEvents()
    navigation = window.navigationInterface
    sidebar_origin = navigation.mapTo(window, QPoint())
    content_origin = window.stackedWidget.mapTo(window, QPoint())
    assert sidebar_origin.y() == content_origin.y() == window.titleBar.height()
    assert sidebar_origin.x() + navigation.width() == content_origin.x()
    sidebar = navigation.grab()
    image = sidebar.toImage()
    assert image.pixelColor(image.width() // 2, image.height() // 2) == QColor(expected)
    if expected == '#202020':
        screenshot = window.grab()
        image = screenshot.toImage()
        scale = screenshot.devicePixelRatio()
        seam = round(content_origin.x() * scale)
        top = round(content_origin.y() * scale)
        for y in range(top, image.height()):
            for x in range(seam - 3, seam + 4):
                pixel = image.pixelColor(x, y)
                assert pixel.alpha() == 255 and pixel.value() < 80, (x, y, pixel.getRgb())


def check_window(path):
    store = Store(path)
    store.config['settings']['theme'] = 'light'
    store.config['strategy'].update(delay_min=0, delay_max=0, time='00:00')
    for name, days, unlit in [('测试好友甲', 128, True), ('测试好友乙', 47, True), ('测试好友丙', 19, False)]:
        store.config['friends'][name] = friend_record() | {'days': days, 'unlit': unlit}
    avatars = path / 'avatars'
    avatars.mkdir()
    image = QPixmap(50, 68)
    image.fill('steelblue')
    assert image.save(str(avatars / 'example.avatar'), 'PNG')
    store.config['friends']['测试好友甲']['avatar'] = 'example.avatar'
    window = main.Window(store)
    window.timer.stop()
    window.show()
    QApplication.processEvents()
    assert window.strategy.time.getTime().toString('HH:mm') == '00:00'
    assert window.overview.numbers[1].text() == '2'
    assert window.overview.rows.count() == 3
    assert window.navigationInterface.width() == 200
    check_sidebar(window, '#F3F3F3')
    assert window.width() >= 925 and window.height() >= 660, window.size()
    first_row = window.overview.rows.itemAt(0).widget()
    first_avatar = first_row.findChild(AvatarWidget)
    assert first_avatar.width() == first_avatar.height() == 2 * first_avatar.radius == 36
    assert first_avatar.image.pixelColor(20, 20).name() == '#4682b4'
    for button in (window.overview.add, window.overview.start, first_row.findChild(PushButton)):
        check_button_text(button)
    assert window.titleBar.x() == 0 and window.titleBar.height() == 40
    assert all(not button.isVisible() for button in (
        window.titleBar.minBtn, window.titleBar.maxBtn, window.titleBar.closeBtn
    ))
    hwnd = int(window.winId())
    check_native_caption(window)
    win32gui.SendMessage(hwnd, win32con.WM_SYSCOMMAND, win32con.SC_MAXIMIZE, 0)
    check_native_caption(window)
    assert window.isMaximized()
    win32gui.SendMessage(hwnd, win32con.WM_SYSCOMMAND, win32con.SC_RESTORE, 0)
    check_native_caption(window)
    assert not window.isMaximized()
    window.switchTo(window.settings)
    assert window.settings.theme.currentText() == '浅色'
    window.settings.theme.setCurrentText('深色')
    assert isDarkTheme()
    assert Store(path).config['settings']['theme'] == 'dark'
    check_sidebar(window, '#202020')
    check_native_caption(window)
    window.settings.theme.setCurrentText('跟随系统')
    assert isDarkTheme() == bool(window.system_theme)
    assert Store(path).config['settings']['theme'] == 'system'
    check_sidebar(window, '#202020' if window.system_theme else '#F3F3F3')
    window.settings.theme.setCurrentText('浅色')
    assert not isDarkTheme()
    check_sidebar(window, '#F3F3F3')
    window.switchTo(window.overview)
    accent = QColor('#0078D4')
    with patch.object(main, 'windows_accent_color', return_value=accent):
        window.tick()
    switches = window.findChildren(SwitchButton)
    assert len(switches) == 6
    assert all(switch.indicator.lightCheckedColor == switch.indicator.darkCheckedColor == accent
               for switch in switches)
    checked = next(switch for switch in switches if switch.isChecked())
    assert checked.indicator._backgroundColor() == accent
    window.toggle_friend('测试好友乙', False)
    assert Store(path).config['friends']['测试好友乙']['enabled'] is False
    assert window.enabled_friends() == ['测试好友甲', '测试好友丙']

    calls = []

    async def fake_execute(job, browser):
        job.connection.emit(True, '测试连接已建立')
        job.status.emit('正在发送模拟表情')
        job.log(job.names[0], '表情：续火花', '成功', '测试成功', 1)
        job.progress.emit(len(job.names), len(job.names))
        calls.append((job.trigger, job.names, asyncio.get_running_loop(), browser))
        return {'counts': {'成功': 1, '失败': 0, '跳过': 0}}

    def wait_for_job():
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        window.job.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        assert window.job is None

    with patch.object(worker.Job, 'execute', fake_execute):
        window.overview.start.click()
        wait_for_job()
        assert calls[-1][:2] == ('手动', ('测试好友甲', '测试好友丙'))
        window.run_batch('测试好友乙')
        wait_for_job()
        assert calls[-1][:2] == ('单人', ('测试好友乙',))
        assert window.overview.note.text() == '成功 1 · 失败 0 · 跳过 0'
        store.config['strategy']['schedule'] = True
        window.tick()
        wait_for_job()
        window.tick()
        assert calls[-1][0] == '定时' and len(calls) == 3
        assert all(entry[2:] == calls[0][2:] for entry in calls)
        assert Store(path).config['last_scheduled_day'] == datetime.now().date().isoformat()
    assert window.logs.table.rowCount() == 3
    window.logs.filter.setCurrentText('失败')
    assert window.logs.table.rowCount() == 0
    window.logs.filter.setCurrentText('成功')
    assert window.logs.table.rowCount() == 3
    assert len(Store(path).logs) == 3
    for page in (window.strategy, window.logs, window.settings, window.overview):
        window.switchTo(page)
        assert window.stackedWidget.currentWidget() == page
    preview = os.environ.get('SPARKLY_PREVIEW')
    if preview:
        from PySide6.QtTest import QTest

        QTest.qWait(400)
        QApplication.processEvents()
        # Render all of the client area for QA, including on small desktops.
        window.setMicaEffectEnabled(False)
        window.apply_theme()
        window.overview.set_operation('')
        QApplication.processEvents()
        preview_image = QPixmap(window.size())
        preview_image.fill('#F2F2F2')
        from PySide6.QtCore import QPoint

        painter = QPainter(preview_image)
        window.render(painter, QPoint())
        painter.end()
        assert preview_image.save(preview)
    window.tray.hide()
    window.hide()
    window.session_worker.shutdown()
    assert not window.session_worker.isRunning()


def check_browser_session():
    async def check():
        events = []

        class Page:
            state = 'ready'
            closed = False

            def is_closed(self):
                return self.closed

        class Context:
            async def close(self):
                events.append('context closed')

        class Driver:
            async def start(self):
                events.append('driver started')
                return self

            async def stop(self):
                events.append('driver stopped')

        async def connect(driver, status, *, allow_interaction, needs_interaction):
            events.append(('connected', allow_interaction, needs_interaction))
            return Context(), Page()

        async def state(page, timeout):
            return page.state

        connection = session.BrowserSession()
        with (patch.object(session, 'async_playwright', Driver),
              patch.object(session, 'open_session', connect),
              patch.object(session, 'session_state', state)):
            page, reused = await connection.get_page(events.append, allow_interaction=True)
            assert not reused
            assert await connection.get_page(events.append, allow_interaction=True) == (page, True)
            assert events.count('driver started') == 1
            page.state = 'interaction'
            try:
                await connection.get_page(events.append, allow_interaction=False)
            except RuntimeError as exc:
                assert str(exc) == session.LOGIN_REQUIRED
            else:
                raise AssertionError('A scheduled job must not open a login window')
            assert connection.page is page
            recovered_page, reused = await connection.get_page(events.append, allow_interaction=True)
            assert not reused and recovered_page is not page
            assert ('connected', True, True) in events
            recovered_page.closed = True
            new_page, reused = await connection.get_page(events.append, allow_interaction=False)
            assert not reused and new_page is not recovered_page
            assert ('connected', False, False) in events
            await connection.close()
            assert events.count('driver started') == events.count('driver stopped') == 3
            assert events.count('context closed') == 3

    asyncio.run(check())


def check_send_batch():
    async def check():
        job = worker.Job('send', ['普通', '重燃', '灰色样式', '待确认', '点亮', '无火花'], {
            'delay_min': 0, 'delay_max': 0, 'retries': 1,
            'pool': [{'kind': 'sticker', 'value': '续火花'}],
        }, '手动')
        used = []
        log = []
        job.entry.connect(log.append)
        rows = {
            '普通': {'flame': 'https://test/gray_normal.png', 'badge': '31'},
            '重燃': {'flame': '', 'badge': '重燃中 1/3'},
            '灰色样式': {'flame': 'https://test/normal.png', 'badge': '31', 'gray': True},
            '待确认': {'flame': 'https://test/unknown.png', 'badge': '31'},
            '点亮': {'flame': 'https://test/normal.png', 'badge': '31'},
            '无火花': {'flame': '', 'badge': ''},
        }

        async def send(_page, nickname, text, _target, *, sticker):
            assert sticker and text == '续火花'
            used.append(nickname)
            if used == ['普通']:
                raise PageOperationError('页面提示可以重试')
            return True

        with patch.object(worker, 'send_one', send):
            result = await job.send_batch(None, rows, list(rows), rows)
        assert used == ['普通', '普通', '重燃', '灰色样式', '待确认']
        assert result['counts'] == {'成功': 4, '跳过': 2, '失败': 0}
        assert [x['detail'] for x in log[-2:]] == ['聊天列表显示火花已点亮', '聊天列表未显示火花']
        job.trigger = '单人'
        with patch.object(worker, 'send_one', send):
            await job.send_batch(None, rows, ['点亮'], rows)
        assert used[-1] == '点亮'

    asyncio.run(check())


def check_avatar_cache(path):
    calls = []
    row = {
        'name': '真实头像测试',
        'avatar': 'https://p3.douyinpic.com/avatar/123',
        'avatar_url': 'https://p3.douyinpic.com/avatar/123?size=100',
    }

    class Response:
        ok = True
        headers = {'content-type': 'image/png'}

        async def body(self):
            return b'avatar response'

        async def dispose(self):
            pass

    async def get(url, **_):
        calls.append(url)
        return Response()

    async def check():
        page = SimpleNamespace(request=SimpleNamespace(get=get))
        with patch.object(worker, 'DATA', path):
            filename = await worker.cache_avatar(page, row)
            assert (path / 'avatars' / filename).read_bytes() == b'avatar response'
            assert await worker.cache_avatar(page, row) == filename
            assert calls == [row['avatar_url']]

    asyncio.run(check())


if __name__ == '__main__':
    app = QApplication([])
    setFontFamilies(['Segoe UI Variable', 'Segoe UI', 'Microsoft YaHei UI', 'Microsoft YaHei'])
    app.setQuitOnLastWindowClosed(False)
    streak_icons = StreakIconWindowCheck()
    app.installEventFilter(streak_icons)
    with TemporaryDirectory(dir=Path(__file__).parent.parent) as directory:
        check_window(Path(directory))
        assert not streak_icons.top_level_shows, streak_icons.top_level_shows
        check_send_batch()
        check_avatar_cache(Path(directory))
        check_browser_session()
    print('Fluent UI, job scheduling, batch, and browser reuse tests passed')
