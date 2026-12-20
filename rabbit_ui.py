"""兔司令双主题界面；与 ADB 工作线程分离。"""
import os
import sys
from PyQt6.QtCore import Qt, QEasingCurve, QPointF, QRectF, QSize, QTimer, QVariantAnimation
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                         QPen, QPixmap, QIcon, QTransform)
from PyQt6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QScrollArea, QMenu, QSizePolicy,
                             QGraphicsDropShadowEffect)
from PyQt6.QtGui import QLinearGradient


NIGHT_PALETTE = dict(
    bg='#121925', card='#1E293B', text='#F2F0ED', muted='#ABB6C7',
    border='#354156', hero='#2C3548', accent='#EDC6B1', onaccent='#202B40',
    hover='#F7D9C8', track='#131E2E', disabled='#2B3648', dim='#8F9CAF',
)


def asset(name):
    return os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(__file__)), 'assets', name)


GLASS_STYLES = {
    'liquid': ('液态彩玻', ('#62C8FF', '#BA9CFF', '#5BE6CE', '#63A9FF', '#6DF3B3')),
    'aurora': ('极光虹彩', ('#54E3FF', '#E598FF', '#86F1DE', '#939BFF', '#69FFE4')),
    'frost': ('柔和磨砂', ('#9CBAC9', '#ACA9C8', '#91BDB7', '#99B5D0', '#9BD2B5')),
}


def glass_surface(scheme, color, state='normal', use_aurora_highlight=True):
    if state == 'pressed':
        colors = ('#151C2E', '#202A40', QColor(color).darker(230).name())
    else:
        strength = {'liquid': 145, 'aurora': 180, 'frost': 190}[scheme]
        boost = 30 if state == 'hover' else 0
        colors = (QColor(color).darker(strength - boost).name(),
                  '#28354B' if scheme == 'frost' else '#172238',
                  '#A983F5' if scheme == 'aurora' and use_aurora_highlight
                  else QColor(color).darker(strength + 25 - boost).name())
    x = 1 if scheme == 'aurora' else 0
    return (f'qlineargradient(x1:0,y1:0,x2:{x},y2:1, '
            f'stop:0 {colors[0]}, stop:0.48 {colors[1]}, stop:1 {colors[2]})')


class BannerCarousel(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        names = (
            'banner-deep-sea.png', 'banner-bamboo.png', 'banner-forge.png',
            'banner-library.png', 'banner-oasis.png',
        )
        self.images = [(page, pixmap) for page, name in enumerate(names, 1)
                       if not (pixmap := QPixmap(asset(name))).isNull()]
        self.index = 0
        self.drag_start = None
        self.offset = 0
        self.direction = 1
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(360)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.set_offset)
        self.animation.finished.connect(self.finish_slide)
        self.slide_step = 0
        self.timer = QTimer(self)
        self.timer.setInterval(6000)
        self.timer.timeout.connect(lambda: self.advance(1))
        if len(self.images) > 1:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.setToolTip('向左拖动查看下一张，向右拖动查看上一张')
            self.timer.start()

    def advance(self, step):
        self.timer.stop()
        self.slide_step = step
        if step:
            self.direction = step
        target = -step * (self.width() - 2)
        if self.offset == target:
            self.finish_slide()
            return
        self.animation.setStartValue(self.offset)
        self.animation.setEndValue(target)
        self.animation.start()

    def set_offset(self, value):
        self.offset = value
        self.update()

    def finish_slide(self):
        self.index = (self.index + self.slide_step) % len(self.images)
        self.offset = 0
        self.update()
        self.timer.start()

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton and len(self.images) > 1
                and self.animation.state() != QVariantAnimation.State.Running
                and event.position().y() < self.height() - 25):
            self.timer.stop()
            self.drag_start = event.position().x()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_start is not None:
            distance = int(event.position().x() - self.drag_start)
            travel = self.width() - 2
            self.offset = max(-travel, min(travel, distance))
            if self.offset:
                self.direction = -1 if self.offset > 0 else 1
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.drag_start is None:
            super().mouseReleaseEvent(event)
            return
        distance = event.position().x() - self.drag_start
        travel = self.width() - 2
        self.offset = max(-travel, min(travel, int(distance)))
        if self.offset:
            self.direction = -1 if self.offset > 0 else 1
        self.drag_start = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.advance((-1 if distance > 0 else 1) if abs(distance) >= 40 else 0)

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self.images:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, '横幅图片未加载')
            return
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -25)
        rounded = QPainterPath()
        rounded.addRoundedRect(frame, 17, 17)
        painter.save()
        painter.setClipPath(rounded)
        painter.fillPath(rounded, QColor('#091424'))
        self.draw_banner(painter, frame.translated(self.offset, 0), self.index)
        if self.offset:
            neighbor = (self.index + self.direction) % len(self.images)
            self.draw_banner(painter, frame.translated(self.offset + self.direction * frame.width(), 0), neighbor)
        painter.restore()
        painter.setPen(QPen(QColor('#385581'), 1))
        painter.drawPath(rounded)
        for index, (page, _) in enumerate(self.images):
            x = (self.width() - len(self.images) * 27) / 2 + index * 27
            marker = QRectF(x + 4, self.height() - 21, 19, 19)
            selected = index == self.index
            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor('#284F7F'))
                painter.drawEllipse(marker)
            painter.setPen(QColor('#FFFFFF' if selected else '#ABB6C7'))
            painter.drawText(marker, Qt.AlignmentFlag.AlignCenter, str(page))

    def draw_banner(self, painter, frame, index):
        pixmap = self.images[index][1]
        source = QRectF(pixmap.rect())
        # Fill the carousel frame edge to edge; the new panoramic artwork is
        # intentionally wider than the viewport, so crop only its outer edges.
        scale = max(frame.width() / source.width(), frame.height() / source.height())
        target = QRectF(0, 0, source.width() * scale, source.height() * scale)
        target.moveCenter(frame.center())
        painter.drawPixmap(target, pixmap, source)
        page = self.images[index][0]
        copy = {
            1: ('深海巡航，连接尽在掌握', '设备状态，实时查看', 'USB 直连 · Wi-Fi 无线'),
            2: ('竹影随行，消息不曾遗漏', '微信短信，及时查看', '通知提醒 · 多机管理'),
            3: ('连接如火，操作随心', '投屏控制，一键开启', '设备连接 · 操作便捷'),
            4: ('万千讯息，一屏尽览', '通知历史，随时查阅', '微信短信 · 集中查看'),
            5: ('沙海远行，连接一路相随', '多台设备，一处掌控', '连接状态 · 实时掌握'),
        }[page]
        text_colors = {
            1: (('#70F4FF', '#FFFFFF'), ('#D8FFFF', '#69D8FF'), ('#FFBD83', '#78EFFF')),
            2: (('#A5FFD6', '#FFF1A8'), ('#E5FFDC', '#73E7BC'), ('#FFDB84', '#9CF5D4')),
            3: (('#FFAD69', '#FFF0BD'), ('#FFE8D1', '#FF8C68'), ('#FFD677', '#FF9A7A')),
            4: (('#D7ADFF', '#FFFFFF'), ('#EDE1FF', '#BDA0FF'), ('#FFCE81', '#BCA6FF')),
            5: (('#FFD78B', '#FFFFFF'), ('#FFF1CC', '#79E9E1'), ('#7DE6EF', '#FFD185')),
        }[page]
        self.draw_banner_copy(painter, frame, copy, (20, 15, 12), text_colors)

    def draw_banner_copy(self, painter, frame, copy, sizes, text_colors):
        # Text sits directly over the artwork; a dark outline and soft offset
        # shadow keep it readable without covering the scene with a panel.
        text_area = QRectF(frame.x() + frame.width() * 0.045,
                           frame.y() + frame.height() * 0.20,
                           frame.width() * 0.51,
                           frame.height() * 0.61)
        painter.save()
        font = QFont('Microsoft YaHei UI')
        font.setBold(True)
        row_height = text_area.height() / 3
        for row_index, (text, size, colors) in enumerate(zip(copy, sizes, text_colors)):
            line = QRectF(text_area.x(), text_area.y() + row_index * row_height,
                          text_area.width(), row_height)
            font.setPixelSize(size)
            metrics = QFontMetricsF(font)
            measured_width = metrics.horizontalAdvance(text)
            if measured_width > line.width():
                font.setPixelSize(max(1, int(size * line.width() / measured_width)))
                metrics = QFontMetricsF(font)
            painter.setFont(font)
            baseline = line.center().y() + (metrics.ascent() - metrics.descent()) / 2
            path = QPainterPath()
            path.addText(line.x(), baseline, font, text)
            bounds = path.boundingRect()
            gradient = QLinearGradient(bounds.left(), bounds.top(), bounds.right(), bounds.bottom())
            gradient.setColorAt(0, QColor(colors[0]))
            gradient.setColorAt(1, QColor(colors[1]))
            shadow = QTransform()
            shadow.translate(1.2, 1.8)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 4, 14, 210))
            painter.drawPath(shadow.map(path))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor('#071426'), 2.2, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawPath(path)
        painter.restore()


