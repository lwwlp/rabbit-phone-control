<div align="center">
  <img src="assets/screenshots/v2.87-main.png" alt="兔司令 V2.87 主界面预览，使用模拟设备" width="588">
  <p><strong>多台手机，一屏掌控</strong><br>通过 USB 或 Wi-Fi 集中查看和管理 Android 设备。</p>
  <p><a href="https://github.com/lwwlp/rabbit-phone-control/releases/tag/v2.87">下载 V2.87 Windows 版</a></p>
</div>

> **在线升级功能目前处于测试阶段。** 当前版本可从 NAS 检查并安装更新，仍在持续验证不同电脑和安装环境下的升级表现。

# 兔司令 · 手机设备控制台

当前版本：V2.87

## 界面预览

### 主界面

![兔司令 V2.87 主界面预览，使用模拟设备](assets/screenshots/v2.87-main.png)

### 来电提醒

![来电时突出显示的设备卡片与接听、拒绝按钮](assets/screenshots/v2.84-incoming-call.png)

## 功能

- USB / Wi-Fi 设备管理、连接状态与来电提醒。
- 五幅全新深色场景宣传横幅（深海荧光探险、月影竹林、熔岩机械工坊、星灯图书馆、沙海月夜绿洲），设备卡片动态显示连接方式与 Android 版本。
- NAS 在线升级（测试中）：检查、下载并校验安装包；保留本地配置和通知历史。
- 双列设备卡片、主题协调的卡片分隔线和在线状态呼吸效果。
- 设备卡片支持唤醒助手；投屏窗口使用独立图标，支持键盘与剪贴板。
- 手动维护设备别名，支持 JSON 导入和导出。
- 三套玻璃主题；主题和别名保存在程序目录的 `config.json`。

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
python -m PyInstaller --noconfirm "手机控制专家2.87.spec"
Copy-Item config.default.json dist\手机控制专家2.87\config.json
```

将 `dist/手机控制专家2.87/` 整个目录一起分发，不要单独复制 exe。随包的 scrcpy、ADB、DLL 和资源位于 `_internal` 目录中。

更多细节见 [使用说明](使用说明.md)、[更新记录](更新文档.md) 和 [未来展望](未来展望.md)。
