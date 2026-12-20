from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QPushButton, QLabel, QFrame, QScrollArea, QDialog, QDialogButtonBox, QPlainTextEdit,
                             QListWidget, QListWidgetItem, QTabWidget, QProgressDialog,
                             QGraphicsDropShadowEffect, QSizePolicy, QMessageBox, QSystemTrayIcon, QMenu)
from PyQt6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve, QTimer, QThread, pyqtSignal, QVariantAnimation, QRect
from PyQt6.QtGui import QFont, QIcon, QColor, QLinearGradient, QPalette, QBrush, QPainter, QPixmap, QImage
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
import sys
import subprocess
import re
import os
import ctypes
import time
import hashlib
import tempfile
import shutil
import stat
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from datetime import datetime

import json
from pathlib import Path
from app_config import APP_DIR, APP_VERSION, CONFIG, CONFIG_WARNING, save_config

def resource_path(relative_path):
    """ 鑾峰彇璧勬簮鐨勭粷瀵硅矾寰勶紝鍏煎 Dev 鍜?PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

def application_dir():
    """Directory beside the executable, or beside the source file in development."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent

APP_DIR = application_dir()
PACKAGED_SCRCPY_DIR = APP_DIR / "scrcpy"
if not PACKAGED_SCRCPY_DIR.is_dir() and getattr(sys, "frozen", False):
    # PyInstaller 6 stores collected data under _internal by default.
    PACKAGED_SCRCPY_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "scrcpy"

def resolve_tool_path(config_value, executable_name):
    """Prefer the bundled official tool; allow a custom config path as fallback."""
    bundled = PACKAGED_SCRCPY_DIR / executable_name
    if bundled.is_file():
        return str(bundled)
    configured = Path(config_value)
    if not configured.is_absolute():
        configured = APP_DIR / configured
    return str(configured)

def validate_bundled_tools():
    missing = [name for name in ("adb.exe", "scrcpy.exe")
               if not (PACKAGED_SCRCPY_DIR / name).is_file()]
    if missing:
        expected = "\n".join(str(PACKAGED_SCRCPY_DIR / name) for name in missing)
        raise FileNotFoundError(
            "找不到随程序分发的 scrcpy/ADB 文件：\n" + expected +
            "\n请从官方 Windows 发行包完整复制文件到程序目录下的 scrcpy 文件夹。"
        )

SCRCPY_PATH = resolve_tool_path(CONFIG["SCRCPY_PATH"], "scrcpy.exe")
ADB_PATH = resolve_tool_path(CONFIG["ADB_PATH"], "adb.exe")
DEVICE_MAP = CONFIG["DEVICE_MAP"]
ADB_TIMEOUT = CONFIG["ADB_TIMEOUT"]

# 鍔ㄦ€?IP 鏄犲皠 (IP -> Name)
IP_NAME_CACHE = {}

class CommandWorker(QThread):
    """閫氱敤鐨勫悗鍙板懡浠ゆ墽琛屽櫒锛岄槻姝?UI 鍋囨"""
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            result = self.func(*self.args, **self.kwargs)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


NAS_UPDATE_ROOT = Path(r"\\nas\固态移动硬盘\Codex软件升级仓库")
UPDATE_PRODUCT_ID = "rabbit-phone-control"
UPDATE_PLATFORM = "windows-x64"


def numeric_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+", value):
        raise ValueError("升级清单版本号应为两段数字，例如 2.85。")
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("升级清单中的版本号格式无效。") from exc


class NasUpdateCheckWorker(QThread):
    update_found = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def run(self):
        try:
            product_root = NAS_UPDATE_ROOT / UPDATE_PRODUCT_ID
            manifest_path = product_root / f"latest-{UPDATE_PLATFORM}.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
                raise ValueError("NAS 版本清单格式不受支持。")
            if (manifest.get("product_id") != UPDATE_PRODUCT_ID
                    or manifest.get("platform") != UPDATE_PLATFORM):
                raise ValueError("NAS 版本清单与本软件或平台不匹配。")
            current = numeric_version(APP_VERSION)
            latest = numeric_version(manifest.get("version"))
            if latest <= current:
                self.update_found.emit({"up_to_date": True, "version": manifest.get("version")})
                return

            package_name = manifest.get("package")
            entry_point = manifest.get("entry_point")
            package_parts = Path(str(package_name).replace("/", os.sep))
            entry_parts = Path(str(entry_point).replace("/", os.sep))
            if (package_parts.is_absolute() or ".." in package_parts.parts
                    or entry_parts.is_absolute() or ".." in entry_parts.parts
                    or not str(entry_point).lower().endswith(".exe")):
                raise ValueError("升级清单中的安装包路径或启动程序无效。")
            package_path = (product_root / package_parts).resolve(strict=True)
            product_resolved = product_root.resolve(strict=True)
            if os.path.commonpath((str(product_resolved), str(package_path))) != str(product_resolved):
                raise ValueError("安装包路径超出了 NAS 软件目录。")
            size = manifest.get("size_bytes")
            digest = manifest.get("sha256")
            if not isinstance(size, int) or size < 1 or package_path.stat().st_size != size:
                raise ValueError("NAS 安装包大小与版本清单不一致。")
            if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                raise ValueError("NAS 版本清单缺少有效的 SHA-256。")
            notes = manifest.get("release_notes", [])
            if isinstance(notes, str):
                notes = [notes]
            if not isinstance(notes, list) or any(not isinstance(note, str) for note in notes):
                notes = []
            self.update_found.emit({
                "up_to_date": False,
                "version": manifest["version"],
                "package_path": str(package_path),
                "entry_point": str(entry_point),
                "size_bytes": size,
                "sha256": digest.lower(),
                "release_notes": notes,
            })
        except Exception as exc:
            self.failed.emit(str(exc))


class NasPackageDownloadWorker(QThread):
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    downloaded = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, manifest):
        super().__init__()
        self.manifest = manifest

    def run(self):
        target = None
        try:
            temp_dir = Path(tempfile.gettempdir()) / "rabbit-phone-control-updates"
            temp_dir.mkdir(parents=True, exist_ok=True)
            fd, target_name = tempfile.mkstemp(prefix="update-", suffix=".zip", dir=temp_dir)
            os.close(fd)
            target = Path(target_name)
            digest = hashlib.sha256()
            copied = 0
            with open(self.manifest["package_path"], "rb") as source, target.open("wb") as output:
                while True:
                    block = source.read(1024 * 1024)
                    if not block:
                        break
                    output.write(block)
                    digest.update(block)
                    copied += len(block)
                    self.progress.emit(min(100, int(copied * 100 / self.manifest["size_bytes"])))
            if copied != self.manifest["size_bytes"]:
                raise ValueError("下载包大小不完整。")
            self.status.emit("下载完成，正在校验 SHA-256…")
            if digest.hexdigest().lower() != self.manifest["sha256"]:
                raise ValueError("SHA-256 校验失败，已拒绝安装。")
            self.status.emit("SHA-256 校验通过，正在准备安装…")
            self.downloaded.emit(str(target))
        except Exception as exc:
            if target and target.exists():
                target.unlink(missing_ok=True)
            self.failed.emit(str(exc))


