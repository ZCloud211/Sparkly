"""Entry point for 火花."""
from __future__ import annotations

import copy
from ctypes import wintypes
from datetime import datetime
import sys

from PySide6.QtCore import QEvent, QPoint, QLockFile, QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QMessageBox, QSystemTrayIcon, QWidget
import darkdetect
import win32con
import win32gui
from qfluentwidgets import (
    FluentWindow, MessageBox, NavigationItemPosition, SwitchButton, Theme,
    setCustomStyleSheet, setFontFamilies, setTheme, setThemeColor,
)
from qfluentwidgets.window.fluent_window import FluentTitleBar

from sparkly.douyin.worker import Job, SessionWorker
from sparkly.windows.integration import (
    enable_caption_buttons, extend_caption_frame, handle_caption_message, set_startup,
    use_app_id, use_rounded_corners, windows_accent_color,
)
from sparkly.storage.paths import DATA
from sparkly.storage.store import Store, friend_record, parse_pool

from .design_icons import design_icon, icon_pixmap
from .views import (
    AddFriendDialog, Logs, MUTED_DARK, MUTED_LIGHT, ORANGE, Overview, Settings,
    SidebarConnection, Strategy,
)


class TitleBar(FluentTitleBar):
    def __init__(self, window):
        super().__init__(window)
        self.setFixedHeight(40)
        self.hBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.hBoxLayout.insertSpacing(0, 16)
        self.hBoxLayout.insertSpacing(2, 10)
        self.iconLabel.setFixedSize(20, 20)
        for button in (self.minBtn, self.maxBtn, self.closeBtn):
            button.hide()

    def setIcon(self, icon):
        self.iconLabel.setPixmap(QIcon(icon).pixmap(20, 20))

