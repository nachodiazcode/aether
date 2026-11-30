# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['app_entry.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('data/projects', 'data/projects'),
        ('data/media/lofi.mp3', 'data/media'),
        ('data/media/creative-cafe-hq/creative-cafe-hq.webp', 'data/media/creative-cafe-hq'),
        ('data/media/subscribe-cozy/subscribe-cozy-10s.webp', 'data/media/subscribe-cozy'),
    ],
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
    name='Aether',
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
    icon=['Aether.icns'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Aether',
)
app = BUNDLE(
    coll,
    name='Aether.app',
    icon='Aether.icns',
    bundle_identifier='com.nachovinilo.aether',
    info_plist={
        'CFBundleDisplayName': 'Aether',
        'CFBundleName': 'Aether',
        'CFBundleShortVersionString': '1.0.0',
        'CFBundleVersion': '1.0.0',
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '12.0',
        'CFBundleDocumentTypes': [
            {
                'CFBundleTypeName': 'Aether Project',
                'CFBundleTypeExtensions': ['aether'],
                'CFBundleTypeRole': 'Editor',
            }
        ],
    },
)
