"""Fluent views and controls for the Windows client."""
from pathlib import Path

from PySide6.QtCore import Qt, QTime
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget, QHeaderView, QTableWidgetItem
from qfluentwidgets import (
    AvatarWidget, BodyLabel, CaptionLabel, ComboBox, HorizontalSeparator, ImageLabel,
    IndeterminateProgressBar, LineEdit, MessageBoxBase, NavigationWidget,
    PrimaryPushButton, ProgressBar, PushButton, ScrollArea, SpinBox, StrongBodyLabel,
    SubtitleLabel, SwitchButton, TableWidget, TextEdit, TimePicker, isDarkTheme,
    setCustomStyleSheet,
)
from qfluentwidgets.common.style_sheet import CustomStyleSheet, setStyleSheet

from .design_icons import design_icon, icon_pixmap

ORANGE = '#FF5722'
MUTED_LIGHT = '#5D5D5D'
MUTED_DARK = '#A0A0A0'
PLAIN_TEXT = Qt.TextFormat.PlainText
EMBER_GRADIENT = 'qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FF5722, stop:1 #FF6B35)'


def pill(checked, name, accent):
    switch = SwitchButton()
    switch.setOnText('')
    switch.setOffText('')
    switch.label.hide()
    switch.hBox.setContentsMargins(0, 0, 0, 0)
    switch.setFixedWidth(switch.indicator.width())
    switch.setCheckedIndicatorColor(accent, accent)
    switch.setChecked(checked)
    switch.setAccessibleName(name)
    switch.indicator.setAccessibleName(name)
    return switch


def label(cls, value, parent=None):
    widget = cls(value, parent)
    widget.setTextFormat(PLAIN_TEXT)
    return widget


def caption(text):
    widget = label(CaptionLabel, text)
    widget.setTextColor(MUTED_LIGHT, MUTED_DARK)
    return widget


def design_card():
    widget = QFrame()
    widget.setObjectName('designCard')
    style = CustomStyleSheet(widget).setCustomStyleSheet(
        'QFrame#designCard {background:#FFF; border:1px solid #EAEAEA; border-radius:8px;}',
        'QFrame#designCard {background:#2C2C2C; border:1px solid #3C3C3C; border-radius:8px;}',
    )
    setStyleSheet(widget, style)
    return widget


def connection_icon(size, ok=None):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawPixmap(0, 0, icon_pixmap('app', size - 2))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#2C2C2C' if isDarkTheme() else 'white'))
    painter.drawEllipse(size - 13, size - 13, 13, 13)
    painter.setBrush(QColor('#10B981' if ok else '#D85945' if ok is False else '#909090'))
    painter.drawEllipse(size - 11, size - 11, 9, 9)
    painter.end()
    return pixmap


class ConnectionBadge(QWidget):
    def __init__(self, size):
        super().__init__()
        self.size_px = size
        self.online = None
        self.avatar = ImageLabel()
        self.avatar.setFixedSize(size, size)
        self.title = StrongBodyLabel('抖音连接')
        self.detail = caption('尚未检测')
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self.title)
        text.addWidget(self.detail)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(self.avatar)
        row.addLayout(text, 1)
        self.refresh_icon()

    def refresh_icon(self):
        self.avatar.setImage(connection_icon(self.size_px, self.online))
        self.avatar.setFixedSize(self.size_px, self.size_px)

    def update_connection(self, online, detail):
        self.online = online
        self.title.setText('抖音已连接' if online else '抖音未连接')
        self.detail.setText(detail)
        self.refresh_icon()


class SidebarConnection(NavigationWidget):
    def __init__(self):
        super().__init__(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName('抖音连接与设置')
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.badge = ConnectionBadge(30)
        self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.card = design_card()
        self.card.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row = QHBoxLayout(self.card)
        row.setContentsMargins(10, 8, 10, 8)
        row.addWidget(self.badge)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.card)

    def setCompacted(self, isCompacted):
        super().setCompacted(isCompacted)
        self.setFixedHeight(56)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.click()
            event.accept()
        else:
            super().keyPressEvent(event)


class FriendName(BodyLabel):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.setTextFormat(PLAIN_TEXT)
        self.setToolTip(name)
        self.setAccessibleName(name)

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(0)
        return size

    def resizeEvent(self, event):
        self.setText(self.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideRight, self.width()))
        super().resizeEvent(event)


