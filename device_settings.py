"""Device alias and appearance settings dialog."""
import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QListWidget,
    QListWidgetItem, QLineEdit, QPushButton, QFileDialog, QMessageBox,
)

from rabbit_ui import GLASS_STYLES, DeviceCard


class DeviceConfigDialog(QDialog):
    def __init__(self, parent, device_map, config, persist_callback, refresh_callback):
        super().__init__(parent)
        self.app = parent
        self.device_map = device_map
        self.config = config
        self.persist_callback = persist_callback
        self.refresh_callback = refresh_callback
        self.setWindowTitle("设备命名与配置")
        self.resize(560, 520)

        root = QVBoxLayout(self)
        root.addWidget(QLabel("选择当前设备，或手动填写 ADB 序列号并设置显示名称。"))
        self.devices = QListWidget(self)
        root.addWidget(self.devices, 1)
        form = QFormLayout()
        self.serial_edit = QLineEdit(self)
        self.serial_edit.setPlaceholderText("例如手机卡片中显示的 ADB 序列号")
        self.alias_edit = QLineEdit(self)
        self.alias_edit.setMaxLength(64)
        self.alias_edit.setPlaceholderText("最多 64 个字符")
        form.addRow("ADB 序列号", self.serial_edit)
        form.addRow("设备名称", self.alias_edit)
        root.addLayout(form)

        actions = QHBoxLayout()
        self.save_button = QPushButton("保存名称")
        self.remove_button = QPushButton("删除名称")
        self.import_button = QPushButton("导入 JSON")
        self.export_button = QPushButton("导出 JSON")
        self.close_button = QPushButton("关闭")
        for button in (self.save_button, self.remove_button, self.import_button, self.export_button):
            actions.addWidget(button)
        actions.addStretch(1)
        actions.addWidget(self.close_button)
        root.addLayout(actions)

        self.devices.itemClicked.connect(self.select_device)
        self.save_button.clicked.connect(self.save_alias)
        self.remove_button.clicked.connect(self.remove_alias)
        self.import_button.clicked.connect(self.import_json)
        self.export_button.clicked.connect(self.export_json)
        self.close_button.clicked.connect(self.accept)
        self.refresh_devices()

    def refresh_devices(self):
        self.devices.clear()
        seen = set()
        for card in self.app.scroll_content.findChildren(DeviceCard):
            for device_id in (card.data.get("usb"), card.data.get("wifi")):
                if not device_id or device_id in seen:
                    continue
                seen.add(device_id)
                alias = self.device_map.get(device_id, "未命名设备")
                item = QListWidgetItem(f"{alias}    ·    {device_id}")
                item.setData(Qt.ItemDataRole.UserRole, device_id)
                self.devices.addItem(item)
        for device_id, alias in sorted(self.device_map.items(), key=lambda pair: pair[1].casefold()):
            if device_id in seen:
                continue
            item = QListWidgetItem(f"{alias}    ·    {device_id}（离线）")
            item.setData(Qt.ItemDataRole.UserRole, device_id)
            self.devices.addItem(item)

    def select_device(self, item):
        device_id = item.data(Qt.ItemDataRole.UserRole)
        self.serial_edit.setText(device_id)
        self.alias_edit.setText(self.device_map.get(device_id, ""))

    def save_alias(self):
        device_id = self.serial_edit.text().strip()
        alias = self.alias_edit.text().strip()
        if not device_id or not alias:
            QMessageBox.information(self, "设备名称", "请填写 ADB 序列号和设备名称。")
            return
        if len(device_id) > 256 or len(alias) > 64:
            QMessageBox.warning(self, "设备名称", "序列号最多 256 个字符，设备名称最多 64 个字符。")
            return
        previous = self.device_map.get(device_id)
        if previous and previous != alias:
            answer = QMessageBox.question(
                self, "确认修改",
                f"设备“{device_id}”当前名称为“{previous}”，要改为“{alias}”吗？",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        existed = device_id in self.device_map
        self.device_map[device_id] = alias
        if self.persist_callback():
            self.refresh_callback()
            self.refresh_devices()
        elif existed:
            self.device_map[device_id] = previous
        else:
            self.device_map.pop(device_id, None)

    def remove_alias(self):
        device_id = self.serial_edit.text().strip()
        if device_id not in self.device_map:
            QMessageBox.information(self, "设备名称", "请先选择一个已有名称的设备。")
            return
        previous = self.device_map[device_id]
        del self.device_map[device_id]
        if self.persist_callback():
            self.refresh_callback()
            self.refresh_devices()
            self.alias_edit.clear()
        else:
            self.device_map[device_id] = previous

    def import_json(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入设备配置", "", "JSON 文件 (*.json)")
        if not path:
            return
        try:
            imported = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(imported, dict) or imported.get("schema_version", 1) != 1:
                raise ValueError("不支持的配置格式或版本。")
            imported_map = imported.get("DEVICE_MAP")
            if not isinstance(imported_map, dict) or len(imported_map) > 1000:
                raise ValueError("DEVICE_MAP 必须是最多包含 1000 个设备的 JSON 对象。")
            clean_map = {}
            for device_id, alias in imported_map.items():
                if not isinstance(device_id, str) or not isinstance(alias, str):
                    raise ValueError("序列号和设备名称都必须是文字。")
                device_id, alias = device_id.strip(), alias.strip()
                if not device_id or len(device_id) > 256 or not alias or len(alias) > 64:
                    raise ValueError("序列号或设备名称长度无效。")
                clean_map[device_id] = alias
            imported_style = imported.get("GLASS_STYLE")
            if imported_style is not None and imported_style not in GLASS_STYLES:
                raise ValueError("JSON 中包含不支持的主题设置。")
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            QMessageBox.warning(self, "导入失败", f"JSON 文件无效，现有设置未更改。\n{exc}")
            return

        conflicts = sum(
            device_id in self.device_map and self.device_map[device_id] != alias
            for device_id, alias in clean_map.items()
        )
        message = f"将导入 {len(clean_map)} 个设备名称"
        if conflicts:
            message += f"，其中 {conflicts} 个与现有名称冲突，采用导入文件中的名称"
        if imported_style is not None:
            message += "，并应用文件中的主题"
        message += "。继续吗？"
        if QMessageBox.question(self, "导入设备配置", message) != QMessageBox.StandardButton.Yes:
            return

        previous_map = dict(self.device_map)
        previous_style = self.app.glass_style
        self.device_map.update(clean_map)
        if imported_style is not None:
            self.config["GLASS_STYLE"] = imported_style
            self.app.glass_style = imported_style
            self.app.apply_theme()
        if self.persist_callback():
            self.refresh_callback()
            self.refresh_devices()
        else:
            self.device_map.clear()
            self.device_map.update(previous_map)
            self.config["GLASS_STYLE"] = previous_style
            self.app.glass_style = previous_style
            self.app.apply_theme()

    def export_json(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出设备配置", "rabbit-phone-control-settings.json", "JSON 文件 (*.json)"
        )
        if not path:
            return
        exported = {
            "schema_version": 1,
            "DEVICE_MAP": dict(self.device_map),
            "GLASS_STYLE": self.app.glass_style,
        }
        try:
            Path(path).write_text(
                json.dumps(exported, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            QMessageBox.information(self, "导出完成", "设备名称和主题配置已导出。")
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