class Window(FluentWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.session_worker = SessionWorker(self)
        self.job = None
        self.progress = None
        self.quitting = False
        self.system_theme = darkdetect.isDark()
        self.system_accent = windows_accent_color()
        pixmap = icon_pixmap('app', 64)
        self.setTitleBar(TitleBar(self))
        self.hBoxLayout.setContentsMargins(0, self.titleBar.height(), 0, 0)
        self.widgetLayout.setContentsMargins(0, 0, 0, 0)
        self._init_body()
        self.setWindowTitle('火花')
        self.setWindowIcon(QIcon(pixmap))
        self.setCustomBackgroundColor('#F3F3F3', '#202020')
        self.setMicaEffectEnabled(True)
        use_rounded_corners(self)
        self.stackedWidget.setObjectName('contentLayer')
        setCustomStyleSheet(self.stackedWidget,
            'QFrame#contentLayer {background:#F9F9F9; border-top:1px solid #E8E8E8;'
            'border-left:1px solid #E8E8E8; border-top-left-radius:10px;}',
            'QFrame#contentLayer {background:#272727; border-top:1px solid #383838;'
            'border-left:1px solid #383838; border-top-left-radius:10px;}',
        )

        self.overview = Overview(self)
        self.strategy = Strategy(self, store.config['strategy'])
        self.logs = Logs(self)
        self.settings = Settings(self, store.config['settings'])
        self.navigationInterface.setExpandWidth(200)
        self.navigationInterface.setMinimumExpandWidth(880)
        self.navigationInterface.setMenuButtonVisible(False)
        self.navigationInterface.setReturnButtonVisible(False)
        sidebar = self.navigationInterface.panel
        sidebar.setObjectName('sparklySidebar')
        setCustomStyleSheet(
            sidebar,
            'QFrame#sparklySidebar { background: #F3F3F3; border: none; border-radius: 0; }',
            'QFrame#sparklySidebar { background: #202020; border: none; border-radius: 0; }',
        )
        margins = sidebar.vBoxLayout.contentsMargins()
        sidebar.vBoxLayout.setContentsMargins(margins.left(), 5, margins.right(), 12)
        self.nav_items = {}
        for page, icon_name, name in (
            (self.overview, 'flame', '火花总览'),
            (self.strategy, 'sliders-horizontal', '续火策略'),
            (self.logs, 'history', '执行日志'),
            (self.settings, 'settings', '连接与设置'),
        ):
            nav = self.addSubInterface(page, design_icon(icon_name), name)
            nav.setIndicatorColor(ORANGE, ORANGE)
            nav.setTextColor('#1A1A1A', '#FFFFFF')
            self.nav_items[icon_name] = nav
        self.navigationInterface.panel.indicator.setIndicatorColor(ORANGE, ORANGE)
        self.connection_item = SidebarConnection()
        self.navigationInterface.addWidget(
            'connection-status', self.connection_item,
            lambda _: self.switchTo(self.settings), position=NavigationItemPosition.BOTTOM
        )
        self.navigationInterface.setCollapsible(False)
        self.navigationInterface.expand(useAni=False)
        self.navigationInterface.setFixedWidth(200)
        self._init_tray()
        self.apply_theme()
        self.refresh_friends()
        self.refresh_logs()
        self.setMinimumSize(925, 660)
        self.resize(1080, 700)
        self.titleBar.raise_()
        enable_caption_buttons(int(self.winId()))
        self.windowHandle().screenChanged.connect(lambda _: self.queue_caption_frame_update())

        self.timer = QTimer(self)
        self.timer.setInterval(5_000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def _init_body(self):
        self.body = QWidget(self)
        self.body.setObjectName('sparklyBody')
        self.body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        # Fill the area behind both panes, including the content's rounded corner.
        self.hBoxLayout.removeWidget(self.navigationInterface)
        self.hBoxLayout.removeItem(self.widgetLayout)
        self.widgetLayout.setParent(None)
        panes = QHBoxLayout(self.body)
        panes.setContentsMargins(0, 0, 0, 0)
        panes.setSpacing(0)
        panes.addWidget(self.navigationInterface)
        panes.addLayout(self.widgetLayout, 1)
        self.hBoxLayout.addWidget(self.body)

    def _init_tray(self):
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip('火花')
        menu = QMenu(self)
        show = QAction('打开火花', menu)
        show.triggered.connect(self.restore)
        quit_action = QAction('退出', menu)
        quit_action.triggered.connect(self.quit_app)
        menu.addAction(show)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_click)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.titleBar.move(0, 0)
        self.titleBar.resize(self.width(), self.titleBar.height())

    def showEvent(self, event):
        super().showEvent(event)
        self.queue_caption_frame_update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.WindowStateChange, QEvent.Type.DevicePixelRatioChange):
            self.queue_caption_frame_update()

    def queue_caption_frame_update(self):
        QTimer.singleShot(0, self.update_caption_frame)

    def update_caption_frame(self):
        if self.isVisible() and not self.isMinimized():
            hwnd = int(self.winId())
            extend_caption_frame(hwnd, round(self.titleBar.height() * self.devicePixelRatioF()))

    def nativeEvent(self, event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.hWnd:
            result = handle_caption_message(msg)
            if result is not None:
                return True, result
        if msg.message == win32con.WM_SYSCOMMAND:
            command = msg.wParam & 0xfff0
            # Keep Qt's client geometry in step with the native caption command.
            if command == win32con.SC_MAXIMIZE:
                self.showMaximized()
                return True, 0
            if command == win32con.SC_RESTORE and self.isMaximized() and not self.isMinimized():
                self.showNormal()
                return True, 0
        handled, result = super().nativeEvent(event_type, message)
        if not handled and msg.message == win32con.WM_NCHITTEST and isinstance(self.titleBar, TitleBar):
            x = wintypes.SHORT(msg.lParam & 0xffff).value
            y = wintypes.SHORT((msg.lParam >> 16) & 0xffff).value
            cx, cy = win32gui.ScreenToClient(msg.hWnd, (x, y))
            scale = self.devicePixelRatioF()
            pos = QPoint(int(cx // scale), int(cy // scale)) - self.titleBar.pos()
            if self.titleBar.rect().contains(pos):
                return True, win32con.HTCAPTION
        return handled, result

    def on_tray_click(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if not self.quitting and self.store.config['settings']['tray'] and self.tray.isVisible():
            self.hide()
            event.ignore()
            return
        if self.job:
            event.ignore()
            self.show_dialog('任务正在运行', '续火任务结束后即可退出。')
            return
        self.timer.stop()
        self.tray.hide()
        event.accept()
        QApplication.instance().quit()

    def quit_app(self):
        self.quitting = True
        if not self.close():
            self.quitting = False

    def show_dialog(self, title, text):
        dialog = MessageBox(title, text, self)
        dialog.yesButton.setText('确定')
        dialog.hideCancelButton()
        dialog.exec()

    def save_config(self):
        self.store.save()

    def add_friend(self):
        friends = self.store.config['friends']
        dialog = AddFriendDialog(friends, self)
        if dialog.exec():
            name = dialog.input.text().strip()
            friends[name] = friend_record()
            self.save_config()
            self.start_job('sync', [name], '添加好友')

    def toggle_friend(self, name, checked):
        self.store.config['friends'][name]['enabled'] = checked
        self.save_config()
        self.update_numbers()
        self.overview.start.setEnabled(not self.job and bool(self.enabled_friends()))

    def refresh_friends(self):
        self.overview.show_friends(self.store.config['friends'], self.store.directory / 'avatars', bool(self.job))
        self.update_numbers()

    def update_numbers(self):
        friends = self.store.config['friends'].values()
        today = datetime.now().date().isoformat()
        finished = sum(f.get('last_success') == today for f in friends)
        pending = sum(f['enabled'] and f.get('unlit') is True for f in friends)
        known = any(f.get('unlit') is not None for f in friends)
        longest = max((f['days'] for f in friends if f.get('days') is not None), default=None)
        self.overview.update_numbers(finished, pending if known or not friends else None, longest)

    def save_strategy(self):
        view = self.strategy
        try:
            pool = parse_pool(view.pool.toPlainText())
            low, high = view.low.value(), view.high.value()
            if low > high:
                raise ValueError('最短发送间隔不能大于最长发送间隔。')
            clock = view.time.getTime()
            if not clock.isValid():
                raise ValueError('请选择有效的触发时间。')
        except ValueError as exc:
            self.show_dialog('检查续火策略', str(exc))
            return
        self.store.config['strategy'].update(
            schedule=view.enabled.isChecked(), time=clock.toString('HH:mm'),
            delay_min=low, delay_max=high, retries=view.retries.value(), pool=pool
        )
        self.save_config()
        self.show_dialog('策略已保存', '下次续火任务将使用这套策略。')

    def refresh_logs(self, *_):
        self.logs.update_log(self.store.logs)

    def clear_logs(self):
        dialog = MessageBox('清空执行日志', '将删除本地执行日志。', self)
        dialog.yesButton.setText('清空')
        dialog.cancelButton.setText('取消')
        if dialog.exec():
            self.store.logs.clear()
            self.store.save_logs()
            self.refresh_logs()

    def toggle_startup(self, checked):
        old = self.store.config['settings']['startup']
        try:
            set_startup(checked)
            self.store.config['settings']['startup'] = checked
            self.save_config()
        except OSError:
            with QSignalBlocker(self.settings.startup):
                self.settings.startup.setChecked(old)
            self.show_dialog('自启动设置失败', 'Windows 无法保存这项设置。')

    def toggle_tray(self, checked):
        self.store.config['settings']['tray'] = checked
        self.save_config()

    def apply_theme(self):
        choice = self.store.config['settings']['theme']
        dark = self.system_theme if choice == 'system' else choice == 'dark'
        setTheme(Theme.DARK if dark else Theme.LIGHT, save=False)
        background = '#202020' if dark else '#F3F3F3'
        self.body.setStyleSheet(f'QWidget#sparklyBody {{ background: {background}; }}')
        self.queue_caption_frame_update()
        tint = MUTED_DARK if dark else MUTED_LIGHT
        for name, item in self.nav_items.items():
            item.setIcon(design_icon(name, 18, ORANGE if name == 'flame' else tint))
        self.connection_item.badge.refresh_icon()
        self.settings.badge.refresh_icon()
        self.overview.refresh_icons()
        self.logs.refresh_icons()

    def change_theme(self, index):
        if index < 0:
            return
        self.store.config['settings']['theme'] = ['system', 'light', 'dark'][index]
        self.system_theme = darkdetect.isDark()
        self.apply_theme()
        self.save_config()

    def tick(self):
        accent = windows_accent_color()
        if accent != self.system_accent:
            self.system_accent = accent
            for switch in self.findChildren(SwitchButton):
                switch.setCheckedIndicatorColor(accent, accent)
        if self.store.config['settings']['theme'] == 'system':
            dark = darkdetect.isDark()
            if dark != self.system_theme:
                self.system_theme = dark
                self.apply_theme()
        self.update_numbers()
        now = datetime.now()
        config = self.store.config
        rule = config['strategy']
        today = now.date().isoformat()
        if (self.job or not rule['schedule'] or config['last_scheduled_day'] == today
                or now.strftime('%H:%M') < rule['time']):
            return
        names = self.enabled_friends()
        if names:
            config['last_scheduled_day'] = today
            self.save_config()
            self.start_job('send', names, '定时')

    def enabled_friends(self):
        return [name for name, friend in self.store.config['friends'].items() if friend['enabled']]

    def run_batch(self, name=None):
        one = isinstance(name, str)
        self.start_job('send', [name] if one else self.enabled_friends(), '单人' if one else '手动')

    def sync_friends(self):
        self.start_job('sync', self.store.config['friends'], '同步')

    def check_connection(self):
        self.start_job('connection', (), '连接检测')

    def start_job(self, kind, names, trigger):
        if self.job or (kind == 'send' and not names):
            return
        job = Job(kind, names, copy.deepcopy(self.store.config['strategy']), trigger, self)
        self.job = job
        self.outcome = {}
        self.progress = None
        job.status.connect(self.handle_status)
        job.progress.connect(self.handle_progress)
        job.metadata.connect(self.update_metadata)
        job.entry.connect(self.append_log)
        job.connection.connect(self.connection_changed)
        job.outcome.connect(self.capture_outcome)
        job.finished.connect(self.job_finished)
        self.refresh_friends()
        self.settings.detect.setEnabled(False)
        self.settings.sync.setEnabled(False)
        self.overview.set_operation('正在准备…')
        self.session_worker.submit(job)

    def handle_status(self, text):
        self.overview.set_operation(text, self.progress)

    def handle_progress(self, current, total):
        self.progress = (current, total)
        self.overview.set_operation(f'已处理 {current} / {total} 位好友', self.progress)

    def update_metadata(self, data):
        friends = self.store.config['friends']
        friend = friends.setdefault(data['name'], friend_record())
        friend['unlit'] = data['unlit']
        friend['days'] = data['days']
        if data['avatar']:
            friend['avatar'] = data['avatar']

    def append_log(self, record):
        self.store.logs.append(record)
        self.store.save_logs()
        if record['status'] == '成功' and record['name'] in self.store.config['friends']:
            self.store.config['friends'][record['name']]['last_success'] = record['time'][:10]
            self.save_config()
            self.update_numbers()
        self.refresh_logs()

    def connection_changed(self, ok, text):
        elapsed = text.partition('，耗时 ')[2] if ok else ''
        detail = '在线' if ok else '查看连接设置'
        if elapsed:
            detail += f' · {elapsed}'
        self.connection_item.badge.update_connection(ok, detail)
        self.settings.badge.update_connection(ok, text)

    def capture_outcome(self, outcome):
        self.outcome = outcome

    def job_finished(self):
        job = self.job
        self.job = None
        self.settings.detect.setEnabled(True)
        self.settings.sync.setEnabled(True)
        self.save_config()
        self.refresh_friends()
        result = self.outcome
        if 'error' in result:
            summary = result['error']
            if job.kind == 'send':
                self.append_log({
                    'time': datetime.now().isoformat(timespec='seconds'), 'name': '—', 'status': '失败',
                    'content': '', 'detail': summary, 'source': job.trigger, 'attempts': 0,
                })
        elif job.kind == 'connection':
            summary = self.settings.connection.text()
        elif job.kind == 'sync':
            summary = f'已同步 {result.get("synced", 0)} 位好友'
            if result.get('missing'):
                summary += ' · 未匹配 ' + '、'.join(result['missing'])
        else:
            counts = result.get('counts', {})
            summary = ' · '.join(f'{key} {counts.get(key, 0)}' for key in ('成功', '失败', '跳过'))
        self.overview.set_operation(summary)
        job.deleteLater()


def main():
    use_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName('火花')
    app.setQuitOnLastWindowClosed(False)
    setFontFamilies(['Segoe UI Variable', 'Segoe UI', 'Microsoft YaHei UI', 'Microsoft YaHei'])
    setThemeColor('#505050', save=False)
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        # Older builds use this lock for the same browser profile.
        lock = QLockFile(str(DATA / 'huohua.lock'))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            if '--tray' not in sys.argv:
                QMessageBox.information(None, '火花', '火花已在运行，请从系统托盘打开。')
            return 0
        window = Window(Store())
    except (ValueError, OSError) as exc:
        QMessageBox.critical(None, '火花无法启动', str(exc))
        return 1
    if '--tray' not in sys.argv or not window.tray.isVisible():
        window.show()
    QTimer.singleShot(500, window.tick)
    try:
        return app.exec()
    finally:
        window.session_worker.shutdown()
