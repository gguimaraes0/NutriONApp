# NutriON

Aplicativo desktop (Windows) para avaliações antropométricas: pacientes, histórico de avaliações, relatório PDF
Anterior × Atual e relatório longitudinal.

## Rodar (Python 3.11+)
    pip install -r requirements.txt
    set PYTHONPATH=src          (PowerShell: $env:PYTHONPATH="src")
    python -m antropo

Os dados ficam em `%APPDATA%\NutriON` (banco `antropo.db` e `settings.json`).

## Testes (não precisam do PySide6)
    python -m unittest discover -s tests -t .

## Instalador para o usuário final (Windows)
O usuário final só recebe o `NutriON-Setup.exe` (instala tudo, inclusive Python e PySide6 embutidos; nada a instalar à mão).
Quem monta o instalador faz **uma** destas opções:
- **GitHub (sem instalar nada):** envie o projeto para um repositório, abra Actions > "Gerar instalador Windows" > Run workflow e baixe o `NutriON-Setup` em Artifacts.
- **Num Windows com Python e Inno Setup 6:** duplo clique em `installer\build_windows.bat`; o resultado fica em `dist-installer\NutriON-Setup.exe`.

Atualizar: gere um novo instalador e rode por cima; os dados em `%APPDATA%\NutriON` são mantidos.

## Estrutura
- `calc/` motor de cálculo (validado contra a planilha original)
- `db/` SQLite · `services.py` histórico e backup · `settings.py` configurações
- `report/` PDFs (principal e longitudinal) · `viewmodels.py` lógica das telas · `ui/` telas PySide6
