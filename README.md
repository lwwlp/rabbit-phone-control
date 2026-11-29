<div align="center">
  <img src="assets/screenshots/v2.7-cover.png" alt="兔司令手机设备控制台 V2.7 主界面" width="588">
  <p><strong>多台手机，一屏掌控</strong><br>通过 USB 或 Wi-Fi 集中查看和管理 Android 设备。</p>
  <p><a href="https://github.com/lwwlp/rabbit-phone-control/releases/latest">下载 Windows 最新版</a></p>
</div>

# 兔司令 · 手机设备控制台

当前版本：V2.7

运行：`python main_pyqt6.py`。依赖安装：`python -m pip install -r requirements.txt`。

界面固定使用黑夜模式。右上角可循环切换三套玻璃样式，选择保存在程序旁的 `appearance.ini`，请将程序放在可写目录。

顶部横幅每 6 秒轮播一张，圆角图框下方的 1–4 页码会高亮当前页。按住鼠标左键向左拖动看下一张，向右拖动看上一张。

横幅下方的统计条显示全部、在线和离线设备数。点击「刷新设备」可手动扫描，扫描期间按钮显示「扫描中…」。在线设备使用暗金色卡片与金色扫光，设备名称在绿色与黄色间渐变。离线设备的名称和连接提示用较暗的灰蓝色显示。
默认以最小尺寸 590 × 720 启动，支持继续放大窗口，设备列表可滚动。
卡通兔司令素材位于 `assets/commander-cartoon.png`，原版素材位于 `assets/commander.png`。
顶部主题横幅使用 `assets/commander-control-v21.png`：兔司令手持控制平板，搭配手机与连接信号元素。旧版花园插画 `assets/commander-garden.png` 与原版 `assets/commander.png` 均保留。

设备控制使用程序目录下随附的 `scrcpy` 官方 Windows 发行包（scrcpy 与 ADB 5.0.1 同包），不需要在目标电脑安装或配置 ADB/scrcpy 环境变量。程序优先定位 `scrcpy\\scrcpy.exe` 与 `scrcpy\\adb.exe`；`config.json` 中仍可填写自定义路径，旧的绝对路径只在随包文件缺失时作为回退。USB 连接时可选 Wi-Fi，再点击“建立无线连接并控制”。“更多工具”提供重启连接服务。

交付时请完整复制 PyInstaller 输出的程序目录，保留目录中的 `scrcpy` 子文件夹及其所有 DLL、`scrcpy-server`、许可证等文件。目录结构示例：

```text
手机控制专家2.7/
  手机控制专家2.7.exe
  config.json
  scrcpy/
    scrcpy.exe
    adb.exe
    scrcpy-server
    *.dll
    LICENSE.txt
```

升级 scrcpy 时，从官方 Windows 发行包整体替换 `scrcpy` 文件夹，确保 `scrcpy.exe` 和 `adb.exe` 来自同一版本；保留包内许可证与版权信息。Android 设备仍需开启并授权 USB 调试；无线连接按现有流程操作。

`previews/day.png` 和 `previews/night.png` 是实际程序使用模拟设备渲染的预览，不代表当前手机连接状态。
`python verify_ui.py` 验证主题、设置保存和按钮分派，不会调用 ADB 或打开投屏。
`main_pyqt6.before-rabbit.bak` 是修改前的主程序备份。

打包使用 onedir 布局，使外部 scrcpy 可执行文件及 DLL 与主程序一起分发。推荐使用 spec：

```powershell
python -m PyInstaller --noconfirm "手机控制专家2.7.spec"
```

也可用命令行打包：

```powershell
python -m PyInstaller --noconfirm --windowed --onedir --name "手机控制专家2.7" --icon="111.ico" --add-data "111.ico;." --add-data "assets;assets" --add-data "config.json;." --add-data "scrcpy;scrcpy" main_pyqt6.py
```

角色素材依据聊天中的参考图生成。真实 USB、无线连接和投屏需在设备接入后验证。
