@echo off
REM Gera o instalador NutriON-Setup.exe. Rode com duplo clique, em um Windows com internet,
REM com Python 3.11+ instalado (marque "Add python.exe to PATH") e Inno Setup 6 (https://jrsoftware.org/isdl.php).
cd /d "%~dp0.."
python -m venv .build-venv || goto erro
call .build-venv\Scripts\activate.bat
python -m pip install --upgrade pip || goto erro
pip install -r requirements.txt pyinstaller pypdf || goto erro
set PYTHONPATH=src
python -m unittest discover -s tests -t . || goto erro
pyinstaller --noconfirm installer\antropo.spec || goto erro
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (echo Instale o Inno Setup 6 e rode de novo. & goto erro)
%ISCC% installer\antropo.iss || goto erro
echo.
echo Pronto: dist-installer\NutriON-Setup.exe
pause
exit /b 0
:erro
echo.
echo Algo deu errado. Copie a mensagem acima e envie para quem esta ajudando.
pause
exit /b 1
