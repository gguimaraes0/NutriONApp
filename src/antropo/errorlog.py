"""Registro de erros inesperados em arquivo (para a pessoa conseguir enviar a quem dá suporte)."""
from __future__ import annotations

import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

MAX_BYTES = 512 * 1024


def log_exception(path: Path, exc_type, exc, tb, version: str = "") -> Optional[str]:
    """Acrescenta o erro ao log (que é recortado se passar de ~512 KB). Devolve o texto gravado, ou None se falhar."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    entry = f"=== {datetime.now():%Y-%m-%d %H:%M:%S} (versão {version}) ===\n{text}\n"
    try:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_BYTES:
            path.write_text(path.read_text(encoding="utf-8", errors="replace")[-MAX_BYTES // 2:], encoding="utf-8")
        with path.open("a", encoding="utf-8") as f:
            f.write(entry)
        return entry
    except OSError:
        return None
