$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

.\.venv\Scripts\python.exe -m pytest -v

.\.venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "BoomClickManager" `
    --add-data "data\profiles\boom_tao_phong_su_kien_2.json;data\profiles" `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebEngineQuick `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.QtPdfWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtBluetooth `
    --exclude-module PySide6.QtNfc `
    --exclude-module PySide6.QtPositioning `
    --exclude-module PySide6.QtLocation `
    --exclude-module PySide6.QtSensors `
    --exclude-module PySide6.QtSerialPort `
    --exclude-module PySide6.QtTest `
    main.py

Write-Host "Build completed: $PSScriptRoot\dist\BoomClickManager.exe"
