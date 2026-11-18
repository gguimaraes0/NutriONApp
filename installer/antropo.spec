# PyInstaller: gera a pasta dist/Antropo com o programa e tudo que ele precisa (Python, PySide6, reportlab).
# Uso (na raiz do projeto):  pyinstaller --noconfirm installer/antropo.spec
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("antropo") + collect_submodules("reportlab.pdfbase") + ["reportlab.graphics.barcode"]

a = Analysis(["../run_antropo.py"], pathex=["../src"], hiddenimports=hidden,
             excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
                       "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "pypdf", "unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Antropo", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Antropo")