class Page(ScrollArea):
    def __init__(self, route, title, note, parent):
        super().__init__(parent)
        self.setObjectName(route)
        self.setWidgetResizable(True)
        self.setStyleSheet('ScrollArea {background:transparent; border:none;}')
        self.viewport().setStyleSheet('background:transparent;')
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setStyleSheet('QWidget#pageContent {background: transparent;}')
        content.setObjectName('pageContent')
        self.setWidget(content)
        frame = QWidget()
        frame.setMaximumWidth(876)
        canvas = QHBoxLayout(content)
        canvas.setContentsMargins(0, 0, 0, 0)
        canvas.setSpacing(0)
        canvas.addStretch(1)
        canvas.addWidget(frame, 1000)
        canvas.addStretch(1)
        self.body = QVBoxLayout(frame)
        self.body.setContentsMargins(28, 28, 28, 28)
        self.body.setSpacing(20)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        title_label = SubtitleLabel(title)
        title_label.pixelFontSize = 22
        heading.addWidget(title_label)
        heading.addWidget(caption(note))
        self.toolbar = QHBoxLayout()
        self.toolbar.addLayout(heading, 1)
        self.toolbar.setSpacing(10)
        self.body.addLayout(self.toolbar)


class AddFriendDialog(MessageBoxBase):
    def __init__(self, existing, parent):
        super().__init__(parent)
        self.existing = existing
        self.widget.setMinimumWidth(390)
        self.input = LineEdit()
        self.input.setPlaceholderText('输入抖音聊天列表中显示的昵称')
        self.input.setMaxLength(120)
        self.error = CaptionLabel('')
        self.viewLayout.addWidget(SubtitleLabel('添加好友'))
        self.viewLayout.addWidget(self.input)
        self.viewLayout.addWidget(self.error)
        self.yesButton.setText('添加')
        self.cancelButton.setText('取消')
        self.input.returnPressed.connect(self.yesButton.click)
        self.input.setFocus()

    def validate(self):
        name = self.input.text().strip()
        if not name or name in self.existing:
            self.error.setText('这个好友已添加。' if name else '请输入昵称。')
            return False
        return True