class PremiumButton(QPushButton):
    def __init__(self, text, is_primary=False, is_danger=False, parent=None):
        super().__init__(text, parent)
        self.setProperty('kind', 'primary' if is_primary else 'secondary')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)

    def set_loading(self, loading, text='处理中…'):
        self.setEnabled(not loading)
        if loading:
            self.old_text = self.text()
            self.setText(text)
        elif hasattr(self, 'old_text'):
            self.setText(self.old_text)



class HeaderTitle(QLabel):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = self.font()
        metrics = QFontMetricsF(font)
        baseline = (self.height() - metrics.height()) / 2 + metrics.ascent()
        first, rest = self.text()[0], self.text()[1:]
        accent = QPainterPath()
        accent.addText(0, baseline, font, first)
        bounds = accent.boundingRect()
        gradient = QLinearGradient(0, bounds.top(), 0, bounds.bottom())
        gradient.setColorAt(0, QColor('#E4F7FF'))
        gradient.setColorAt(1, QColor('#77CFFF'))
        painter.fillPath(accent, gradient)
        painter.setFont(font)
        painter.setPen(QColor(NIGHT_PALETTE['text']))
        painter.drawText(QRectF(metrics.horizontalAdvance(first), 0, self.width(), self.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, rest)


def header_button_icon(role, color):
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(color), 1.3, cap=Qt.PenCapStyle.RoundCap))
        if role == 'ThemeButton':
            circle = QRectF(2.5, 2.5, 11, 11)
            painter.drawEllipse(circle)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawChord(circle, 90 * 16, 180 * 16)
        else:
            door = QPainterPath()
            door.moveTo(7, 2.5)
            door.lineTo(3, 2.5)
            door.lineTo(3, 13.5)
            door.lineTo(7, 13.5)
            painter.drawPath(door)
            arrow = QPainterPath()
            arrow.moveTo(10, 5)
            arrow.lineTo(13, 8)
            arrow.lineTo(10, 11)
            arrow.moveTo(6, 8)
            arrow.lineTo(13, 8)
            painter.drawPath(arrow)
    return QIcon(pixmap)


def notification_bell_icon(color='#E8F4FF'):
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(color), 1.8, cap=Qt.PenCapStyle.RoundCap))
        bell = QPainterPath()
        bell.moveTo(5, 16.5)
        bell.cubicTo(6.3, 15.2, 6.8, 13.7, 6.8, 11)
        bell.cubicTo(6.8, 7.1, 8.5, 5, 12, 5)
        bell.cubicTo(15.5, 5, 17.2, 7.1, 17.2, 11)
        bell.cubicTo(17.2, 13.7, 17.7, 15.2, 19, 16.5)
        painter.drawPath(bell)
        painter.drawLine(QPointF(5, 16.5), QPointF(19, 16.5))
        painter.drawArc(QRectF(9, 17, 6, 4), 180 * 16, 180 * 16)
        painter.drawEllipse(QRectF(11.1, 2.5, 1.8, 1.8))
    return QIcon(pixmap)


class RefreshButton(PremiumButton):
    def __init__(self):
        super().__init__('刷新设备')
        self.setObjectName('RefreshButton')
        self.setFixedWidth(112)
        self.spin = QVariantAnimation(self)
        self.spin.setDuration(1000)
        self.spin.setLoopCount(-1)
        self.spin.setStartValue(0.0)
        self.spin.setEndValue(360.0)
        self.spin.valueChanged.connect(self.draw_icon)
        self.draw_icon(0)

    def draw_icon(self, angle):
        pixmap = QPixmap(16, 16)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(8, 8)
            painter.rotate(angle)
            painter.setPen(QPen(QColor('#BCEAFF'), 1.5, cap=Qt.PenCapStyle.RoundCap))
            painter.drawArc(QRectF(-5, -5, 10, 10), 45 * 16, 270 * 16)
            arrow = QPainterPath()
            arrow.moveTo(0.5, 3.5)
            arrow.lineTo(3.5, 3.5)
            arrow.lineTo(3.5, 6.5)
            painter.drawPath(arrow)
        icon = QIcon(pixmap)
        icon.addPixmap(pixmap, QIcon.Mode.Disabled)
        self.setIcon(icon)

    def set_scanning(self, scanning):
        self.setEnabled(not scanning)
        self.setText('扫描中…' if scanning else '刷新设备')
        if scanning:
            self.spin.start()
        else:
            self.spin.stop()
            self.draw_icon(0)


class BreathingStatusLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.breath_value = 0.0
        self.breath_animation = QVariantAnimation(self)
        self.breath_animation.setDuration(1500)
        self.breath_animation.setLoopCount(-1)
        self.breath_animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.breath_animation.setStartValue(0.0)
        self.breath_animation.setKeyValueAt(0.5, 1.0)
        self.breath_animation.setEndValue(0.0)
        self.breath_animation.valueChanged.connect(self._set_breath_value)

    def _set_breath_value(self, value):
        self.breath_value = float(value)
        self.update()

    def set_online_breathing(self, enabled):
        if enabled and self.breath_animation.state() != QVariantAnimation.State.Running:
            self.breath_animation.start()
        elif not enabled:
            self.breath_animation.stop()
            self.breath_value = 0.0
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.breath_animation.state() != QVariantAnimation.State.Running:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(12, self.height() / 2)
        radius = 3.0 + 0.6 * self.breath_value
        halo_radius = radius + 2.8 * self.breath_value
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(57, 217, 120, int(16 + 54 * self.breath_value)))
        painter.drawEllipse(center, halo_radius, halo_radius)
        painter.setBrush(QColor(57, 217, 120))
        painter.drawEllipse(center, radius, radius)


class VerticalInfoRoll(QLabel):
    """Cycle device details with a short vertical slide animation."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.messages = []
        self.message_index = 0
        self.slide_offset = 0.0
        self.setFixedHeight(20)
        # The QLabel text contains every rotating message joined together.
        # Its natural size can be wider than a device-grid column, so make
        # the label yield horizontal space to the card and let paintEvent
        # clip/elide each visible message to the actual width.
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(420)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self.set_slide_offset)
        self.animation.finished.connect(self.finish_slide)
        self.timer = QTimer(self)
        self.timer.setInterval(3000)
        self.timer.timeout.connect(self.advance_message)

    def set_messages(self, messages):
        messages = [str(message) for message in messages if message]
        if messages == self.messages:
            return
        self.timer.stop()
        self.animation.stop()
        self.messages = messages
        self.message_index = 0
        self.slide_offset = 0.0
        super().setText('  ·  '.join(messages))
        self.setToolTip('\n'.join(messages))
        if len(messages) > 1 and self.isVisible():
            self.timer.start()
        self.update()

    def set_slide_offset(self, value):
        self.slide_offset = float(value)
        self.update()

    def advance_message(self):
        if len(self.messages) < 2 or self.animation.state() == QVariantAnimation.State.Running:
            return
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(float(self.height()))
        self.animation.start()

    def finish_slide(self):
        if self.messages:
            self.message_index = (self.message_index + 1) % len(self.messages)
        self.slide_offset = 0.0
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if len(self.messages) > 1:
            self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        self.animation.stop()
        self.slide_offset = 0.0
        super().hideEvent(event)

    def paintEvent(self, event):
        if not self.messages:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(self.rect())
        font = QFont('Microsoft YaHei UI')
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.25)
        metrics = QFontMetricsF(font)
        baseline = (self.height() - metrics.height()) / 2 + metrics.ascent()

        def draw_path(path, colors):
            bounds = path.boundingRect()
            if bounds.isEmpty():
                return
            glow = QColor(colors[1])
            glow.setAlpha(85)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(glow, 3.2, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
            gradient = QLinearGradient(bounds.left(), bounds.top(), bounds.right(), bounds.bottom())
            gradient.setColorAt(0.0, QColor(colors[0]))
            gradient.setColorAt(0.52, QColor('#FFFFFF'))
            gradient.setColorAt(1.0, QColor(colors[2]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawPath(path)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 100), 0.55))
            painter.drawPath(path)

        def draw_billboard(message, y):
            text = metrics.elidedText(message, Qt.TextElideMode.ElideRight, max(1, self.width() - 3))
            if message.startswith('当前连接：') and text.startswith('当前连接：'):
                prefix = '当前连接：'
                prefix_path = QPainterPath()
                prefix_path.addText(1, y, font, prefix)
                suffix_path = QPainterPath()
                suffix_path.addText(1 + metrics.horizontalAdvance(prefix), y, font, text[len(prefix):])
                draw_path(prefix_path, ('#FFA4F2', '#FF67C7', '#FFE08A'))
                draw_path(suffix_path, ('#8CFFC8', '#FFE36B', '#73E4FF'))
                return
            path = QPainterPath()
            path.addText(1, y, font, text)
            colors = (
                ('#9AF5FF', '#63C9FF', '#D6B6FF') if message.startswith('Android ')
                else ('#8CFFC8', '#FFE36B', '#73E4FF')
            )
            draw_path(path, colors)

        current = self.messages[self.message_index]
        draw_billboard(current, baseline - self.slide_offset)
        if len(self.messages) > 1 and self.slide_offset:
            following = self.messages[(self.message_index + 1) % len(self.messages)]
            draw_billboard(following, baseline + self.height() - self.slide_offset)


class DeviceCard(QFrame):
    def __init__(self, name, data, parent_app):
        super().__init__()
        self.name, self.data, self.parent_app = name, data, parent_app
        self.android_version = ''
        self.call_alert = ''
        self.call_blink_on = False
        self.answer_blink_on = False
        self.call_action_pending = False
        self.setObjectName('DeviceCard')
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.card_shadow = QGraphicsDropShadowEffect(self)
        self.card_shadow.setBlurRadius(0)
        self.card_shadow.setOffset(0, 0)
        self.card_shadow.setColor(QColor(0, 0, 0, 0))
        self.setGraphicsEffect(self.card_shadow)
        self.hover_progress = 0.0
        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(190)
        self.hover_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hover_animation.valueChanged.connect(self.set_hover_progress)
        self.sweep = QVariantAnimation(self)
        self.sweep.setDuration(9000)
        self.sweep.setLoopCount(-1)
        self.sweep.setStartValue(0.0)
        self.sweep.setKeyValueAt(0.65, 1.0)
        self.sweep.setEndValue(1.0)
        self.sweep.valueChanged.connect(lambda _: self.update())
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 12, 12)
        layout.setSpacing(10)
        content = QWidget(self)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.name_label = QLabel(name)
        self.name_label.setObjectName('DeviceName')
        self.name_label.setMinimumWidth(0)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self.name_label, 1)
        self.name_breath = QVariantAnimation(self)
        self.name_breath.setDuration(5400)
        self.name_breath.setLoopCount(-1)
        self.name_breath.setStartValue(QColor('#7CFFB2'))
        self.name_breath.setKeyValueAt(0.25, QColor('#B8E388'))
        self.name_breath.setKeyValueAt(0.5, QColor('#FFDF68'))
        self.name_breath.setKeyValueAt(0.75, QColor('#B8E388'))
        self.name_breath.setEndValue(QColor('#7CFFB2'))
        self.name_breath.valueChanged.connect(self.set_name_color)
        self.device_metrics = QLabel()
        self.device_metrics.setObjectName('DeviceMetrics')
        self.device_metrics.setStyleSheet('color: #ABB6C7; font-size: 13px;')
        self.status_label = BreathingStatusLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        top.addWidget(self.status_label)
        content_layout.addLayout(top)
        self.device_metrics.setMinimumHeight(18)
        content_layout.addWidget(self.device_metrics)
        self.info = VerticalInfoRoll()
        self.info.setObjectName('Muted')
        content_layout.addWidget(self.info)
        modes = QHBoxLayout()
        modes.setContentsMargins(0, 0, 0, 0)
        modes.setSpacing(6)
        self.usb = QPushButton('USB')
        self.wifi = QPushButton('Wi-Fi')
        for button in (self.usb, self.wifi):
            button.setCheckable(True)
            button.setProperty('kind', 'segment')
            button.setMinimumHeight(38)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            modes.addWidget(button, 1)
        content_layout.addLayout(modes)
        self.btn_open = PremiumButton('开始控制', is_primary=True)
        self.btn_open.setMinimumHeight(40)
        self.btn_open.setMinimumWidth(0)
        self.btn_open.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        content_layout.addWidget(self.btn_open)
        for role, button in (('usb', self.usb), ('wifi', self.wifi), ('open', self.btn_open)):
            button.setProperty('glassRole', role)

        self.call_actions = QWidget()
        call_actions_layout = QVBoxLayout(self.call_actions)
        call_actions_layout.setContentsMargins(0, 0, 0, 0)
        call_actions_layout.setSpacing(4)
        self.call_detail = QLabel()
        self.call_detail.setObjectName('CallDetail')
        call_actions_layout.addWidget(self.call_detail)
        call_buttons = QHBoxLayout()
        call_buttons.setContentsMargins(0, 0, 0, 0)
        call_buttons.setSpacing(6)
        self.btn_answer = PremiumButton('\u63a5\u542c', is_primary=True)
        self.btn_answer.setMinimumWidth(0)
        self.btn_answer.clicked.connect(lambda: self.handle_call('answer'))
        self.answer_blink_timer = QTimer(self)
        self.answer_blink_timer.setInterval(250)
        self.answer_blink_timer.timeout.connect(self.toggle_answer_blink)
        self.btn_decline = PremiumButton('\u62d2\u63a5', is_danger=True)
        self.btn_decline.setMinimumWidth(0)
        self.btn_decline.clicked.connect(lambda: self.handle_call('decline'))
        self.btn_hangup = PremiumButton('\u6302\u65ad', is_danger=True)
        self.btn_hangup.setMinimumWidth(0)
        for role, button in zip(('answer', 'decline', 'hangup'),
                                (self.btn_answer, self.btn_decline, self.btn_hangup)):
            button.setProperty('glassRole', role)
            call_buttons.addWidget(button, 1)
        self.btn_hangup.clicked.connect(lambda: self.handle_call('hangup'))
        call_actions_layout.addLayout(call_buttons)
        self.call_actions.setVisible(False)
        content_layout.addWidget(self.call_actions)
        layout.addWidget(content, 1)

        divider = QFrame(self)
        divider.setObjectName('DeviceActionDivider')
        divider.setFixedWidth(1)
        divider.setStyleSheet(f"background: {NIGHT_PALETTE['border']}; border: none;")
        layout.addWidget(divider)

        rail = QWidget(self)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(0, 0, 0, 0)
        rail_layout.setSpacing(8)
        self.btn_notifications = PremiumButton('')
        self.btn_notifications.setObjectName('NotificationButton')
        self.btn_notifications.setProperty('glassRole', 'notification')
        self.btn_notifications.setProperty('hasNotifications', False)
        self.btn_notifications.setProperty('notificationPulse', False)
        self.btn_notifications.setFixedSize(50, 48)
        self.btn_notifications.setIcon(notification_bell_icon())
        self.btn_notifications.setIconSize(QSize(22, 22))
        self.btn_notifications.setToolTip('查看这台手机的通知')
        self.btn_notifications.clicked.connect(lambda: self.parent_app.show_device_notifications(self.name))
        self.notification_count_badge = QLabel('', self.btn_notifications)
        self.notification_count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.notification_count_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.notification_count_badge.setStyleSheet(
            'background: #FF4F94; color: #FFFFFF; border: 1px solid #FFD0E1; '
            'border-radius: 8px; font-size: 10px; font-weight: 700; padding: 0px;'
        )
        self.notification_count_badge.hide()
        self.btn_clean = PremiumButton('清理\n后台')
        self.btn_clean.setFixedSize(50, 56)
        self.btn_clean.setToolTip('清理手机后台应用')
        self.btn_clean.setProperty('glassRole', 'clean')
        self.btn_assistant = PremiumButton('唤醒\n助手')
        self.btn_assistant.setFixedSize(50, 48)
        self.btn_assistant.setToolTip('通过 ADB 唤醒手机默认助手')
        self.btn_assistant.setProperty('glassRole', 'assistant')
        rail_layout.addWidget(self.btn_notifications)
        rail_layout.addWidget(self.btn_clean)
        rail_layout.addWidget(self.btn_assistant)
        layout.addWidget(rail)
        self.usb.clicked.connect(lambda: self.select_mode(False))
        self.wifi.clicked.connect(lambda: self.select_mode(True))
        self.btn_clean.clicked.connect(self.clean_selected)
        self.btn_assistant.clicked.connect(self.assistant_selected)
        self.btn_open.clicked.connect(self.open_selected)
        self.is_wifi = bool(data.get('wifi') and not data.get('usb'))
        self.render()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.sweep.state() != QVariantAnimation.State.Running:
            return
        band = 125
        margin = band + 35
        x = -margin + self.sweep.currentValue() * (self.width() + 2 * margin)
        gradient = QLinearGradient(x, 0, x + band, 35)
        light = QColor('#A48452')
        light.setAlpha(0)
        gradient.setColorAt(0, light)
        gradient.setColorAt(1, light)
        light.setAlpha(56)
        gradient.setColorAt(0.52, light)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QPainterPath()
        area.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 13, 13)
        painter.fillPath(area, gradient)

    def set_hover_progress(self, value):
        self.hover_progress = float(value)
        if self.property('deviceOnline') is True:
            scheme = self.parent_app.glass_style
            accent = QColor(GLASS_STYLES[scheme][1][0])
            accent.setAlpha(int(115 * self.hover_progress))
            self.card_shadow.setColor(accent)
            self.card_shadow.setBlurRadius(18 * self.hover_progress)
            self.card_shadow.setOffset(0, 5 * self.hover_progress)
        else:
            self.card_shadow.setColor(QColor(0, 0, 0, 0))
            self.card_shadow.setBlurRadius(0)
            self.card_shadow.setOffset(0, 0)

    def animate_hover(self, enabled):
        if self.property('deviceOnline') is not True:
            return
        target = 1.0 if enabled else 0.0
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(target)
        self.hover_animation.start()

    def enterEvent(self, event):
        self.animate_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.animate_hover(False)
        super().leaveEvent(event)

    def select_mode(self, wifi):
        self.is_wifi = wifi
        self.render()

    def set_name_color(self, color):
        self.name_label.setStyleSheet(f'color: {color.name()};')

    def render(self):
        online = self.data['status'] == 'online'
        # Incoming-call details and answer/decline controls add a second row.
        # Reserve that extra vertical space so the buttons are not clipped by
        # the card's normal-state minimum height in the two-column grid.
        call_card_height = 230 if self.call_alert else 190
        if self.minimumHeight() != call_card_height:
            self.setMinimumHeight(call_card_height)
        if self.property('deviceOnline') != online:
            self.setProperty('deviceOnline', online)
            if online:
                self.sweep.start()
                self.name_breath.start()
                self.set_name_color(self.name_breath.currentValue())
                self.card_shadow.setColor(QColor(0, 0, 0, 0))
                if self.underMouse():
                    self.animate_hover(True)
            else:
                self.sweep.stop()
                self.name_breath.stop()
                self.name_label.setStyleSheet('')
                self.hover_animation.stop()
                self.hover_progress = 0.0
                self.set_hover_progress(0.0)
            style = self.style()
            style.unpolish(self)
            style.polish(self)
            for label in (self.name_label, self.info):
                label.style().unpolish(label)
                label.style().polish(label)
                label.update()
            self.update()
        usb, wifi = self.data.get('usb'), self.data.get('wifi')
        t = NIGHT_PALETTE
        scheme = self.parent_app.glass_style
        if self.call_alert:
            self.status_label.set_online_breathing(False)
            self.status_label.setText('● 通话中' if self.call_alert.endswith('_active') else '● 来电')
            tint = '#FF818F' if self.call_blink_on else '#BA5368'
            state = 'hover' if self.call_blink_on else 'normal'
            background = glass_surface(scheme, tint, state)
            self.status_label.setStyleSheet(f"color: #FFFFFF; background: {background}; border-radius: 9px; padding: 3px 10px;")
        else:
            self.status_label.setText('在线' if online else '离线')
            self.status_label.set_online_breathing(online)
            tint = '#39D978' if online else t['track']
            background = glass_surface(scheme, tint, use_aurora_highlight=False) if online else t['track']
            left_padding = 24 if online else 10
            self.status_label.setStyleSheet(
                f"color: {'#F4FFF9' if online else t['muted']}; background: {background}; "
                f"border-radius: 9px; padding: 3px 10px 3px {left_padding}px;"
            )
        active_id = wifi if self.is_wifi and wifi else usb or wifi
        if online and active_id:
            connection = 'Wi-Fi' if self.is_wifi and wifi else 'USB' if usb else 'Wi-Fi'
            details = [f'当前连接：{connection}']
            if self.android_version:
                details.append(f'Android {self.android_version}')
            else:
                details.append('正在读取 Android 版本…')
            self.info.set_messages(details)
        else:
            self.android_version = ''
            self.info.set_messages(['连接 USB 并开启调试，等待设备归队'])
        self.usb.setChecked(not self.is_wifi)
        self.wifi.setChecked(self.is_wifi)
        self.usb.setEnabled(online)
        self.wifi.setEnabled(online)
        available = bool(wifi or usb) if self.is_wifi else bool(usb)
        self.btn_clean.setEnabled(online and bool(wifi or usb))
        self.btn_assistant.setEnabled(online and bool(wifi or usb))
        self.btn_open.setEnabled(online and available)
        if not online:
            text = '设备离线'
        elif self.is_wifi and not wifi and usb:
            text = '建立无线连接并控制'
        elif not available:
            text = 'USB 未连接'
        else:
            text = '开始控制'
        self.btn_open.setText(text)
        self.btn_notifications.setEnabled(online)
        active_call = self.call_alert in ('wechat_video_active', 'wechat_voice_active')
        alert_names = {
            'cellular': '\u666e\u901a\u7535\u8bdd\u6765\u7535',
            'wechat_video': '\u5fae\u4fe1\u89c6\u9891\u6765\u7535',
            'wechat_voice': '\u5fae\u4fe1\u8bed\u97f3\u6765\u7535',
            'wechat_video_active': '\u5fae\u4fe1\u89c6\u9891\u901a\u8bdd\u4e2d',
            'wechat_voice_active': '\u5fae\u4fe1\u8bed\u97f3\u901a\u8bdd\u4e2d',
        }
        self.call_detail.setText(alert_names.get(self.call_alert, '\u6709\u6765\u7535'))
        self.btn_open.setVisible(not bool(self.call_alert))
        self.btn_answer.setVisible(bool(self.call_alert) and not active_call)
        self.btn_decline.setVisible(bool(self.call_alert) and not active_call)
        self.btn_hangup.setVisible(active_call)
        self.call_actions.setVisible(bool(self.call_alert))
        self._style_answer_button(active_call)

    def _style_answer_button(self, active_call=False):
        incoming_call = bool(self.call_alert and not active_call)
        if incoming_call and not self.call_action_pending:
            if self.answer_blink_timer and not self.answer_blink_timer.isActive():
                self.answer_blink_on = True
                self.answer_blink_timer.start()
        else:
            self.answer_blink_timer.stop()
            self.answer_blink_on = False
        blink = bool(incoming_call and self.answer_blink_on and not self.call_action_pending)
        alert_active = bool(incoming_call)
        if (self.btn_answer.property('callHighlight') != blink
                or self.btn_answer.property('callAlertActive') != alert_active):
            self.btn_answer.setProperty('callAlertActive', alert_active)
            self.btn_answer.setProperty('callHighlight', blink)
            style = self.btn_answer.style()
            style.unpolish(self.btn_answer)
            style.polish(self.btn_answer)
            self.btn_answer.update()
    def toggle_answer_blink(self):
        if not self.call_alert or self.call_alert.endswith('_active') or self.call_action_pending:
            return
        self.answer_blink_on = not self.answer_blink_on
        self._style_answer_button(active_call=False)

    def handle_call(self, action):
        device_id = self.data.get('usb') or self.data.get('wifi')
        if device_id:
            self.set_call_action_pending(True)
            self.parent_app.handle_call(device_id, action, self)

    def set_call_action_pending(self, pending):
        self.call_action_pending = pending
        self.btn_answer.setEnabled(not pending)
        self.btn_decline.setEnabled(not pending)
        self.btn_hangup.setEnabled(not pending)
        self._style_answer_button(self.call_alert in ('wechat_video_active', 'wechat_voice_active'))

    def set_call_alert(self, alert_type):
        self.call_alert = alert_type or ''
        self.call_blink_on = bool(self.call_alert)
        self.call_action_pending = False
        self.render()

    def set_call_blink(self, enabled):
        if self.call_alert and self.call_blink_on != enabled:
            self.call_blink_on = enabled
            self.render()

    def clean_selected(self):
        target_id = None
        if self.is_wifi and self.data.get('wifi'):
            target_id = self.data['wifi']
        elif self.data.get('usb'):
            target_id = self.data['usb']
        elif self.data.get('wifi'):
            target_id = self.data['wifi']
        if target_id and hasattr(self.parent_app, 'clean_background'):
            self.btn_clean.set_loading(True, '清理\n中…')
            self.parent_app.clean_background(target_id, callback=lambda: self.btn_clean.set_loading(False))

    def assistant_selected(self):
        target_id = (self.data.get('wifi') if self.is_wifi else self.data.get('usb'))
        target_id = target_id or self.data.get('usb') or self.data.get('wifi')
        if target_id:
            self.parent_app.wake_assistant(target_id)

    def open_selected(self):
        if self.is_wifi:
            if self.data.get('wifi'):
                self.parent_app.open_device(self.data['wifi'])
            elif self.data.get('usb'):
                self.parent_app.connect_wifi(self.data['usb'])
        elif self.data.get('usb'):
            self.parent_app.open_device(self.data['usb'])

    def update_data(self, data):
        if self.data == data:
            return
        old = self.data
        self.data = data
        if not old.get('wifi') and data.get('wifi') and not data.get('usb'):
            self.is_wifi = True
        elif not data.get('wifi') and data.get('usb') and not old.get('usb'):
            self.is_wifi = False
        self.render()

    def set_device_metrics(self, metrics):
        version = metrics.get('android_version')
        if version and version != self.android_version:
            self.android_version = version
            self.render()
        battery = metrics.get('battery')
        temperature = metrics.get('temperature')
        parts = []
        if battery is not None:
            parts.append(f'🔋 {battery}%')
        if temperature is not None:
            parts.append(f'🌡 {temperature:g}°C')
        self.device_metrics.setText('  '.join(parts))
        self.device_metrics.setVisible(bool(parts))

    def set_notifications(self, notifications, blinking=False):
        self.notifications = notifications
        self.notification_blink_on = blinking
        count = len(notifications)
        badge = '' if count == 0 else str(count) if count < 100 else '99+'
        self.notification_count_badge.setText(badge)
        badge_width = 18 if len(badge) <= 1 else 25
        self.notification_count_badge.setFixedSize(badge_width, 17)
        self.notification_count_badge.move(self.btn_notifications.width() - badge_width - 1, 1)
        self.notification_count_badge.setVisible(count > 0)
        self.btn_notifications.setToolTip(
            f'查看这台手机的通知（{count} 条未读）' if count else '查看这台手机的通知'
        )
        self.btn_notifications.setEnabled(self.data.get('status') == 'online')
        self.btn_notifications.setProperty('hasNotifications', count > 0)
        self.btn_notifications.setProperty('notificationPulse', bool(count and blinking))
        style = self.btn_notifications.style()
        style.unpolish(self.btn_notifications)
        style.polish(self.btn_notifications)
        self.btn_notifications.update()


class RabbitWindowMixin:
    def initUI(self):
        self.glass_style = self.app_config.get('GLASS_STYLE', 'liquid')
        if self.glass_style not in GLASS_STYLES:
            self.glass_style = 'liquid'
        self.setWindowTitle('兔司令 · 手机设备控制台')
        self.setMinimumSize(590, 720)
        self.resize(self.minimumSize())
        self.setObjectName('MainContainer')
        if os.path.exists(asset('commander-cartoon.png')):
            self.setWindowIcon(QIcon(asset('commander-cartoon.png')))
        main = QVBoxLayout(self)
        main.setContentsMargins(24, 20, 24, 16)
        main.setSpacing(16)
        header = QHBoxLayout()
        names = QHBoxLayout()
        names.setSpacing(10)
        title = HeaderTitle('兔司令')
        title.setObjectName('Title')
        subtitle = QLabel('手机设备控制台')
        subtitle.setObjectName('Muted')
        version = QLabel('V2.87')
        version.setObjectName('HeaderVersion')
        for label in (title, subtitle, version):
            names.addWidget(label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header.addLayout(names)
        header.addStretch()
        self.btn_theme = PremiumButton('')
        self.btn_theme.setObjectName('ThemeButton')
        self.btn_theme.setIcon(header_button_icon('ThemeButton', '#DDCBFF'))
        self.btn_theme.setToolTip('循环切换玻璃样式，保存在程序文件夹 config.json')
        self.btn_theme.clicked.connect(self.cycle_glass_style)
        header.addWidget(self.btn_theme)
        self.btn_quit = PremiumButton('\u5b8c\u5168\u9000\u51fa')
        self.btn_quit.setToolTip('\u5173\u95ed\u7a0b\u5e8f\u5e76\u9000\u51fa\u7cfb\u7edf\u6258\u76d8')
        self.btn_quit.clicked.connect(self.quit_application)
        self.btn_quit.setObjectName('QuitButton')
        self.btn_quit.setIcon(header_button_icon('QuitButton', '#FFB6B2'))
        header.addWidget(self.btn_quit)
        main.addLayout(header)
        hero = QFrame()
        hero.setObjectName('Hero')
        hero.setFixedHeight(215)
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(0, 0, 0, 0)
        self.hero_image = BannerCarousel(hero)
        hero_layout.addWidget(self.hero_image)
        main.addWidget(hero)
        summary = QHBoxLayout()
        counts_bar = QFrame()
        counts_bar.setObjectName('DeviceCounts')
        counts_layout = QHBoxLayout(counts_bar)
        counts_layout.setContentsMargins(10, 5, 10, 5)
        counts_layout.setSpacing(9)
        self.device_total = QLabel()
        self.device_online = QLabel()
        self.device_offline = QLabel()
        for index, label in enumerate((self.device_total, self.device_online, self.device_offline)):
            if index:
                divider = QFrame()
                divider.setObjectName('DeviceCountsDivider')
                divider.setFixedSize(1, 12)
                counts_layout.addWidget(divider, alignment=Qt.AlignmentFlag.AlignVCenter)
            label.setTextFormat(Qt.TextFormat.RichText)
            counts_layout.addWidget(label)
        summary.addWidget(counts_bar)
        self.set_device_counts(0, 0)
        summary.addStretch()
        self.btn_refresh = RefreshButton()
        self.btn_refresh.clicked.connect(lambda: self.refresh_devices(silent=False))
        summary.addWidget(self.btn_refresh)
        main.addLayout(summary)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_content = QWidget()
        self.scroll_content.setObjectName('DeviceList')
        self.device_list_layout = QGridLayout(self.scroll_content)
        self.device_list_layout.setContentsMargins(0, 0, 8, 0)
        self.device_list_layout.setHorizontalSpacing(8)
        self.device_list_layout.setVerticalSpacing(6)
        self.device_list_layout.setColumnStretch(0, 1)
        self.device_list_layout.setColumnMinimumWidth(1, 1)
        self.device_list_layout.setColumnStretch(2, 1)
        self.device_list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.scroll_content)
        main.addWidget(self.scroll, 1)
        footer = QHBoxLayout()
        status = QLabel('自动检测中 · 每 3 秒更新')
        status.setObjectName('Muted')
        footer.addWidget(status)
        footer.addStretch()
        self.btn_update = PremiumButton('在线升级')
        self.btn_update.setObjectName('UpdateButton')
        self.btn_update.setToolTip('从 NAS 检查并安装最新版本')
        self.btn_update.clicked.connect(self.check_nas_update)
        footer.addWidget(self.btn_update)
        self.btn_kill = PremiumButton('更多工具')
        menu = QMenu(self.btn_kill)
        menu.addAction('设备命名与 JSON 配置…', self.manage_device_config)
        menu.addAction('重启连接服务', self.kill_server)
        self.btn_kill.setMenu(menu)
        footer.addWidget(self.btn_kill)
        main.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.refresh_devices(silent=True))
        self.call_blink_timer = QTimer(self)
        self.call_blink_timer.setInterval(500)
        self.call_blink_timer.timeout.connect(self.toggle_call_blink)
        self.apply_theme()
        self.timer.start(3000)

    def toggle_call_blink(self):
        self.call_blink_on = not getattr(self, 'call_blink_on', False)
        for card in self.scroll_content.findChildren(DeviceCard):
            card.set_call_blink(self.call_blink_on)

    def set_device_counts(self, total, online):
        for label, title, count, color in (
            (self.device_total, '全部设备', total, '#E5EBF4'),
            (self.device_online, '在线', online, '#91F2BC'),
            (self.device_offline, '离线', total - online, '#E5EBF4'),
        ):
            label.setText(f'{title} <b style="font-size: 14px; color: {color};">{count}</b>')

    def cycle_glass_style(self):
        styles = tuple(GLASS_STYLES)
        self.glass_style = styles[(styles.index(self.glass_style) + 1) % len(styles)]
        self.app_config['GLASS_STYLE'] = self.glass_style
        self.persist_app_config()
        self.apply_theme()

    def apply_theme(self):
        t = NIGHT_PALETTE
        scheme = self.glass_style
        label, colors = GLASS_STYLES[scheme]
        self.btn_theme.setText(label)
        glass_rules = []
        separator = QColor(colors[0])
        separator.setAlpha(125)
        separator_color = (
            f"rgba({separator.red()}, {separator.green()}, "
            f"{separator.blue()}, {separator.alpha()})"
        )
        device_controls = dict(usb='#29B9FF', wifi='#CB8AFF', clean='#FFD43B', open='#687BFF', notification='#FF3048', assistant='#39C9C4')
        roles = device_controls.copy()
        roles.update(answer=colors[-1], decline='#FFA5AB', hangup='#FF7E89')
        for role, color in roles.items():
            selector = f'QPushButton[glassRole="{role}"]:enabled'
            muted_rim = QColor(color).darker(210).name()
            for pseudo, state, rim in (
                ('', 'normal', muted_rim), (':checked', 'normal', color),
                (':hover', 'hover', color), (':pressed', 'pressed', muted_rim),
            ):
                target = selector + pseudo
                if pseudo in (':hover', ':pressed'):
                    target += ', ' + selector + ':checked' + pseudo
                surface = glass_surface(
                    scheme, color, state,
                    use_aurora_highlight=role not in device_controls,
                )
                glass_rules.append(
                    f'{target} {{ background: {surface}; '
                    f'color: #F6FAFF; border: 1px solid {rim}; }}')
            glass_rules.append(f'{selector}:focus {{ border-style: dashed; }}')
        glass_rules.append(
            'QPushButton[glassRole="answer"][callHighlight="true"]:enabled:!hover:!pressed '
            f'{{ background: {glass_surface(scheme, colors[-1], "hover")}; '
            f'border-color: {colors[-1]}; }}')
        glass_rules.append(
            'QPushButton[glassRole="answer"][callAlertActive="true"]:enabled '
            f'{{ background: {glass_surface(scheme, "#B9233D", use_aurora_highlight=False)}; '
            'color: #FFFFFF; border: 1px solid #FF8A98; font-weight: 700; }')
        glass_rules.append(
            'QPushButton[glassRole="answer"][callAlertActive="true"]'
            '[callHighlight="true"]:enabled '
            ' { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, '
            'stop:0 #FF9B62, stop:1 #F3214B); '
            'color: #FFFFFF; border: 2px solid #FFE1AE; font-weight: 700; }')
        glass_rules.append(
            'QPushButton[glassRole="notification"][notificationPulse="true"]:enabled '
            f'{{ background: {glass_surface(scheme, "#FF3048", "hover", use_aurora_highlight=False)}; '
            'color: #FFFFFF; border: 2px solid #FFD0E1; font-weight: 700; }')
        self.setStyleSheet(f"""
            QWidget {{ color: {t['text']}; font-family: 'Microsoft YaHei UI'; font-size: 13px; }}
            QWidget#MainContainer, QWidget#DeviceList, QScrollArea {{ background: {t['bg']}; }}
            QLabel {{ background: transparent; border: none; }}
            QLabel#Title {{ font-size: 25px; font-weight: 700; }}
            QLabel#HeaderVersion {{
                background: #202B3D; color: #A9B8CC; border-radius: 4px;
                padding: 2px 5px; font-size: 10px;
            }}
            QLabel#HeroTitle {{ font-size: 22px; font-weight: 700; }}
            QLabel#HeroBadge {{ background: {t['card']}; color: {t['muted']}; font-size: 10px; border-radius: 7px; padding: 4px 7px; }}
            QLabel#DeviceName {{ font-size: 16px; font-weight: 600; }}
            QFrame#DeviceCard[deviceOnline="false"] QLabel#DeviceName {{ color: #9BA9BC; }}
            QFrame#DeviceCard[deviceOnline="false"] QLabel#Muted {{ color: #8594A9; }}
            QLabel#CallDetail {{ color: #D93838; font-weight: 700; font-size: 14px; }}
            QLabel#Muted {{ color: {t['muted']}; font-size: 12px; }}
            QFrame#DeviceCounts {{
                background: #1A2639; border: 1px solid #354156; border-radius: 8px;
            }}
            QFrame#DeviceCountsDivider {{ background: #47566E; border: none; }}
            QFrame#DeviceCounts QLabel {{ color: #B6C4D6; font-size: 12px; }}
            QFrame#Hero {{ background: {t['hero']}; border-radius: 18px; }}
            QFrame#DeviceCard {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px; }}
            QFrame#DeviceCardSeparator {{ background: {separator_color}; border: none; }}
            QFrame#DeviceCard:hover {{ border-color: {t['muted']}; }}
            QFrame#DeviceCard[deviceOnline="true"] {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3A3020, stop:1 #25262D);
                border-color: #75603A;
            }}
            QFrame#DeviceCard[deviceOnline="true"]:hover {{ border-color: #A48452; }}
            QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px 12px; }}
            QPushButton:hover {{ background: {t['track']}; border-color: {t['muted']}; }}
            QPushButton:pressed {{ background: {t['border']}; }}
            QPushButton:focus {{ border: 2px solid {t['accent']}; }}
            QPushButton[kind="primary"] {{ background: {t['accent']}; color: {t['onaccent']}; border: none; font-weight: 600; }}
            QPushButton[kind="primary"]:hover {{ background: {t['hover']}; }}
            QPushButton[kind="segment"] {{ background: {t['track']}; padding: 3px; }}
            QPushButton[kind="segment"]:checked {{ background: {t['accent']}; color: {t['onaccent']}; }}
            QPushButton:disabled, QPushButton[kind="primary"]:disabled,
            QPushButton[kind="segment"]:disabled {{ background: {t['disabled']}; color: {t['dim']}; border: none; }}
            QPushButton[glassRole="notification"]:disabled {{
                background: {t['disabled']}; color: {t['dim']}; border: 1px solid {t['border']};
            }}
            QPushButton#ThemeButton, QPushButton#QuitButton, QPushButton#RefreshButton {{
                background: #14243A; padding: 6px 8px;
            }}
            QPushButton#ThemeButton {{ color: #DDCBFF; border: 1px solid #A68FCB; }}
            QPushButton#ThemeButton:hover {{ background: #242A49; border-color: #E6D6FF; }}
            QPushButton#ThemeButton:focus {{ border-color: #E6D6FF; border-style: dashed; }}
            QPushButton#ThemeButton:pressed {{ background: #1A2038; }}
            QPushButton#QuitButton {{ color: #FFB6B2; border: 1px solid #D88485; }}
            QPushButton#QuitButton:hover {{ background: #57313D; border-color: #FFC3BD; }}
            QPushButton#QuitButton:focus {{ border-color: #FFC3BD; border-style: dashed; }}
            QPushButton#QuitButton:pressed {{ background: #422330; }}
            QPushButton#RefreshButton {{
                color: #D7F0FF; border: 1px solid #72ADD6;
            }}
            QPushButton#RefreshButton:hover {{ background: #1A3450; border-color: #C4EFFF; }}
            QPushButton#RefreshButton:focus {{ border-color: #C4EFFF; border-style: dashed; }}
            QPushButton#RefreshButton:pressed {{ background: #102036; }}
            QPushButton#RefreshButton:disabled {{ background: #14243A; color: #A9CCE4; border-color: #466989; }}
            QPushButton#UpdateButton {{ color: #D7F0FF; border: 1px solid {colors[0]}; background: #14243A; }}
            QPushButton#UpdateButton:hover {{ background: #1A3450; border-color: #C4EFFF; }}
            QPushButton#UpdateButton:disabled {{ color: {t['dim']}; background: {t['disabled']}; border-color: {t['border']}; }}
            QScrollBar:vertical {{ background: {t['bg']}; width: 7px; }}
            QScrollBar::handle:vertical {{ background: {t['border']}; min-height: 35px; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
            QMenu, QMessageBox {{ background: {t['card']}; }}
            QDialog {{ background: {t['bg']}; color: {t['text']}; }}
            QLineEdit, QListWidget, QPlainTextEdit {{
                background: {t['track']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 7px; padding: 6px;
            }}
            QListWidget::item:selected {{ background: {t['accent']}; color: {t['onaccent']}; }}
            QMenu {{ border: 1px solid {t['border']}; padding: 6px; }}
            QMenu::item {{ padding: 9px 20px; }}
            QMenu::item:selected {{ background: {t['track']}; }}
        """ + '\n'.join(glass_rules))
        for card in self.scroll_content.findChildren(DeviceCard):
            card.render()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(NIGHT_PALETTE['bg']))