class ADBWorker(QThread):
    """寮傛 ADB 璁惧鎵弿鍣紝鍖呭惈浼樺寲鍚庣殑瓒呮椂鍜岃嚜鎰堥€昏緫"""
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, timeout=None):
        super().__init__()
        self.timeout = timeout or ADB_TIMEOUT

    def run(self):
        try:
            grouped_devices = {}
            for name in set(DEVICE_MAP.values()):
                grouped_devices[name] = {"usb": None, "wifi": None, "status": "offline"}

            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            
            def run_adb_devices(current_timeout):
                # 浣跨敤 subprocess.run 鎹曡幏 stdout 鍜?stderr
                result = subprocess.run(
                    [ADB_PATH, "devices"],
                    capture_output=True,
                    creationflags=creationflags,
                    timeout=current_timeout
                )
                
                # 灏濊瘯澶氶噸瑙ｇ爜浠ヨВ鍐?Windows 缂栫爜闂
                try:
                    stdout = result.stdout.decode('utf-8')
                    stderr = result.stderr.decode('utf-8')
                except UnicodeDecodeError:
                    stdout = result.stdout.decode('gbk', errors='replace')
                    stderr = result.stderr.decode('gbk', errors='replace')
                
                if result.returncode != 0:
                    raise subprocess.CalledProcessError(result.returncode, result.args, output=stdout, stderr=stderr)
                return stdout

            try:
                output = run_adb_devices(self.timeout)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
                # 灏濊瘯鑷剤锛氬鏋滃け璐ユ垨瓒呮椂锛屽皾璇曟洿褰诲簳鐨勬仮澶嶆湇鍔?                reason = "瓒呮椂" if isinstance(e, subprocess.TimeoutExpired) else f"閿欒 (鐘舵€佺爜 {e.returncode})"
                print(f"ADB devices 灏濊瘯澶辫触 ({reason})锛屾鍦ㄥ皾璇曞己鍒舵仮澶嶆湇鍔?..")
                
                try:
                    # First recovery attempt: restart the ADB server.
                    subprocess.run([ADB_PATH, "kill-server"], creationflags=creationflags, timeout=10)
                    subprocess.run([ADB_PATH, "start-server"], creationflags=creationflags, timeout=10)
                    time.sleep(1.0)
                    output = run_adb_devices(max(self.timeout, 8))
                except Exception:
                    # 绗簩娆″皾璇曪細Windows 绾у己鍒惰繘绋嬫竻鐞?(閽堝 adb.exe 褰诲簳鎸傛鐨勬儏鍐?
                    if sys.platform == "win32":
                        subprocess.run(["taskkill", "/F", "/IM", "adb.exe", "/T"], creationflags=creationflags, capture_output=True)
                    
                    time.sleep(1.5)
                    subprocess.run([ADB_PATH, "start-server"], creationflags=creationflags, timeout=15)
                    time.sleep(1.0)
                    output = run_adb_devices(max(self.timeout, 10))

            lines = output.strip().split('\n')[1:]
            online_ids = []
            for line in lines:
                fields = line.split()
                if len(fields) >= 2 and fields[1] == "device":
                    online_ids.append(fields[0])
            
            for dev_id in online_ids:
                is_wifi = ":" in dev_id or re.match(r'\d+\.\d+\.\d+\.\d+', dev_id)
                clean_id = dev_id.split(':')[0] if is_wifi else dev_id
                name = DEVICE_MAP.get(dev_id) or DEVICE_MAP.get(clean_id) or IP_NAME_CACHE.get(clean_id) or IP_NAME_CACHE.get(dev_id)
                
                if not name:
                    name = f"Unknown phone ({clean_id})"
                    if name not in grouped_devices:
                        grouped_devices[name] = {"usb": None, "wifi": None, "status": "offline"}

                entry = grouped_devices[name]
                entry["status"] = "online"
                if is_wifi:
                    entry["wifi"] = dev_id
                else:
                    entry["usb"] = dev_id

            self.finished.emit(grouped_devices)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
            # 鍗充娇閮ㄥ垎鎶ラ敊锛屼篃閫氳繃 finished 淇″彿浼犻€掑綋鍓嶇殑 grouped_devices 鐘舵€侊紙鑷冲皯鏄垵濮嬪寲鐨勭绾跨姸鎬侊級
            reason = "瓒呮椂" if isinstance(e, subprocess.TimeoutExpired) else f"閿欒 (鐘舵€佺爜 {e.returncode})"
            print(f"设备扫描异常终止（{reason}），返回基础设备列表")
            self.finished.emit(grouped_devices)
        except Exception as e:
            # Preserve the best device list available, then report the scan error.
            if 'grouped_devices' in locals():
                self.finished.emit(grouped_devices)
            self.error.emit(f"Unexpected device scan error: {e}")

class CallMonitorWorker(QThread):
    calls_found = pyqtSignal(dict)
    def __init__(self, devices):
        super().__init__()
        self.devices = devices
    @staticmethod
    def detect_call(device_id):
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        def adb(*args, timeout=3):
            result = subprocess.run([ADB_PATH, "-s", device_id, "shell", *args], capture_output=True, timeout=timeout, creationflags=flags)
            return (result.stdout + result.stderr).decode("utf-8", errors="replace")
        try:
            if re.search(r"mCallState\s*=\s*[12]", adb("dumpsys", "telephony.registry")):
                return "cellular"
        except Exception:
            pass
        try:
            windows = adb("dumpsys", "window", "windows") + "\n" + adb("dumpsys", "window", "displays")
            focus = re.search(r"(?:mCurrentFocus|mFocusedApp|topResumedActivity|mFocusedWindow).*com\.tencent\.mm[^\n]*", windows, re.I)
            if focus and re.search(r"VideoActivity|VoipActivity|voip.*incoming|incoming.*voip", focus.group(0), re.I):
                call_kind = "wechat_video" if re.search(r"video", focus.group(0), re.I) else "wechat_voice"
                # The active call page exposes a duration or hang-up control in WeChat's UI tree.
                try:
                    adb("uiautomator", "dump", "/sdcard/codex_call_state.xml", timeout=8)
                    hierarchy = adb("cat", "/sdcard/codex_call_state.xml", timeout=4)
                    import xml.etree.ElementTree as ET
                    root = ET.fromstring(hierarchy)
                    for node in root.iter("node"):
                        label = " ".join((node.attrib.get("text", ""), node.attrib.get("content-desc", "")))
                        is_hangup_control = re.search(r"\u6302\u65ad|hang.?up", label, re.I)
                        is_call_timer = (node.attrib.get("package") == "com.tencent.mm"
                                         and re.search(r"\b\d{2}:\d{2}\b", label))
                        if is_hangup_control or is_call_timer:
                            return call_kind + "_active"
                except Exception:
                    pass
                # MIUI/WeChat draws the call controls as icon-only views, so its accessibility tree may be empty.
                # The connected screen has one red button centered at the bottom; incoming has red-left/green-right.
                try:
                    shot = subprocess.run([ADB_PATH, "-s", device_id, "exec-out", "screencap", "-p"],
                                          capture_output=True, timeout=8, creationflags=flags)
                    image = QImage()
                    if shot.returncode == 0 and image.loadFromData(shot.stdout):
                        w, h = image.width(), image.height()
                        def color_share(cx, cy, kind):
                            matched = total = 0
                            for dy in range(-10, 11, 2):
                                for dx in range(-10, 11, 2):
                                    color = image.pixelColor(int(w*cx)+dx, int(h*cy)+dy)
                                    red, green, blue = color.red(), color.green(), color.blue()
                                    if kind == "red":
                                        matched += red > 145 and red > green*1.35 and red > blue*1.25
                                    else:
                                        matched += green > 105 and green > red*1.25 and green > blue*1.05
                                    total += 1
                            return matched / total
                        center_red = color_share(0.50, 0.83, "red")
                        left_red = color_share(0.23, 0.83, "red")
                        right_green = color_share(0.80, 0.83, "green")
                        if center_red > 0.45:
                            return call_kind + "_active"
                        if left_red > 0.35 and right_green > 0.35:
                            return call_kind
                except Exception:
                    pass
                return call_kind
        except Exception:
            pass
        try:
            output = adb("dumpsys", "notification", timeout=7)
            for block in re.split(r"(?=NotificationRecord\{|\* NotificationRecord)", output):
                if "com.tencent.mm" in block and re.search(r"callStyle|category=call|voip.*incoming|incoming.*voip", block, re.I):
                    return "wechat_video" if re.search(r"video", block, re.I) else "wechat_voice"
        except Exception:
            pass
        return ""
    def run(self):
        self.calls_found.emit({n: self.detect_call(d) for n, d in self.devices.items()})


class DeviceMetricsWorker(QThread):
    metrics_found = pyqtSignal(dict)

    def __init__(self, devices):
        super().__init__()
        self.devices = devices

    @staticmethod
    def read_metrics(device_id):
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        def adb(*args, timeout=5):
            result = subprocess.run([ADB_PATH, "-s", device_id, "shell", *args],
                                    capture_output=True, timeout=timeout, creationflags=flags)
            if result.returncode != 0:
                return ""
            return (result.stdout + result.stderr).decode("utf-8", errors="replace")
        metrics = {"battery": None, "temperature": None, "android_version": None}
        try:
            version = adb("getprop", "ro.build.version.release")
            if version:
                metrics["android_version"] = version.strip().splitlines()[0]
        except Exception:
            pass
        try:
            output = adb("dumpsys", "battery")
            level = re.search(r"(?m)^\s*level:\s*(\d+)", output)
            temp = re.search(r"(?m)^\s*temperature:\s*(-?\d+)", output, re.I)
            if level:
                metrics["battery"] = max(0, min(100, int(level.group(1))))
            if temp:
                raw = int(next(v for v in temp.groups() if v is not None))
                metrics["temperature"] = round(raw / 10 if abs(raw) >= 100 else raw, 1)
        except Exception:
            pass
        return metrics

    def run(self):
        result = {}
        for name, device_id in self.devices.items():
            result[name] = self.read_metrics(device_id)
        self.metrics_found.emit(result)