class Overview(Page):
    def __init__(self, window):
        super().__init__('overview', '火花总览', '每日定时自动互动，保持抖音好友聊天火花不断', window)
        self.window = window
        self.add = PushButton('添加好友')
        self.add.setMinimumSize(102, 34)
        setCustomStyleSheet(self.add,
            'PushButton {background:#FFF; border:1px solid #E8E8E8; border-radius:6px;}'
            'PushButton:hover {background:#F3F3F3;}',
            'PushButton {background:#2C2C2C; border:1px solid #424242; border-radius:6px;}'
            'PushButton:hover {background:#393939;}',
        )
        self.start = PrimaryPushButton('立即续火')
        self.start.setIcon(design_icon('flame', 16, '#FFFFFF', '#FFFFFF', 0.25))
        self.start.setMinimumSize(106, 34)
        primary_style = f"""
            PrimaryPushButton {{background:{EMBER_GRADIENT}; color:white; border:0; border-radius:6px;}}
            PrimaryPushButton:hover {{background:#F45B28;}}
            PrimaryPushButton:pressed {{background:#E94E1C;}}
            PrimaryPushButton:disabled {{background:rgba(255,87,34,0.55); color:white;}}
        """
        setCustomStyleSheet(self.start, primary_style, primary_style)
        self.toolbar.addWidget(self.add)
        self.toolbar.addWidget(self.start)
        self.add.clicked.connect(window.add_friend)
        self.start.clicked.connect(window.run_batch)

        self.note = caption('')
        self.note.setWordWrap(True)
        self.busy_bar = IndeterminateProgressBar()
        self.bar = ProgressBar()
        self.busy_bar.setCustomBarColor(ORANGE, ORANGE)
        self.bar.setCustomBarColor(ORANGE, ORANGE)
        for widget in (self.note, self.busy_bar, self.bar):
            self.body.addWidget(widget)
            widget.hide()
        self.busy_bar.stop()

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.numbers = []
        self.units = []
        for title, suffix in (('今日已续', '人'), ('待续好友', '人'), ('最长火花', '天')):
            card = design_card()
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.setSpacing(4)
            layout.addWidget(caption(title))
            number = SubtitleLabel('—')
            number.pixelFontSize = 22
            unit = caption(suffix)
            value = QHBoxLayout()
            value.setSpacing(4)
            value.addWidget(number, 0, Qt.AlignmentFlag.AlignBaseline)
            value.addWidget(unit, 0, Qt.AlignmentFlag.AlignBaseline)
            value.addStretch()
            layout.addLayout(value)
            stats.addWidget(card, 1)
            self.numbers.append(number)
            self.units.append(unit)
        self.numbers[1].setTextColor(ORANGE, ORANGE)
        self.body.addLayout(stats)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(8)
        self.body.addLayout(self.rows)
        self.body.addStretch(1)

    def update_numbers(self, finished, pending, longest):
        for number, unit, value in zip(self.numbers, self.units, (finished, pending, longest)):
            number.setText(str(value) if value is not None else '—')
            unit.setVisible(value is not None)

    def refresh_icons(self):
        self.add.setIcon(design_icon('plus', 16, MUTED_DARK if isDarkTheme() else MUTED_LIGHT))
        for index in range(self.rows.count()):
            row = self.rows.itemAt(index).widget()
            flame = row.findChild(ImageLabel, 'streakFlame')
            if flame is not None:
                self.update_flame_icon(flame)

    @staticmethod
    def update_flame_icon(icon):
        lit = icon.property('lit')
        color = ORANGE if lit else '#A0A0A0' if isDarkTheme() else '#939393'
        icon.setImage(icon_pixmap('flame', 16, color, color if lit else 'none', 0.20))
        icon.setFixedSize(16, 16)

    def show_friends(self, friends, avatar_directory: Path, busy):
        while self.rows.count():
            widget = self.rows.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self.start.setEnabled(not busy and any(f['enabled'] for f in friends.values()))
        self.add.setEnabled(not busy)
        if not friends:
            empty = design_card()
            layout = QVBoxLayout(empty)
            layout.setContentsMargins(18, 18, 18, 18)
            layout.addWidget(StrongBodyLabel('还没有好友'))
            layout.addWidget(caption('按昵称添加好友，或在「连接与设置」同步抖音火花好友。'))
            self.rows.addWidget(empty)
        for name, data in friends.items():
            self.rows.addWidget(self.friend_row(name, data, avatar_directory, busy))

    def friend_row(self, name, data, avatar_directory, busy):
        card = design_card()
        card.setMinimumHeight(62)
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(12)
        filename = Path(data.get('avatar', '')).name
        source = QPixmap(str(avatar_directory / filename)) if filename else QPixmap()
        if source.isNull():
            source = QPixmap(36, 36)
            source.fill(QColor('#E2E2E2'))
            painter = QPainter(source)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#858585'))
            painter.drawEllipse(13, 7, 10, 10)
            painter.drawRoundedRect(9, 19, 18, 11, 6, 6)
            painter.end()
        avatar = AvatarWidget(source)
        avatar.setRadius(18)
        row.addWidget(avatar)
        title = FriendName(name)
        row.addWidget(title, 1)
        streak = QHBoxLayout()
        streak.setSpacing(4)
        icon = ImageLabel(card)
        icon.setObjectName('streakFlame')
        icon.setFixedSize(16, 16)
        unlit = data.get('unlit')
        lit = unlit is False
        icon.setProperty('lit', lit)
        self.update_flame_icon(icon)
        icon.setHidden(unlit is None)
        streak.addWidget(icon)
        text = '—' if data.get('days') is None else f'{data["days"]} 天'
        days = StrongBodyLabel(text)
        streak.addWidget(days)
        row.addLayout(streak)
        one = PushButton('续火')
        one.setMinimumSize(48, 28)
        if unlit is not True:
            setCustomStyleSheet(one,
                'PushButton[hasIcon=false] {background:#F4F4F4; color:#5D5D5D; border:0; border-radius:6px; padding:3px 8px;}'
                'PushButton:hover {background:#ECECEC;}',
                'PushButton[hasIcon=false] {background:#373737; color:#A0A0A0; border:0; border-radius:6px; padding:3px 8px;}'
                'PushButton:hover {background:#404040;}',
            )
        else:
            deferred_style = """
                PushButton[hasIcon=false] {background:rgba(255,87,34,0.10); color:#FF5722;
                    border:0; border-radius:6px; padding:3px 8px;}
                PushButton:hover {background:#FF5722; color:white;}
                PushButton:disabled {background:rgba(127,127,127,0.10); color:#888;}
            """
            setCustomStyleSheet(one, deferred_style, deferred_style)
        one.setAccessibleName(f'给 {name} 续火')
        if unlit is None:
            one.setToolTip('点击后读取抖音的火花状态')
        one.setEnabled(not busy)
        one.clicked.connect(lambda _checked=False: self.window.run_batch(name))
        row.addWidget(one)
        toggle = pill(data['enabled'], f'{name} 自动续火', self.window.system_accent)
        toggle.setEnabled(not busy)
        toggle.setToolTip('纳入批量续火与每日定时')
        toggle.checkedChanged.connect(lambda checked: self.window.toggle_friend(name, checked))
        row.addWidget(toggle)
        return card

    def set_operation(self, text, progress=None):
        self.note.setText(text)
        self.note.setVisible(bool(text))
        if progress:
            self.busy_bar.stop()
            self.busy_bar.hide()
            current, total = progress
            self.bar.setRange(0, max(1, total))
            self.bar.setValue(current)
            self.bar.show()
        else:
            self.bar.hide()
            if self.window.job:
                self.busy_bar.show()
                self.busy_bar.start()
            else:
                self.busy_bar.stop()
                self.busy_bar.hide()


