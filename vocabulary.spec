# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ["launcher.py"],
    datas=[("templates", "templates")],
    hiddenimports=[
        "main",
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "pyttsx3.drivers.sapi5",
    ],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="VocabularyServer",
    console=True,
)
