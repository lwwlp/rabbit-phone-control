<div align="center">
  <img src="assets/screenshots/v2.7-cover.png" alt="兔司令手机设备控制台界面预览" width="588">
  <p><strong>多台手机，一屏掌控</strong><br>通过 USB 或 Wi-Fi 集中查看和管理 Android 设备。</p>
  <p><a href="https://github.com/lwwlp/rabbit-phone-control/releases/tag/v2.84">下载 V2.84 Windows 版</a></p>
</div>

# 兔司令 · 手机设备控制台

当前版本：V2.84

## 功能

- USB / Wi-Fi 设备管理、连接状态与来电提醒。
- 五幅宣传横幅，新增月夜长城主题；设备卡片交替显示连接方式与 Android 版本。
- 一键 NAS 在线升级，更新助手随包分发，并保留旧快捷方式入口、设置和通知历史。
- 双列设备卡片及主题协调的卡片分隔线。
- 手动维护设备别名，支持 JSON 导入和导出。
- 三套玻璃主题；主题和别名写入程序目录的 `config.json`。
- 在线升级入口：从配置的 NAS 版本仓库检查、下载并校验版本包，升级时保留 JSON 配置和通知历史，并在失败时回滚。

## 配置格式

本地源码版、GitHub 版和打包版使用同一套 JSON schema。`config.default.json` 是不含个人设备信息的通用模板；运行版的 `config.json` 放在程序文件夹内。程序不将这些设置写入 Windows 用户配置目录或注册表。个人配置请用应用内 JSON 导入/导出；不要把含私人设备别名的 `config.json` 提交到仓库。

```json
{
  "schema_version": 1,
  "SCRCPY_PATH": "scrcpy/scrcpy.exe",
  "ADB_PATH": "scrcpy/adb.exe",
  "ADB_TIMEOUT": 5,
  "DEVICE_MAP": {},
  "GLASS_STYLE": "liquid"
}
```

## 运行源码

```powershell
python -m pip install -r requirements.txt
python main_pyqt6.py
```

## 打包

```powershell
python -m PyInstaller --noconfirm "手机控制专家2.84.spec"
Copy-Item config.default.json dist\手机控制专家2.84\config.json
```

将 `dist/手机控制专家2.84/` 整个目录一起分发，不要只复制 exe。随包的 scrcpy、ADB、DLL 和资源位于 `_internal` 目录中。

更多细节见 [使用说明](使用说明.md)、[更新记录](更新文档.md) 和 [未来展望](未来展望.md)。