def setting_row(layout, title, description, *controls, icon=None):
    card = QWidget()
    row = QHBoxLayout(card)
    row.setContentsMargins(20, 14, 20, 14)
    row.setSpacing(14)
    if icon:
        highlighted = icon in {'clock', 'shuffle'}
        tint = ORANGE if highlighted else MUTED_LIGHT
        badge = QWidget()
        badge.setFixedSize(32, 32)
        badge.setObjectName('settingIcon')
        background = 'rgba(255,87,34,0.12)' if highlighted else 'rgba(128,128,128,0.09)'
        badge.setStyleSheet(
            f'QWidget#settingIcon {{background:{background}; border-radius:6px;}}'
        )
        mark = ImageLabel(icon_pixmap(icon, 16, tint), badge)
        mark.setFixedSize(16, 16)
        mark.move(8, 8)
        row.addWidget(badge)
    copy = QVBoxLayout()
    copy.setSpacing(3)
    copy.addWidget(StrongBodyLabel(title))
    note = caption(description)
    note.setWordWrap(True)
    copy.addWidget(note)
    row.addLayout(copy, 1)
    for control in controls:
        row.addWidget(control)
    layout.addWidget(card)


def settings_group(layout):
    card = design_card()
    rows = QVBoxLayout(card)
    rows.setContentsMargins(0, 0, 0, 0)
    rows.setSpacing(0)
    layout.addWidget(card)
    return rows


class Strategy(Page):
    def __init__(self, window, data):
        super().__init__('strategy', '续火策略', '配置每日任务和发送内容。', window)
        rows = settings_group(self.body)
        self.enabled = pill(data['schedule'], '每日自动续火', window.system_accent)
        self.time = TimePicker()
        # TimePicker distinguishes an uninitialized clock from 00:00 by
        # testing isNull(). A hidden nonzero second preserves midnight.
        clock = QTime.fromString(data['time'], 'HH:mm')
        self.time.setTime(clock if not clock.isNull() else QTime(0, 0, 1))
        setting_row(rows, '每日定时触发时间', '按电脑本地时间运行，客户端需保持运行。',
                    self.time, self.enabled, icon='clock')
        rows.addWidget(HorizontalSeparator())
        self.low, self.high = SpinBox(), SpinBox()
        for control, key in ((self.low, 'delay_min'), (self.high, 'delay_max')):
            control.setRange(0, 300)
            control.setValue(data[key])
            control.setSuffix(' 秒')
        self.low.setAccessibleName('最短发送间隔')
        self.high.setAccessibleName('最长发送间隔')
        setting_row(rows, '随机发送间隔', '每位好友之间从区间内选取等待时长。',
                    self.low, BodyLabel('至'), self.high, icon='shuffle')
        rows.addWidget(HorizontalSeparator())
        setting_row(rows, '续火消息模板', '每行一条，随机抽取。抖音表情格式为「表情：续火花」。',
                    icon='message-square')
        self.pool = TextEdit()
        self.pool.setMinimumHeight(112)
        self.pool.setPlainText('\n'.join(
            f'表情：{item["value"]}' if item['kind'] == 'sticker' else item['value'] for item in data['pool']
        ))
        pool_layout = QHBoxLayout()
        pool_layout.setContentsMargins(20, 0, 20, 14)
        pool_layout.addWidget(self.pool)
        rows.addLayout(pool_layout)
        rows.addWidget(HorizontalSeparator())
        self.retries = SpinBox()
        self.retries.setRange(0, 5)
        self.retries.setValue(data['retries'])
        self.retries.setSuffix(' 次')
        setting_row(rows, '发送失败自动重试', '对明确失败的发送重试。', self.retries, icon='rotate-ccw')
        save = PrimaryPushButton('保存策略')
        save.clicked.connect(window.save_strategy)
        self.body.addWidget(save, 0, Qt.AlignmentFlag.AlignRight)
        self.body.addStretch()