class NotificationWorker(QThread):
    notifications_found = pyqtSignal(dict)
    SMS_PACKAGE_FALLBACKS = {
        'com.android.mms', 'com.android.messaging', 'com.google.android.apps.messaging'
    }
    _sms_packages_by_device = {}

    def __init__(self, devices):
        super().__init__()
        self.devices = devices

    @staticmethod
    def clock_alarm_is_ringing(device_id, flags):
        """Check the active audio-focus owner, not the silent countdown card."""
        try:
            result = subprocess.run(
                [ADB_PATH, "-s", device_id, "shell", "dumpsys", "audio"],
                capture_output=True, timeout=6, creationflags=flags,
            )
            if result.returncode != 0:
                return False
            output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
            focus = output.split("Audio Focus stack entries", 1)
            if len(focus) < 2:
                return False
            focus = focus[1].split("No external focus policy", 1)[0]
            return bool(re.search(
                r"(?m)^.*pack:\s*com\.android\.deskclock\b.*usage=USAGE_ALARM.*$",
                focus,
            ))
        except Exception:
            return False

    @classmethod
    def read_notifications(cls, device_id):
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            result = subprocess.run([ADB_PATH, "-s", device_id, "shell", "dumpsys", "notification", "--noredact"],
                                    capture_output=True, timeout=12, creationflags=flags)
            if result.returncode != 0:
                return []
            raw = result.stdout + result.stderr
            try:
                output = raw.decode("utf-8")
            except UnicodeDecodeError:
                # Windows ADB may emit the local OEM code page even for UTF-8 Android text.
                output = raw.decode("mbcs", errors="replace")
        except Exception:
            return []

        sms_packages = cls._sms_packages_by_device.get(device_id)
        if sms_packages is None:
            sms_packages = set(cls.SMS_PACKAGE_FALLBACKS)
            try:
                role = subprocess.run(
                    [ADB_PATH, '-s', device_id, 'shell', 'cmd', 'role', 'get-role-holders', 'android.app.role.SMS'],
                    capture_output=True, timeout=5, creationflags=flags,
                )
                holder = (role.stdout + role.stderr).decode('utf-8', errors='replace').strip().splitlines()
                if role.returncode == 0:
                    sms_packages.update(line.strip() for line in holder if re.fullmatch(r'[A-Za-z0-9_.]+', line.strip()))
            except Exception:
                pass
            cls._sms_packages_by_device[device_id] = sms_packages

        notifications = []
        blocks = re.split(r"(?=NotificationRecord[({])", output)
        clock_audio_active = None
        for block in blocks:
            package = re.search(r"(?:pkg=|package=|opPkg=)([A-Za-z0-9_.]+)", block)
            if not package:
                continue
            package_name = package.group(1)
            # MTP file-access status is a persistent system message, not an alert.
            if package_name == 'com.android.mtp':
                continue
            extras = block.split("extras={", 1)[1].split("publicNotification=", 1)[0] if "extras={" in block else block
            title = re.search(r"android\.title=String \((.*)\)", extras)
            text = re.search(r"android\.(?:text|bigText)=String \((.*)\)", extras)
            if not title:
                title = re.search(r"(?m)^\s*title=([^\r\n]+)", block)
            if not text:
                text = re.search(r"(?m)^\s*text=([^\r\n]+)", block)
            when = re.search(r"\bwhen=([^\s,)]+)", block)
            if not when:
                when = re.search(r"(?m)^\s*postTime=([^\r\n]+)", block)
            if not when:
                when = re.search(r"(?m)^\s*mCreationTimeMs=(\d+)", block)
            sound = re.search(r"(?m)^\s*mSound=\s*(\S+)", block)
            if not sound:
                sound = re.search(r"effectiveNotificationChannel=[\s\S]*?mSound=([^,\s}]+)", block)
            has_sound = bool(sound and sound.group(1).lower() not in ('null', 'none'))
            if not has_sound:
                defaults = re.search(r"\bdefaults=0x([0-9a-f]+)", block, re.I)
                has_sound = bool(defaults and (int(defaults.group(1), 16) & 0x1))
            # A clock countdown stays in the notification shade while silent.
            # Only include it once Clock owns the active alarm audio focus.
            clock_alert = (
                package_name == 'com.android.deskclock'
                and bool(re.search(r"channel_id_deskclock_(?:timer|alarm|snooze)", block, re.I))
            )
            alarm_ringing = False
            if clock_alert:
                if clock_audio_active is None:
                    clock_audio_active = cls.clock_alarm_is_ringing(device_id, flags)
                alarm_ringing = clock_audio_active
                if not alarm_ringing:
                    continue
            elif not has_sound:
                continue
            kind = 'wechat' if package_name == 'com.tencent.mm' else 'sms' if package_name in sms_packages else 'other'
            app_name = {'wechat': '微信', 'sms': '短信'}.get(kind, package_name)
            if package_name in {'com.android.deskclock', 'com.google.android.deskclock', 'com.miui.clock'}:
                app_name = '时钟/闹钟'
            def clean(match):
                if not match:
                    return ""
                value = match.group(1).strip().strip('"')
                return "" if value in ("null", "None", "<null>") else value[:500]
            title_text = clean(title)
            body_text = clean(text)
            # Android may post a keyboard-layout prompt for scrcpy's HID device.
            if package_name == 'android' and re.fullmatch(
                r'配置[\s“”"‘’\'「」]*scrcpy[\s“”"‘’\'「」]*', title_text, re.IGNORECASE
            ):
                continue
            # dumpsys also exposes contentless persistent service records that
            # may be folded under Android's "More notifications" section.
            if not title_text and not body_text:
                continue
            notifications.append({
                "key": hashlib.sha1((package_name + "|" + title_text + "|" + body_text + "|" + clean(when)).encode("utf-8")).hexdigest(),
                "package": package_name,
                "app": app_name,
                "kind": kind,
                "title": title_text, "text": body_text, "when": clean(when),
                "has_sound": has_sound or alarm_ringing,
                "alarm_ringing": alarm_ringing,
                "alarm_type": ('timer' if 'timer' in block.lower() else 'alarm') if clock_alert else None,
            })
        return notifications

    def run(self):
        self.notifications_found.emit({name: self.read_notifications(device_id)
                                       for name, device_id in self.devices.items()})


from rabbit_ui import RabbitWindowMixin, DeviceCard, GLASS_STYLES, NIGHT_PALETTE, glass_surface
from device_settings import DeviceConfigDialog

