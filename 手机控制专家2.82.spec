# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main_pyqt6.py'],
    pathex=[],
    binaries=[],
    datas=[('111.ico', '.'), ('assets', 'assets'), ('config.default.json', '.'), ('update_helper.ps1', '.'), ('scrcpy', 'scrcpy')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='手机控制专家2.82',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['111.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='手机控制专家2.82',
)