class Logs(Page):
    def __init__(self, window):
        super().__init__('logs', '执行日志', '查看每次续火的发送内容与结果。', window)
        self.filter = ComboBox()
        self.filter.addItems(['全部状态', '成功', '失败', '跳过'])
        self.filter.currentTextChanged.connect(window.refresh_logs)
        self.clear = PushButton('清空日志')
        self.clear.clicked.connect(window.clear_logs)
        self.toolbar.addWidget(self.filter)
        self.toolbar.addWidget(self.clear)
        self.table = TableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(['时间', '抖音名字', '触发方式', '发送内容', '状态'])
        self.table.setEditTriggers(TableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 122)
        self.table.setColumnWidth(2, 80)
        self.table.setColumnWidth(4, 78)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(320)
        self.empty = caption('')
        card = design_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty, 0, Qt.AlignmentFlag.AlignHCenter)
        self.body.addWidget(card, 1)

    def refresh_icons(self):
        self.clear.setIcon(design_icon('trash-2', 14, MUTED_DARK if isDarkTheme() else MUTED_LIGHT))

    def update_log(self, logs):
        choice = self.filter.currentText()
        records = [x for x in reversed(logs) if choice == '全部状态' or choice == x['status']]
        self.empty.setContentsMargins(0, 12, 0, 12)
        self.empty.setText('暂无符合条件的日志')
        self.empty.setVisible(not records)
        self.table.setRowCount(len(records))
        for index, record in enumerate(records):
            values = (record['time'].replace('T', ' '), record['name'], record['source'],
                      record['content'] or '—', record['status'])
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(record['detail'] if column == 4 else value)
                if column == 4:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(index, column, item)


class Settings(Page):
    def __init__(self, window, data):
        super().__init__('settings', '连接与设置', '管理抖音网页连接和 Windows 客户端偏好。', window)
        card = design_card()
        row = QHBoxLayout(card)
        row.setContentsMargins(20, 16, 20, 16)
        row.setSpacing(10)
        self.badge = ConnectionBadge(42)
        self.badge.title.setText('抖音网页 · Microsoft Edge')
        self.connection = self.badge.detail
        self.connection.setWordWrap(True)
        row.addWidget(self.badge, 1)
        self.detect = PushButton('测试连接')
        self.detect.clicked.connect(window.check_connection)
        self.sync = PushButton('同步好友')
        self.sync.clicked.connect(window.sync_friends)
        row.addWidget(self.sync)
        row.addWidget(self.detect)
        self.body.addWidget(card)
        rows = settings_group(self.body)
        self.startup = pill(data['startup'], '开机自启动', window.system_accent)
        self.startup.checkedChanged.connect(window.toggle_startup)
        setting_row(rows, '开机自动启动', '登录 Windows 后在后台运行火花。', self.startup)
        rows.addWidget(HorizontalSeparator())
        tray = pill(data['tray'], '关闭窗口时最小化到托盘', window.system_accent)
        tray.checkedChanged.connect(window.toggle_tray)
        setting_row(rows, '关闭窗口时最小化到系统托盘', '在托盘继续执行已启用的定时任务。', tray)
        rows.addWidget(HorizontalSeparator())
        self.theme = ComboBox()
        self.theme.addItems(['跟随系统', '浅色', '深色'])
        self.theme.setCurrentIndex(['system', 'light', 'dark'].index(data['theme']))
        self.theme.currentIndexChanged.connect(window.change_theme)
        setting_row(rows, '界面主题', '选择火花的外观。', self.theme)
        about = settings_group(self.body)
        setting_row(about, '关于 火花', 'Sparkly · 版本 0.2', caption('Windows 11'), icon='app')
        self.body.addStretch()
