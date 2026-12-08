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
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QStyle, QStyleOptionButton
from qfluentwidgets import AvatarWidget, PushButton, SwitchButton, isDarkTheme, setFontFamilies

from sparkly.douyin import worker
from sparkly.douyin.chat import PageOperationError
from sparkly.windows.integration import caption_button_bounds
from sparkly.storage.store import Store, friend_record
from sparkly.ui import window as main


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
    check_native_caption(window)
    window.settings.theme.setCurrentText('跟随系统')
    assert isDarkTheme() == bool(window.system_theme)
    assert Store(path).config['settings']['theme'] == 'system'
    window.settings.theme.setCurrentText('浅色')
    assert not isDarkTheme()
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

    async def fake_execute(job):
        job.connection.emit(True, '测试连接已建立')
        job.status.emit('正在发送模拟表情')
        job.log(job.names[0], '表情：续火花', '成功', '测试成功', 1)
        job.progress.emit(len(job.names), len(job.names))
        calls.append((job.trigger, job.names))
        return {'counts': {'成功': 1, '失败': 0, '跳过': 0}}

    def wait_for_job():
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        window.job.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        assert window.job is None

    with patch.object(worker.Job, 'execute', fake_execute), patch.object(main, 'show_toast') as toast:
        window.overview.start.click()
        wait_for_job()
        assert calls[-1] == ('手动', ('测试好友甲', '测试好友丙'))
        window.run_batch('测试好友乙')
        wait_for_job()
        assert calls[-1] == ('单人', ('测试好友乙',))
        assert toast.call_count == 2
        store.config['strategy']['schedule'] = True
        window.tick()
        wait_for_job()
        window.tick()
        assert calls[-1][0] == '定时' and len(calls) == 3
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


def check_send_batch():
    async def check():
        job = worker.Job('send', ['普通', '重燃', '点亮'], {
            'delay_min': 0, 'delay_max': 0, 'retries': 1,
            'pool': [{'kind': 'sticker', 'value': '续火花'}],
        }, '手动')
        used = []
        log = []
        job.entry.connect(log.append)
        rows = {
            '普通': {'flame': 'https://test/gray_normal.png', 'badge': '31'},
            '重燃': {'flame': '', 'badge': '重燃中 1/3'},
            '点亮': {'flame': 'https://test/normal.png', 'badge': '31'},
        }

        async def send(_page, nickname, text, _target, *, sticker):
            assert sticker and text == '续火花'
            used.append(nickname)
            if used == ['普通']:
                raise PageOperationError('页面提示可以重试')
            return True

        with patch.object(worker, 'send_one', send):
            result = await job.send_batch(None, rows, list(rows), rows)
        assert used == ['普通', '普通', '重燃']
        assert result['counts'] == {'成功': 2, '跳过': 1, '失败': 0}
        assert [x['status'] for x in log] == ['失败', '成功', '成功', '跳过']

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
    with TemporaryDirectory(dir=Path(__file__).parent.parent) as directory:
        check_window(Path(directory))
        check_send_batch()
        check_avatar_cache(Path(directory))
    print('Fluent UI, persistence, job signals, scheduling and batch tests passed')