class PhoneControlApp(RabbitWindowMixin, QWidget):
    def __init__(self, start_scanning=True):
        super().__init__()
        self.last_error_time = 0 # 璁板綍鏈€鍚庝竴娆″脊绐楁姤閿欐椂闂达紝闃叉鍫嗗彔
        self.scrcpy_processes = {}
        self._active_call_device_ids = set()
        self._notification_keys = {}
        self._unread_notifications = {}
        self._notification_history = {}
        self._priority_notification_history = {}
        self._seen_notification_devices = set()
        self._notification_connected_at = {}
        self.app_config = CONFIG
        self.persist_app_config = self.persist_config
        self.initUI()
        if CONFIG_WARNING:
            QTimer.singleShot(0, lambda: QMessageBox.warning(self, "配置文件", CONFIG_WARNING))
        self.notification_blink_timer = QTimer(self)
        self.notification_blink_timer.setInterval(500)
        self.notification_blink_timer.timeout.connect(self.toggle_notification_blink)
        
        # Render the configured devices before the first ADB scan completes.
        initial_payload = {}
        for name in set(DEVICE_MAP.values()):
            initial_payload[name] = {"usb": None, "wifi": None, "status": "offline"}
        self.handle_scan_results(initial_payload)
        
        # Start background device and call monitoring.
        if start_scanning:
            self.refresh_devices(silent=True)
            self.call_monitor_timer = QTimer(self)
            self.call_monitor_timer.setInterval(2500)
            self.call_monitor_timer.timeout.connect(self.check_calls)
            self.call_monitor_timer.start(1000)
            self.notification_timer = QTimer(self)
            self.notification_timer.setInterval(5000)
            self.notification_timer.timeout.connect(self.check_notifications)
            self.notification_timer.start(2000)
            self.metrics_timer = QTimer(self)
            self.metrics_timer.setInterval(30000)
            self.metrics_timer.timeout.connect(self.check_device_metrics)
            self.metrics_timer.start()
            QTimer.singleShot(1000, self.check_device_metrics)
        else:
            self.timer.stop()

    def persist_config(self):
        try:
            save_config(CONFIG)
            return True
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "保存设置失败",
                f"无法在程序文件夹保存 config.json：\n{exc}"
            )
            return False

    def manage_device_config(self):
        dialog = DeviceConfigDialog(
            self,
            DEVICE_MAP,
            CONFIG,
            self.persist_config,
            self.refresh_devices,
        )
        dialog.exec()

    def check_nas_update(self):
        if hasattr(self, "update_check_worker") and self.update_check_worker.isRunning():
            return
        if not getattr(sys, "frozen", False):
            QMessageBox.information(
                self, "在线升级",
                "在线升级适用于已打包的程序。开发源码时请使用最新打包版本。"
            )
            return
        self.btn_update.setEnabled(False)
        self.btn_update.setText("正在检查…")
        self.update_check_worker = NasUpdateCheckWorker()
        self.update_check_worker.update_found.connect(self.handle_nas_update_result)
        self.update_check_worker.failed.connect(self.handle_nas_update_error)
        self.update_check_worker.start()

    def handle_nas_update_error(self, message):
        if hasattr(self, "update_progress"):
            self.update_progress.close()
        self.btn_update.setEnabled(True)
        self.btn_update.setText("在线升级")
        QMessageBox.warning(
            self, "检查更新失败",
            f"无法读取 NAS 更新信息；软件仍可正常使用。\n{message}"
        )

    def handle_nas_update_result(self, result):
        self.btn_update.setEnabled(True)
        self.btn_update.setText("在线升级")
        if result.get("up_to_date"):
            QMessageBox.information(
                self, "在线升级",
                f"当前版本 V{APP_VERSION} 已是最新版本。"
            )
            return
        self.download_nas_update(result)

    def download_nas_update(self, manifest):
        self.btn_update.setEnabled(False)
        self.btn_update.setText("下载中…")
        notes = manifest.get("release_notes") or ["本次版本包含改进和问题修复。"]
        notes_text = "\n".join(f"• {note}" for note in notes)
        size_mb = manifest["size_bytes"] / (1024 * 1024)
        self.update_progress = QProgressDialog(
            f"发现 V{manifest['version']}，将自动下载并安装。\n"
            f"下载大小：{size_mb:.1f} MB\n\n更新内容：\n{notes_text}\n\n正在下载…",
            None, 0, 100, self,
        )
        self.update_progress.setWindowTitle("在线升级")
        self.update_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.update_progress.setAutoClose(False)
        self.update_progress.setAutoReset(False)
        self.update_progress.show()
        self.update_download_worker = NasPackageDownloadWorker(manifest)
        self.update_download_worker.progress.connect(self.update_progress.setValue)
        self.update_download_worker.status.connect(self.update_progress.setLabelText)
        self.update_download_worker.downloaded.connect(
            lambda package: self.install_nas_update(package, manifest["entry_point"])
        )
        self.update_download_worker.failed.connect(self.handle_nas_update_error)
        self.update_download_worker.start()

    def install_nas_update(self, package_path, entry_point):
        self.update_progress.close()
        try:
            if not APP_DIR.is_dir() or not os.access(APP_DIR, os.W_OK):
                raise PermissionError("程序文件夹不可写。请将软件放在可写文件夹后再升级。")
            entry = Path(entry_point)
            if entry.is_absolute() or ".." in entry.parts or entry.suffix.lower() != ".exe":
                raise ValueError("更新清单中的启动文件路径无效。")

            staging = Path(tempfile.mkdtemp(
                prefix=APP_DIR.name + ".update-",
                dir=str(APP_DIR.parent),
            ))
            staging_resolved = staging.resolve()
            with zipfile.ZipFile(package_path, "r") as archive:
                unpacked_size = 0
                for info in archive.infolist():
                    member = info.filename.replace("\\", "/")
                    member_posix = Path(member)
                    mode = (info.external_attr >> 16) & 0xFFFF
                    if (member.startswith("/") or any(":" in part for part in member.split("/"))
                            or ".." in member_posix.parts or stat.S_ISLNK(mode)):
                        raise ValueError("安装包包含不安全的文件路径。")
                    unpacked_size += info.file_size
                    if unpacked_size > 1024 * 1024 * 1024:
                        raise ValueError("安装包解压后的体积超过 1 GB。")
                    output = (staging / member).resolve()
                    if os.path.commonpath((str(staging_resolved), str(output))) != str(staging_resolved):
                        raise ValueError("安装包文件超出了暂存目录。")
                archive.extractall(staging)
            new_exe = staging / entry
            if not new_exe.is_file():
                raise ValueError("安装包中找不到新版本的启动程序。")

            helper_source = Path(resource_path("update_helper.ps1"))
            if not helper_source.is_file():
                raise FileNotFoundError("找不到随程序提供的更新助手。")
            helper_path = Path(tempfile.gettempdir()) / f"rabbit-update-{os.getpid()}.ps1"
            shutil.copy2(helper_source, helper_path)
            powershell = shutil.which("powershell.exe") or shutil.which("powershell")
            if not powershell:
                raise FileNotFoundError("本机找不到 Windows PowerShell。")
            arguments = [
                powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(helper_path),
                "-InstallDir", str(APP_DIR), "-StagingDir", str(staging),
                "-ParentPid", str(os.getpid()), "-NewEntryPoint", str(entry),
                "-OldEntryPoint", Path(sys.executable).name,
                "-DownloadedPackage", str(package_path),
            ]
            # DETACHED_PROCESS can leave PowerShell alive without executing the
            # helper from a GUI-launched frozen app. CREATE_NO_WINDOW keeps it
            # hidden while allowing the update script to run.
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            # Keep the helper's working directory outside the install tree;
            # otherwise Windows may hold the directory open while it is swapped.
            subprocess.Popen(
                arguments, close_fds=True, creationflags=flags,
                cwd=tempfile.gettempdir(),
            )
            self.btn_update.setText("正在安装…")
            QApplication.quit()
        except Exception as exc:
            self.btn_update.setEnabled(True)
            self.btn_update.setText("在线升级")
            try:
                if "staging" in locals() and staging.exists():
                    shutil.rmtree(staging, ignore_errors=True)
                Path(package_path).unlink(missing_ok=True)
            except OSError:
                pass
            QMessageBox.warning(self, "安装准备失败", str(exc))

    def activate_window(self):
        # Restore minimized windows and ask Windows to foreground this instance.
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                user32 = ctypes.windll.user32
                SW_RESTORE = 9
                SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW = 0x0002, 0x0001, 0x0040
                HWND_TOPMOST = ctypes.c_void_p(-1)
                HWND_NOTOPMOST = ctypes.c_void_p(-2)
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(100, self.raise_)
        QTimer.singleShot(100, self.activateWindow)

    def refresh_devices(self, silent=False):
        # Start the asynchronous ADB device scan.
        if hasattr(self, 'scan_worker') and self.scan_worker.isRunning():
            return
        
        current_timeout = max(10, ADB_TIMEOUT)
        
        if not silent:
            self.btn_refresh.set_scanning(True)
            
        self.scan_worker = ADBWorker(timeout=current_timeout)
        self.scan_worker.finished.connect(self.handle_scan_results)
        self.scan_worker.error.connect(lambda msg: self._handle_error(msg, silent))
        if not silent:
            self.scan_worker.finished.connect(lambda: self.btn_refresh.set_scanning(False))
        self.scan_worker.start()

    def _handle_error(self, err_msg, silent=False):
        # 浠呭湪闈為潤榛樻ā寮忎笅鎵撳嵃鎿嶄綔澶辫触锛屽噺灏戞帶鍒跺彴鍣煶
        if not silent:
            print(f"鎿嶄綔澶辫触: {err_msg}")
            # 闃叉 2 绉掑唴閲嶅寮瑰嚭鐩稿悓鐨勯樆濉炲紡绐楀彛
            curr_time = time.time()
            if curr_time - self.last_error_time < 2:
                return
            self.last_error_time = curr_time
            QMessageBox.warning(self, "鎸囦护鎵ц寮傚父", f"鎵ц涓亣鍒伴敊璇?\n{err_msg}")
        # else: 鍙互璁板綍鍒版棩蹇楁枃浠讹紝濡傛灉闇€瑕佺殑璇?
    def handle_scan_results(self, grouped_devices):
        # Update device cards from the latest scan results.
        # 1. 鑾峰彇褰撳墠 UI 涓殑鍗＄墖
        existing_widgets = {
            card.name: card for card in self.scroll_content.findChildren(DeviceCard)
        }

        # 2. 鍑嗗鏂版暟鎹垪琛?(杩囨护閲嶅/鏃犳晥椤?
        new_names = sorted(grouped_devices.keys(), key=lambda k: (grouped_devices[k]["status"] != "online", k.casefold()))
        visible_names = []
        for name in new_names:
            data = grouped_devices[name]
            if data["status"] == "offline" and (name.startswith("未知手机") or not any(v for v in DEVICE_MAP.values() if v == name)):
                continue
            visible_names.append(name)

        # 3. 鍒犻櫎宸叉秷澶辩殑璁惧
        for name, widget in list(existing_widgets.items()):
            if name not in visible_names:
                self.device_list_layout.removeWidget(widget)
                widget.deleteLater()
                del existing_widgets[name]

        for index in range(self.device_list_layout.count() - 1, -1, -1):
            item = self.device_list_layout.itemAt(index)
            widget = item.widget()
            if widget and widget.objectName() == "DeviceCardSeparator":
                self.device_list_layout.removeWidget(widget)
                widget.deleteLater()

        newly_connected = False
        for idx, name in enumerate(visible_names):
            data = grouped_devices[name]
            if name in existing_widgets:
                was_online = existing_widgets[name].data.get('status') == 'online'
                is_online = data.get('status') == 'online'
                if is_online and not was_online:
                    newly_connected = True
                    self._seen_notification_devices.discard(name)
                    self._notification_connected_at[name] = int(time.time() * 1000)
                elif not is_online:
                    self._notification_connected_at.pop(name, None)
                existing_widgets[name].update_data(data)
                card = existing_widgets[name]
            else:
                card = DeviceCard(name, data, self)
                if data.get('status') == 'online':
                    newly_connected = True
                    self._notification_connected_at[name] = int(time.time() * 1000)
            self.device_list_layout.removeWidget(card)
            row, column = divmod(idx, 2)
            self.device_list_layout.addWidget(card, row * 2, column * 2)

        card_rows = (len(visible_names) + 1) // 2
        for row in range(card_rows - 1):
            divider = QFrame(self.scroll_content)
            divider.setObjectName("DeviceCardSeparator")
            divider.setFixedHeight(2)
            self.device_list_layout.addWidget(divider, row * 2 + 1, 0, 1, 3)

        if visible_names:
            # One continuous center rule deliberately crosses every horizontal rule.
            divider = QFrame(self.scroll_content)
            divider.setObjectName("DeviceCardSeparator")
            divider.setFixedWidth(2)
            self.device_list_layout.addWidget(divider, 0, 1, max(1, card_rows * 2 - 1), 1)

        online = sum(grouped_devices[name]['status'] == 'online' for name in visible_names)
        self.set_device_counts(len(visible_names), online)
        if newly_connected:
            QTimer.singleShot(0, self.check_device_metrics)

    def check_calls(self):
        if hasattr(self, 'call_monitor_worker') and self.call_monitor_worker.isRunning():
            return
        devices = {}
        for card in self.scroll_content.findChildren(DeviceCard):
            if card.data.get('status') == 'online':
                did = card.data.get('usb') or card.data.get('wifi')
                if did:
                    devices[card.name] = did
        if not devices:
            self.update_call_alerts({})
            return
        self.call_monitor_worker = CallMonitorWorker(devices)
        self.call_monitor_worker.calls_found.connect(self.update_call_alerts)
        self.call_monitor_worker.start()

    def check_device_metrics(self):
        if hasattr(self, 'metrics_worker') and self.metrics_worker.isRunning():
            return
        devices = {}
        for card in self.scroll_content.findChildren(DeviceCard):
            if card.data.get('status') == 'online':
                device_id = card.data.get('usb') or card.data.get('wifi')
                if device_id:
                    devices[card.name] = device_id
        if not devices:
            return
        self.metrics_worker = DeviceMetricsWorker(devices)
        self.metrics_worker.metrics_found.connect(self.update_device_metrics)
        self.metrics_worker.start()

    def check_notifications(self):
        if hasattr(self, 'notification_worker') and self.notification_worker.isRunning():
            return
        devices = {}
        for card in self.scroll_content.findChildren(DeviceCard):
            if card.data.get('status') == 'online':
                device_id = card.data.get('usb') or card.data.get('wifi')
                if device_id:
                    devices[card.name] = device_id
        if devices:
            self.notification_worker = NotificationWorker(devices)
            self.notification_worker.notifications_found.connect(self.update_notifications)
            self.notification_worker.start()

    def update_notifications(self, results):
        cards = {card.name: card for card in self.scroll_content.findChildren(DeviceCard)}
        for device_name, notifications in results.items():
            for item in notifications:
                item['device'] = device_name
            keys = {item['key'] for item in notifications}
            previous = self._notification_keys.get(device_name, set())
            unseen = keys - previous
            first_snapshot = device_name not in self._seen_notification_devices
            if first_snapshot:
                connected_at = self._notification_connected_at.get(device_name, 0)
                unseen = {
                    item['key'] for item in notifications
                    if item.get('alarm_ringing') or
                    (item.get('when', '').isdigit() and int(item['when']) > connected_at)
                }
                self._seen_notification_devices.add(device_name)
            existing = {item['key']: item for item in self._unread_notifications.get(device_name, [])}
            current_by_key = {item['key']: item for item in notifications}
            for key, old_item in existing.items():
                current_item = current_by_key.get(key)
                if current_item:
                    old_item.update(current_item)
                elif old_item.get('alarm_ringing'):
                    old_item['alarm_ringing'] = False
            for item in notifications:
                if item['key'] in unseen:
                    self._notification_history.setdefault(device_name, {})[item['key']] = item.copy()
                    if item.get('kind') in ('wechat', 'sms'):
                        self._priority_notification_history.setdefault(device_name, {})[item['key']] = item.copy()
                if item['key'] in unseen:
                    existing[item['key']] = item
            self._unread_notifications[device_name] = list(existing.values())
            self._notification_keys[device_name] = keys
            card = cards.get(device_name)
            if card:
                card.set_notifications(self._unread_notifications[device_name], bool(unseen))
        has_unread = any(self._unread_notifications.values())
        if has_unread:
            self.notification_blink_timer.start()
        else:
            self.notification_blink_timer.stop()

    def toggle_notification_blink(self):
        self.notification_blink_on = not getattr(self, 'notification_blink_on', False)
        for card in self.scroll_content.findChildren(DeviceCard):
            card.set_notifications(self._unread_notifications.get(card.name, []), self.notification_blink_on)

    def show_device_notifications(self, device_name):
        notifications = self._unread_notifications.get(device_name, [])
        device_id = next((card.data.get('usb') or card.data.get('wifi')
                          for card in self.scroll_content.findChildren(DeviceCard)
                          if card.name == device_name and card.data.get('status') == 'online'), None)
        if not notifications:
            if device_id:
                notifications = NotificationWorker.read_notifications(device_id)
                self.update_notifications({device_name: notifications})
                notifications = self._unread_notifications.get(device_name, [])
        shown_keys = {item['key'] for item in notifications}
        dialog = QDialog(self)
        dialog.setWindowTitle(f'{device_name} · 通知')
        dialog.resize(720, 520)
        palette = NIGHT_PALETTE
        scheme = self.glass_style
        accent = GLASS_STYLES[scheme][1][0]
        dialog.setStyleSheet(
            f"QDialog {{ background: {palette['bg']}; color: {palette['text']}; }}"
            f"QTabWidget::pane {{ background: {palette['bg']}; border: 1px solid {palette['border']}; "
            'border-radius: 9px; top: -1px; }'
            f"QTabBar::tab {{ background: {palette['card']}; color: #DCE6F3; border: 1px solid {palette['border']}; "
            'padding: 9px 17px; min-width: 120px; border-top-left-radius: 7px; '
            'border-top-right-radius: 7px; margin-right: 4px; font-size: 13px; }'
            f"QTabBar::tab:selected {{ background: {glass_surface(scheme, accent)}; color: #FFFFFF; "
            f"border-color: {accent}; font-weight: 700; }}"
            f"QTabBar::tab:hover {{ background: {glass_surface(scheme, accent, 'hover')}; color: #FFFFFF; }}"
            f"QPushButton {{ background: {palette['card']}; color: {palette['text']}; border: 1px solid {palette['border']}; "
            'border-radius: 8px; padding: 7px 16px; }'
            f"QPushButton:hover {{ background: {palette['track']}; border-color: {accent}; }}"
        )
        layout = QVBoxLayout(dialog)
        tabs = QTabWidget()
        lists = {}
        history = list(self._notification_history.get(device_name, {}).values())
        focused_by_key = dict(self._priority_notification_history.get(device_name, {}))
        for item in notifications:
            if item.get('kind') in ('wechat', 'sms'):
                focused_by_key[item['key']] = item
        focused_notifications = list(focused_by_key.values())
        for category, label in (
            ('unread', f'未读通知  ·  {len(notifications)}'),
            ('wechat_sms', f'微信和短信  ·  {len(focused_notifications)}'),
            ('history', f'历史通知  ·  {len(history)}'),
        ):
            listing = QListWidget()
            listing.setSpacing(5)
            listing.setAlternatingRowColors(False)
            listing.setWordWrap(True)
            listing.setStyleSheet(
                f"QListWidget {{ background: {palette['bg']}; color: #E7EEF8; border: 1px solid {palette['border']}; "
                'border-radius: 9px; padding: 7px; font-size: 13px; }'
                f"QListWidget::item {{ background: {palette['card']}; border: 1px solid {palette['border']}; "
                'border-radius: 7px; padding: 9px 10px; margin: 2px; }'
                f"QListWidget::item:selected {{ background: {glass_surface(scheme, accent)}; border-color: {accent}; color: #FFFFFF; }}"
            )
            lists[category] = listing
            tabs.addTab(listing, label)
        categories = {
            'unread': notifications,
            'wechat_sms': focused_notifications,
            'history': history,
        }
        for category, entries in categories.items():
            for item in reversed(entries):
                kind = item.get('kind', 'wechat' if item.get('package') == 'com.tencent.mm' else 'other')
                is_wechat = kind == 'wechat'
                is_sms = kind == 'sms'
                source = item.get('app', item.get('package', '未知应用'))
                title = item.get('title') or '（无标题）'
                body = item.get('text') or '（无正文）'
                time_label = item.get('when') or '时间未知'
                if time_label.isdigit():
                    try:
                        time_label = datetime.fromtimestamp(int(time_label) / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    except (OverflowError, OSError, ValueError):
                        time_label = '时间未知'
                row = QListWidgetItem(f'{source}  ·  {title}\n发出时间：{time_label}\n{body}')
                row.setData(Qt.ItemDataRole.UserRole, item)
                is_alarm = bool(item.get('alarm_ringing'))
                row.setForeground(QColor('#FF9AA5' if is_alarm else '#FFE08A' if is_wechat else '#8BE4FF' if is_sms else '#DCE6F3'))
                row.setBackground(QColor('#4A2532' if is_alarm else '#49351F' if is_wechat else '#17394A' if is_sms else palette['card']))
                if is_wechat or is_alarm:
                    font = row.font()
                    font.setBold(True)
                    row.setFont(font)
                lists[category].addItem(row)
            if not entries:
                empty_text = {
                    'unread': '暂无未读通知',
                    'wechat_sms': '暂无微信或短信声音通知',
                    'history': '设备连接 ADB 后收到的通知会显示在这里',
                }[category]
                empty = QListWidgetItem(empty_text)
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                empty.setForeground(QColor('#91A0B4'))
                lists[category].addItem(empty)
        layout.addWidget(tabs, 1)
        clear_history_button = QPushButton('清除历史通知')
        clear_history_button.setVisible(tabs.currentIndex() == 2)
        clear_priority_button = QPushButton('清除微信和短信记录')
        clear_priority_button.setVisible(tabs.currentIndex() == 1)
        stop_alarm_button = QPushButton('停止手机闹铃')
        stop_alarm_button.setObjectName('StopAlarmButton')
        stop_alarm_button.setProperty('alarmBlink', False)
        stop_alarm_button.setMinimumWidth(150)
        stop_alarm_button.setMinimumHeight(38)
        stop_alarm_button.setCursor(Qt.CursorShape.PointingHandCursor)
        stop_alarm_button.setStyleSheet(
            f"QPushButton#StopAlarmButton {{ background: {glass_surface(scheme, '#FF526B')}; "
            'color: #FFFFFF; border: 1px solid #FF8495; border-radius: 9px; '
            'padding: 8px 18px; font-weight: 700; font-size: 13px; }'
            'QPushButton#StopAlarmButton[alarmBlink="true"] { '
            'background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FF866B, stop:1 #E94172); '
            'border: 2px solid #FFD19A; color: #FFFFFF; }'
            'QPushButton#StopAlarmButton:disabled { background: #30394A; color: #9AA6B8; '
            'border: 1px solid #46536A; }'
        )
        stop_alarm_glow = QGraphicsDropShadowEffect(stop_alarm_button)
        stop_alarm_glow.setOffset(0, 0)
        stop_alarm_glow.setColor(QColor('#FF657A'))
        stop_alarm_glow.setBlurRadius(0)
        stop_alarm_button.setGraphicsEffect(stop_alarm_glow)
        alarm_blink_timer = QTimer(dialog)
        alarm_blink_timer.setInterval(450)

        def set_alarm_blink(enabled):
            stop_alarm_button.setProperty('alarmBlink', bool(enabled))
            stop_alarm_button.style().unpolish(stop_alarm_button)
            stop_alarm_button.style().polish(stop_alarm_button)
            stop_alarm_button.update()
            stop_alarm_glow.setBlurRadius(
                25 if enabled else 10 if stop_alarm_button.isVisible() and stop_alarm_button.isEnabled() else 0
            )
            stop_alarm_glow.setColor(QColor('#FFD17C' if enabled else '#FF657A'))

        def toggle_alarm_blink():
            set_alarm_blink(not bool(stop_alarm_button.property('alarmBlink')))

        alarm_blink_timer.timeout.connect(toggle_alarm_blink)

        def update_stop_alarm_button(active):
            active = bool(active)
            stop_alarm_button.setVisible(active)
            if active and stop_alarm_button.text() != '已发送停止指令':
                stop_alarm_button.setEnabled(True)
                if not alarm_blink_timer.isActive():
                    set_alarm_blink(False)
                    alarm_blink_timer.start()
            else:
                stop_alarm_button.setEnabled(False)
                alarm_blink_timer.stop()
                set_alarm_blink(False)
                if not active:
                    stop_alarm_button.setText('停止手机闹铃')
        stop_alarm_button.setVisible(False)
        stop_alarm_button.setEnabled(False)
        actions = QHBoxLayout()
        actions.addWidget(stop_alarm_button)
        actions.addStretch()
        actions.addWidget(clear_priority_button)
        actions.addWidget(clear_history_button)
        layout.addLayout(actions)
        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlaceholderText('选择一条通知查看完整内容')
        details.setMinimumHeight(130)
        details.setStyleSheet(
            f"QPlainTextEdit {{ background: {palette['bg']}; color: #F3F6FB; border: 1px solid {palette['border']}; "
            f"border-radius: 8px; padding: 9px; selection-background-color: {accent}; "
            'selection-color: #FFFFFF; font-size: 13px; }'
        )
        layout.addWidget(details)

        def selection_changed(category, row):
            item = row.data(Qt.ItemDataRole.UserRole) if row else None
            is_active_alarm = bool(
                category == 'unread' and item and item.get('alarm_ringing')
            )
            update_stop_alarm_button(is_active_alarm)
            if item:
                source = '微信' if item.get('package') == 'com.tencent.mm' else item.get('app', item.get('package', '未知应用'))
                when = item.get('when') or ''
                if when.isdigit():
                    try:
                        when = datetime.fromtimestamp(int(when) / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    except (OverflowError, OSError, ValueError):
                        pass
                details.setPlainText(
                    f"来源应用：{source}（{item.get('package', '')}）\n"
                    f"通知时间：{when or '系统未提供'}\n"
                    f"通知标题：{item.get('title') or '（无标题）'}\n\n"
                    f"通知内容：\n{item.get('text') or '（无正文）'}")
            else:
                details.clear()
        for category, listing in lists.items():
            listing.currentItemChanged.connect(lambda current, _previous, c=category: selection_changed(c, current))
        if categories['unread']:
            lists['unread'].setCurrentRow(0)
        tab_categories = ('unread', 'wechat_sms', 'history')
        tabs.currentChanged.connect(
            lambda index: selection_changed(tab_categories[index], lists[tab_categories[index]].currentItem())
        )
        tabs.currentChanged.connect(lambda index: clear_history_button.setVisible(index == 2))
        tabs.currentChanged.connect(lambda index: clear_priority_button.setVisible(index == 1))

        def clear_priority_history():
            self._priority_notification_history[device_name] = {}
            lists['wechat_sms'].clear()
            empty = QListWidgetItem('微信和短信历史记录已清除')
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            empty.setForeground(QColor('#91A0B4'))
            lists['wechat_sms'].addItem(empty)
            tabs.setTabText(1, '微信和短信  ·  0')
            details.clear()

        clear_priority_button.clicked.connect(clear_priority_history)

        def clear_history():
            self._notification_history[device_name] = {}
            lists['history'].clear()
            empty = QListWidgetItem('历史通知已清除')
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            empty.setForeground(QColor('#91A0B4'))
            lists['history'].addItem(empty)
            tabs.setTabText(2, '历史通知  ·  0')
            details.clear()

        clear_history_button.clicked.connect(clear_history)

        def stop_phone_alarm():
            category = tab_categories[tabs.currentIndex()]
            row = lists[category].currentItem()
            item = row.data(Qt.ItemDataRole.UserRole) if row else None
            if not device_id or not item or not item.get('alarm_ringing'):
                return
            action = ('miui.intent.action.DISMISS_TIMER'
                      if item.get('alarm_type') == 'timer'
                      else 'android.intent.action.DISMISS_ALARM')
            command = [
                ADB_PATH, '-s', device_id, 'shell', 'am', 'start',
                '-a', action,
                '-n', 'com.android.deskclock/.HandleSetAlarmActivity',
            ]
            if item.get('alarm_type') != 'timer':
                command.extend(['--es', 'android.intent.extra.alarm.SEARCH_MODE', 'android.next'])
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            try:
                result = subprocess.run(command, capture_output=True, timeout=8, creationflags=flags)
                output = (result.stdout + result.stderr).decode('utf-8', errors='replace')
                if result.returncode != 0 or 'Permission Denial' in output or 'Error:' in output:
                    QMessageBox.warning(dialog, '停止闹铃失败', output.strip() or '手机未接受停止指令。')
                    return
                stop_alarm_button.setText('已发送停止指令')
                update_stop_alarm_button(True)
            except Exception as error:
                QMessageBox.warning(dialog, '停止闹铃失败', str(error))

        stop_alarm_button.clicked.connect(stop_phone_alarm)

        def refresh_alarm_button():
            category = tab_categories[tabs.currentIndex()]
            row = lists[category].currentItem()
            item = row.data(Qt.ItemDataRole.UserRole) if row else None
            active = bool(category == 'unread' and item and item.get('alarm_ringing'))
            update_stop_alarm_button(active)

        alarm_button_timer = QTimer(dialog)
        alarm_button_timer.setInterval(700)
        alarm_button_timer.timeout.connect(refresh_alarm_button)
        alarm_button_timer.start()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        self._unread_notifications[device_name] = [
            item for item in self._unread_notifications.get(device_name, [])
            if item['key'] not in shown_keys
        ]
        card = next((card for card in self.scroll_content.findChildren(DeviceCard) if card.name == device_name), None)
        if card:
            card.set_notifications(self._unread_notifications[device_name])
        if not any(self._unread_notifications.values()):
            self.notification_blink_timer.stop()

    def update_device_metrics(self, metrics):
        cards = {card.name: card for card in self.scroll_content.findChildren(DeviceCard)}
        for name, values in metrics.items():
            if name in cards:
                cards[name].set_device_metrics(values)

    def update_call_alerts(self, calls):
        active_device_ids = set()
        for card in self.scroll_content.findChildren(DeviceCard):
            alert = calls.get(card.name, '')
            if card.call_alert != alert:
                card.set_call_alert(alert)
            if alert and card.data.get('status') == 'online':
                device_id = card.data.get('usb') or card.data.get('wifi')
                if device_id:
                    active_device_ids.add(device_id)

        new_call_devices = active_device_ids - self._active_call_device_ids
        self._active_call_device_ids = active_device_ids
        if active_device_ids:
            self.call_blink_timer.start()
        else:
            self.call_blink_timer.stop()
        if new_call_devices:
            self.activate_window()
            QTimer.singleShot(250, lambda ids=tuple(new_call_devices): self.activate_projection_windows(ids))

    def activate_projection_windows(self, device_ids):
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        SW_RESTORE = 9
        HWND_TOPMOST, HWND_NOTOPMOST = ctypes.c_void_p(-1), ctypes.c_void_p(-2)
        SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0040
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows.argtypes = [callback_type, ctypes.c_void_p]
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        for device_id in device_ids:
            process = self.scrcpy_processes.get(device_id)
            target_pid = process.pid if process and process.poll() is None else None
            target_model = ''
            if target_pid is None:
                # A scrcpy window may have been left open across an app restart; its default title is the phone model.
                try:
                    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                    model = subprocess.run([ADB_PATH, "-s", device_id, "shell", "getprop", "ro.product.model"],
                                           capture_output=True, timeout=2, creationflags=flags)
                    target_model = model.stdout.decode("utf-8", errors="replace").strip().casefold()
                except Exception:
                    continue
            windows = []
            def collect_window(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                if target_pid is not None:
                    process_id = ctypes.c_ulong()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
                    if process_id.value == target_pid:
                        windows.append(hwnd)
                elif target_model:
                    length = user32.GetWindowTextLengthW(hwnd)
                    title = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, title, length + 1)
                    if title.value.strip().casefold() == target_model:
                        windows.append(hwnd)
                return True
            callback = callback_type(collect_window)
            user32.EnumWindows(callback, None)
            for hwnd in windows:
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                user32.SetForegroundWindow(hwnd)

    def handle_call(self, device_id, action, card):
        call_type = card.call_alert
        def tap_wechat_control(did):
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            path = "/sdcard/codex_call_window.xml"
            size = subprocess.run([ADB_PATH, "-s", did, "shell", "wm", "size"],
                                  capture_output=True, timeout=5, creationflags=flags)
            dimensions = re.findall(rb"(\d+)x(\d+)", size.stdout)
            if not dimensions:
                raise RuntimeError("Cannot determine phone screen size")
            width, height = map(int, dimensions[-1])
            if width >= height:
                raise RuntimeError("WeChat call controls currently require portrait screen")

            def read_ui():
                dump = subprocess.run([ADB_PATH, "-s", did, "shell", "uiautomator", "dump", path],
                                      capture_output=True, timeout=12, creationflags=flags)
                if dump.returncode != 0:
                    return None
                result = subprocess.run([ADB_PATH, "-s", did, "shell", "cat", path],
                                        capture_output=True, timeout=5, creationflags=flags)
                try:
                    import xml.etree.ElementTree as ET
                    return ET.fromstring(result.stdout.decode("utf-8", errors="replace"))
                except Exception:
                    return None

            def tap(x, y):
                return subprocess.run([ADB_PATH, "-s", did, "shell", "input", "tap", str(x), str(y)],
                                      capture_output=True, timeout=5, creationflags=flags)

            # The first WeChat call UI on this MIUI phone is a floating invite banner.
            # Open it before trying to operate the full incoming-call screen.
            initial = read_ui()
            banner_bounds = None
            if initial is not None:
                for node in initial.iter("node"):
                    label = " ".join((node.attrib.get("text", ""), node.attrib.get("content-desc", "")))
                    if re.search(r"\u9080\u8bf7.*(?:\u8bed\u97f3|\u89c6\u9891).*\u901a\u8bdd|invitation.*(?:voice|video).*call", label, re.I):
                        banner_bounds = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
                        if banner_bounds:
                            break
            if banner_bounds:
                x1, y1, x2, y2 = map(int, banner_bounds.groups())
                opened = tap((x1+x2)//2, (y1+y2)//2)
            else:
                # MIUI's incoming-call floating card occupies the upper center of the home screen.
                opened = tap(int(width * 0.50), int(height * 0.14))
            if opened.returncode != 0:
                raise RuntimeError("Could not open WeChat incoming-call banner")
            time.sleep(0.9)

            root = read_ui()
            patterns = (r"\u63a5\u542c|\u63a5\u53d7|\u63a5\u901a|answer|accept" if action == "answer"
                        else r"\u62d2\u7edd|\u62d2\u63a5|\u6302\u65ad|decline|reject|hang.?up")
            if root is not None:
                for node in root.iter("node"):
                    label = " ".join((node.attrib.get("text", ""), node.attrib.get("content-desc", "")))
                    if not re.search(patterns, label, re.I):
                        continue
                    bounds = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
                    if bounds:
                        x1, y1, x2, y2 = map(int, bounds.groups())
                        result = tap((x1+x2)//2, (y1+y2)//2)
                        if result.returncode == 0:
                            return "accessibility control"

            # Icon-only incoming screen: red decline left, green answer right, near bottom.
            x = int(width * (0.80 if action == "answer" else 0.23))
            y = int(height * 0.83)
            result = tap(x, y)
            if result.returncode != 0:
                raise RuntimeError(result.stderr.decode("utf-8", errors="replace") or "WeChat call-screen tap failed")
            return "incoming-call screen"
        def send_phone_key(did):
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            keycode = "KEYCODE_HEADSETHOOK" if action == "answer" else "KEYCODE_ENDCALL"
            result = subprocess.run([ADB_PATH, "-s", did, "shell", "input", "keyevent", keycode],
                                    capture_output=True, timeout=5, creationflags=flags)
            if result.returncode != 0:
                raise RuntimeError(result.stderr.decode("utf-8", errors="replace") or "ADB call action failed")
            return True

        def tap_wechat_hangup(did):
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            size = subprocess.run([ADB_PATH, "-s", did, "shell", "wm", "size"],
                                  capture_output=True, timeout=5, creationflags=flags)
            dimensions = re.findall(rb"(\d+)x(\d+)", size.stdout)
            if not dimensions:
                raise RuntimeError("Cannot determine phone screen size")
            width, height = map(int, dimensions[-1])
            result = subprocess.run([ADB_PATH, "-s", did, "shell", "input", "tap",
                                     str(width // 2), str(int(height * 0.83))],
                                    capture_output=True, timeout=5, creationflags=flags)
            if result.returncode != 0:
                raise RuntimeError(result.stderr.decode("utf-8", errors="replace") or "WeChat hang-up tap failed")
            return True

        if call_type in ("wechat_video_active", "wechat_voice_active"):
            operation = tap_wechat_hangup
        elif call_type.startswith("wechat_"):
            operation = tap_wechat_control
        else:
            operation = send_phone_key
        def done(_result=None):
            card.set_call_action_pending(False)
        worker = CommandWorker(operation, device_id)
        worker.finished.connect(done)
        worker.error.connect(lambda err: (card.set_call_action_pending(False), print(f"Call action failed: {err}")))
        if not hasattr(self, "bg_workers"):
            self.bg_workers = []
        self.bg_workers.append(worker)
        worker.finished.connect(lambda: self.bg_workers.remove(worker) if worker in self.bg_workers else None)
        worker.error.connect(lambda _err: self.bg_workers.remove(worker) if worker in self.bg_workers else None)
        worker.start()

    def open_device(self, device_id):
        existing = self.scrcpy_processes.get(device_id)
        if existing and existing.poll() is None:
            self.activate_projection_windows((device_id,))
            return
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        projection_env = os.environ.copy()
        icon_dir = resource_path(os.path.join("assets", "projection-icon"))
        if os.path.isfile(os.path.join(icon_dir, "scrcpy.png")):
            projection_env["SCRCPY_ICON_DIR"] = icon_dir
        # UHID forwards physical keyboard input to Android's input method.
        # Keep scrcpy's default two-way clipboard synchronization enabled.
        log = tempfile.TemporaryFile()
        try:
            process = subprocess.Popen(
                [SCRCPY_PATH, "-S", "-s", device_id, "--keyboard=uhid"],
                creationflags=creationflags, stderr=log, env=projection_env)
        except OSError:
            log.close()
            raise
        self.scrcpy_processes[device_id] = process

        def check_keyboard_startup():
            try:
                if process.poll() is None or self.scrcpy_processes.get(device_id) is not process:
                    return
                log.seek(0)
                error = log.read().decode("utf-8", errors="replace")
                if "uhid" not in error.lower() or "error" not in error.lower():
                    return
                # Older devices may not permit UHID. SDK mode still supports
                # keyboard shortcuts and clipboard paste.
                self.scrcpy_processes[device_id] = subprocess.Popen(
                    [SCRCPY_PATH, "-S", "-s", device_id, "--keyboard=sdk"],
                    creationflags=creationflags, env=projection_env)
                QMessageBox.information(
                    self, "键盘输入", "此设备无法使用物理键盘模式，已切换为普通输入模式。\n"
                    "中文可先在电脑复制，再在手机输入框中粘贴。")
            finally:
                log.close()

        QTimer.singleShot(2500, check_keyboard_startup)

    def wake_assistant(self, device_id):
        def logic(did):
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            package = subprocess.run(
                [ADB_PATH, "-s", did, "shell", "pm", "path", "com.miui.voiceassist"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=ADB_TIMEOUT, creationflags=flags)
            if "package:" in package.stdout:
                command = ["am", "start", "-a", "android.intent.action.ASSIST",
                           "-p", "com.miui.voiceassist"]
            else:
                command = ["input", "keyevent", "KEYCODE_ASSIST"]
            result = subprocess.run(
                [ADB_PATH, "-s", did, "shell", *command],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=ADB_TIMEOUT, creationflags=flags)
            if result.returncode or "Error:" in result.stdout or "Error type" in result.stdout:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "助手键发送失败")
        self._run_adb_async(logic, device_id)

    def clean_background(self, device_id, callback=None):
        def logic(did):
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            subprocess.run([ADB_PATH, "-s", did, "shell", "input", "keyevent", "187"],
                           creationflags=creationflags, timeout=5, check=True)

            # Recent-apps animations vary by device. Prefer the live bounds of
            # the clear-all control from Android's accessibility tree.
            clear_bounds = None
            time.sleep(0.25)
            for attempt in range(2):
                try:
                    xml = subprocess.check_output(
                        [ADB_PATH, "-s", did, "shell", "sh", "-c",
                         "uiautomator dump /sdcard/window.xml >/dev/null 2>&1; cat /sdcard/window.xml"],
                        creationflags=creationflags, timeout=4, encoding="utf-8", errors="replace")
                    root = ET.fromstring(xml)
                    for node in root.iter("node"):
                        labels = " ".join(node.attrib.get(key, "") for key in ("text", "content-desc", "resource-id")).lower()
                        compact = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", labels)
                        if any(term in compact for term in (
                            "clearall", "closeall", "dismissall", "\u6e05\u9664\u5168\u90e8", "\u5168\u90e8\u6e05\u9664", "\u5173\u95ed\u5168\u90e8", "\u5168\u90e8\u5173\u95ed", "\u6e05\u7406\u5168\u90e8", "\u5168\u90e8\u6e05\u7406")):
                            bounds = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
                            if bounds:
                                x1, y1, x2, y2 = map(int, bounds.groups())
                                clear_bounds = ((x1 + x2) // 2, (y1 + y2) // 2)
                                break
                    if clear_bounds:
                        break
                except (subprocess.SubprocessError, ET.ParseError, OSError):
                    continue
                if not clear_bounds and attempt == 0:
                    time.sleep(0.2)

            # Coordinate fallback for launchers that expose no clear-all label.
            if clear_bounds:
                target_x, target_y = clear_bounds
            else:
                try:
                    out = subprocess.check_output([ADB_PATH, "-s", did, "shell", "wm", "size"],
                                                 creationflags=creationflags, timeout=5, encoding="utf-8")
                    matches = re.findall(r"(\d+)x(\d+)", out)
                    w, h = map(int, matches[-1]) if matches else (1080, 2400)
                except Exception:
                    w, h = 1080, 2400
                target_x, target_y = int(w * 0.5), int(h * 0.87)
            subprocess.run([ADB_PATH, "-s", did, "shell", "input", "tap", str(target_x), str(target_y)],
                           creationflags=creationflags, timeout=5, check=True)
            return True

        def on_done(res=None):
            if callback:
                callback()

        worker = CommandWorker(logic, device_id)
        worker.finished.connect(on_done)
        worker.error.connect(lambda err: (self._handle_error(err), on_done()))
        worker.start()
        if not hasattr(self, 'bg_workers'):
            self.bg_workers = []
        self.bg_workers.append(worker)
        worker.finished.connect(lambda: self.bg_workers.remove(worker) if worker in self.bg_workers else None)

    def _run_adb_async(self, func, *args, success_callback=None):
        # Run ADB operations in a background worker.
        worker = CommandWorker(func, *args)
        if success_callback:
            worker.finished.connect(success_callback)
        worker.error.connect(self._handle_error)
        worker.start()
        # 淇濇寔寮曠敤闃叉琚?GC
        if not hasattr(self, 'bg_workers'): self.bg_workers = []
        self.bg_workers.append(worker)
        worker.finished.connect(lambda: self.bg_workers.remove(worker) if worker in self.bg_workers else None)

    def connect_wifi(self, device_id):
        def logic(did):
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            ip_output = subprocess.check_output([ADB_PATH, "-s", did, "shell", "ip", "addr", "show"], encoding='utf-8', creationflags=creationflags, timeout=5)
            finds = re.findall(r'inet\s+(\d+\.\d+\.\d+\.\d+)', ip_output)
            device_ip = None
            # 浼樺厛瀵绘壘 192.168. 寮€澶寸殑灞€鍩熺綉 IP
            for ip in finds:
                if ip.startswith("192.168."):
                    device_ip = ip
                    break
            # 濡傛灉娌℃壘鍒?192.168锛屽垯鍙栫涓€涓潪 127.0.0.1 鐨?IP
            if not device_ip:
                device_ip = next((ip for ip in finds if not ip.startswith("127.")), None)
            
            if not device_ip: raise Exception("鏃犳硶鑾峰彇璁惧 IP 鍦板潃")
            
            subprocess.run([ADB_PATH, "-s", did, "tcpip", "5555"], creationflags=creationflags, timeout=5)
            subprocess.run([ADB_PATH, "connect", f"{device_ip}:5555"], creationflags=creationflags, timeout=5)
            return device_ip

        def on_success(ip):
            name = DEVICE_MAP.get(device_id)
            if name:
                IP_NAME_CACHE[ip] = name
                IP_NAME_CACHE[f"{ip}:5555"] = name
            self.refresh_devices()

        self._run_adb_async(logic, device_id, success_callback=on_success)

    def disconnect_wifi(self, ip_port):
        def logic(p):
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            subprocess.run([ADB_PATH, "disconnect", p], creationflags=creationflags, timeout=5)
        
        self._run_adb_async(logic, ip_port, success_callback=self.refresh_devices)

    def kill_server(self):
        def logic():
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            # 寮哄埗娓呯悊锛氬厛灏濊瘯鏍囧噯 kill锛屽啀灏濊瘯寮哄埗 taskkill
            subprocess.run([ADB_PATH, "kill-server"], creationflags=creationflags, timeout=10, capture_output=True)
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/IM", "adb.exe", "/T"], creationflags=creationflags, capture_output=True)
            
            time.sleep(1.0)
            subprocess.run([ADB_PATH, "start-server"], creationflags=creationflags, timeout=15, capture_output=True)
            time.sleep(1.5)
        
        self.timer.stop()
        self.btn_kill.setEnabled(False)
        self._run_adb_async(logic, success_callback=lambda: (self.refresh_devices(), self.timer.start(3000), self.btn_kill.setEnabled(True)))

    def closeEvent(self, event):
        if getattr(self, '_allow_quit', False):
            self._stop_background_work()
            event.accept()
            return
        event.ignore()
        self.hide()
        if hasattr(self, 'tray_icon'):
            self.tray_icon.showMessage('兔司令', '程序已缩小到系统托盘。', QSystemTrayIcon.MessageIcon.Information, 1800)

    def _stop_background_work(self):
        self.timer.stop()
        for timer_name in ('call_monitor_timer', 'call_blink_timer', 'metrics_timer', 'notification_timer', 'notification_blink_timer'):
            timer = getattr(self, timer_name, None)
            if timer:
                timer.stop()
        for worker in getattr(self, 'bg_workers', []):
            if worker.isRunning():
                worker.terminate()
                worker.wait()

    def quit_application(self):
        self._allow_quit = True
        if hasattr(self, 'tray_icon'):
            self.tray_icon.hide()
        self.close()
        QApplication.quit()

    def show_from_tray(self, reason=None):
        self.activate_window()

if __name__ == "__main__":
    try:
        validate_bundled_tools()
    except FileNotFoundError as exc:
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "缺少 scrcpy/ADB 文件", str(exc))
        sys.exit(1)
    # Windows 浠诲姟鏍忓浘鏍囦慨澶嶏細璁剧疆 AppUserModelID
    try:
        myappid = 'rabbitcommander.phonecontrol.v21'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except:
        pass
        
    app = QApplication(sys.argv)
    
    # Use a per-user Windows mutex so source and packaged launches share one instance.
    server_name = "RabbitCommander_" + hashlib.sha256(
        os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__).lower().encode('utf-8')
    ).hexdigest()[:20]
    instance_mutex = None
    if sys.platform == 'win32':
        mutex_name = 'Local\\' + server_name
        instance_mutex = ctypes.windll.kernel32.CreateMutexW(None, True, mutex_name)
        ERROR_ALREADY_EXISTS = 183
        if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            socket = QLocalSocket()
            socket.connectToServer(server_name)
            if socket.waitForConnected(2000):
                socket.write(b"WAKE_UP")
                socket.waitForBytesWritten(2000)
            sys.exit(0)

    server = QLocalServer()
    if not server.listen(server_name):
        # A stale local endpoint can remain after a forced exit; remove it and retry.
        QLocalServer.removeServer(server_name)
        if not server.listen(server_name):
            if instance_mutex:
                ctypes.windll.kernel32.ReleaseMutex(instance_mutex)
                ctypes.windll.kernel32.CloseHandle(instance_mutex)
            sys.exit(1)
    
    # 璁剧疆鍏ㄥ眬搴旂敤绋嬪簭鍥炬爣
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "111.ico")
    if not os.path.exists(icon_path):
        icon_path = resource_path("111.ico")
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
        app.setWindowIcon(app_icon)
        
    app.setFont(QFont("Microsoft YaHei UI", 10))
    window = PhoneControlApp()
    window.setWindowIcon(app_icon if 'app_icon' in locals() else QIcon())
    tray_icon = QSystemTrayIcon(app_icon if 'app_icon' in locals() else QIcon(), window)
    tray_menu = QMenu()
    show_action = tray_menu.addAction('\u6253\u5f00\u4e3b\u7a97\u53e3')
    show_action.triggered.connect(window.show_from_tray)
    tray_menu.addSeparator()
    quit_action = tray_menu.addAction('\u5b8c\u5168\u9000\u51fa')
    quit_action.triggered.connect(window.quit_application)
    tray_icon.setContextMenu(tray_menu)
    tray_icon.activated.connect(lambda reason: window.show_from_tray()
                                if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray_icon.show()
    window.tray_icon = tray_icon
    
    # 鐩戝惉鏉ヨ嚜鏂板疄渚嬬殑杩炴帴
    def handle_new_connection():
        new_socket = server.nextPendingConnection()
        new_socket.setParent(window)
        new_socket.readyRead.connect(lambda s=new_socket: handle_wake_message(s))
        new_socket.disconnected.connect(new_socket.deleteLater)

    def handle_wake_message(new_socket):
        msg = new_socket.readAll().data().decode(errors='ignore')
        if msg == "WAKE_UP":
            window.show_from_tray()

    server.newConnection.connect(handle_new_connection)
    
    window.show()
    sys.exit(app.exec())

