# -*- mode: python ; coding: utf-8 -*-
# QPG Production Build Spec - 2025

import os
import sys

block_cipher = None

# Get the base path for the application
base_path = os.path.abspath('.')

# Collect all necessary files
datas = [
    ('templates', 'templates'),
    ('static', 'static'),
    ('.env', '.'),
]

# Essential hidden imports for production
hiddenimports = [
    # Core Flask
    'flask',
    'werkzeug',
    'jinja2',
    'markupsafe',
    'itsdangerous',
    'click',

    # Environment
    'dotenv',

    # Desktop app
    'webview',

    # Google AI
    'google.generativeai',
    'google.ai.generativelanguage',
    'google.api_core',
    'google.auth',

    # Document processing
    'fitz',
    'docx',
    'openpyxl',

    # Image processing
    'PIL',
    'pytesseract',

    # Data processing
    'pandas',
    'numpy',

    # LaTeX processing
    'pylatexenc',

    # Network
    'requests',

    # Application modules
    'qg_model',
    'qp_model',
    'qbp_model',
    'imagen',
]

a = Analysis(
    ['app.py'],
    pathex=[base_path],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'IPython',
        'jupyter',
        'test',
        'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='QPG',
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
    icon=os.path.join('static', 'app_icon.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='QPG'
)
