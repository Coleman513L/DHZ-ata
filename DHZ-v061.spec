# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['src/dhz_gui2.py'],
    pathex=['src'],
    binaries=[],
    datas=[],
    hiddenimports=['assemble_random', 'assemble', 'assemble_caption', 'check_prompt', 'rules_loader', 'dhz_i18n', 'tag_sources', 'preset_store', 'dhz_widgets', 'dhz_paths', 'dhz_leaf_zh'],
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
    name='DHZ-ata-v0.61',
    icon='dhz.ico',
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DHZ-ata-v0.61',
)
