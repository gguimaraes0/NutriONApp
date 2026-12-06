# PyInstaller: gera a pasta dist/NutriHR com o programa e tudo que ele precisa (Python, PySide6, reportlab).
# Uso (na raiz do projeto):  pyinstaller --noconfirm installer/antropo.spec
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))     # SPECPATH = pasta deste arquivo
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)                                   # para collect_submodules enxergar o pacote

hidden = collect_submodules("antropo") + collect_submodules("reportlab.pdfbase") + ["reportlab.graphics.barcode"]

a = Analysis([os.path.join(ROOT, "run_antropo.py")], pathex=[SRC], hiddenimports=hidden,
             datas=[(os.path.join(SRC, "antropo", "ui", "assets"), "antropo/ui/assets")],
             excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
                       "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "pypdf", "unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NutriHR", console=False, icon=os.path.join(ROOT, "installer", "nutrihr.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="NutriHR")
