"""Configurações do usuário (cor do tema, pasta dos relatórios, etc.) guardadas em JSON.

Fica em %APPDATA%\\NutriHR no Windows (ou ~/.config/nutrihr em outros sistemas).
A variável de ambiente ANTROPO_HOME muda o local (útil para testes).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Dict, Optional

from .calc import DEFAULT_EQUATION

# Paletas prontas. "caramelo" é a do protótipo; "petroleo" foi a primeira versão.
PALETTES: Dict[str, Dict[str, str]] = {
    "caramelo": {"label": "Caramelo", "sidebar": "#2B1D16", "sidebar_active": "#4A3226", "accent": "#8A4B24",
                 "accent_soft": "#F3E8DD", "background": "#F6F1EB", "border": "#E6DBCF", "text": "#2A1D16",
                 "muted": "#6B5B50", "previous": "#D2B79F"},
    "petroleo": {"label": "Verde-petróleo", "sidebar": "#0F2B28", "sidebar_active": "#17403B", "accent": "#0F766E",
                 "accent_soft": "#E8F3F1", "background": "#F3F6F5", "border": "#DDE5E3", "text": "#12211F",
                 "muted": "#5B6B68", "previous": "#A9BDBA"},
    "grafite": {"label": "Grafite e azul", "sidebar": "#1F2530", "sidebar_active": "#323B4B", "accent": "#2F5D9B",
                "accent_soft": "#E6EEF8", "background": "#F4F6F9", "border": "#DCE2EA", "text": "#1B2330",
                "muted": "#5A6577", "previous": "#B3C2D6"},
}
DEFAULT_THEME = "caramelo"
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def app_dir() -> Path:
    home = os.environ.get("ANTROPO_HOME")
    if home:
        return Path(home)
    if os.name == "nt":
        base, new, old = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")), "NutriHR", "Antropo"
    else:
        base, new, old = Path.home() / ".config", "nutrihr", "antropo"
    return base / old if (base / old).is_dir() and not (base / new).exists() else base / new     # mantém dados antigos


@dataclass
class Settings:
    theme: str = DEFAULT_THEME
    custom_accent: str = ""               # "#RRGGBB"; se preenchido, substitui a cor de destaque da paleta
    reports_dir: str = ""                 # vazio = pasta "Relatórios" dentro dos Documentos
    backup_dir: str = ""                  # vazio = pasta "Backups" dentro de app_dir
    report_language: str = "pt"
    default_equation: str = DEFAULT_EQUATION
    default_target_fat_pct: float = 20.0
    professional_name: str = ""           # aparecem no rodapé do relatório
    professional_registry: str = ""
    professional_contact: str = ""
    logo_path: str = ""
    dark_mode: bool = False
    font_size: int = 13                   # tamanho base da letra nas telas (px)
    report_summary_page: bool = True      # página 2 do relatório: resumo em texto + Inicial × Anterior × Atual
    prefill_stable: bool = True           # nova avaliação já vem com estatura, envergadura e diâmetros da anterior
    auto_backup: bool = True              # copia o banco ao fechar o programa
    backup_keep: int = 10                 # quantas cópias automáticas manter

    # ---- validação ---------------------------------------------------------
    def validate(self) -> None:
        if self.theme not in PALETTES:
            raise ValueError(f"Tema desconhecido: {self.theme}")
        if self.custom_accent and not _HEX.match(self.custom_accent):
            raise ValueError("Cor personalizada deve estar no formato #RRGGBB")
        if self.report_language not in ("pt", "en", "es"):
            raise ValueError("Idioma do relatório inválido")
        if not isinstance(self.font_size, int) or isinstance(self.font_size, bool) or not 10 <= self.font_size <= 24:
            raise ValueError("Tamanho da letra deve estar entre 10 e 24")
        if not isinstance(self.backup_keep, int) or isinstance(self.backup_keep, bool) or not 1 <= self.backup_keep <= 100:
            raise ValueError("Quantidade de backups deve estar entre 1 e 100")
        if not 0 < self.default_target_fat_pct < 100:
            raise ValueError("% de gordura alvo deve estar entre 0 e 100")

    # ---- caminhos ----------------------------------------------------------
    def resolved_reports_dir(self) -> Path:
        return Path(self.reports_dir) if self.reports_dir else Path.home() / "Documents" / "NutriHR" / "Relatórios"

    def resolved_backup_dir(self) -> Path:
        return Path(self.backup_dir) if self.backup_dir else app_dir() / "Backups"

    # ---- tema --------------------------------------------------------------
    def ui_colors(self) -> Dict[str, str]:
        """Cores das telas (aceita modo escuro). O PDF usa sempre `colors()`, que é claro."""
        c = self.colors()
        c["surface"] = "#FFFFFF"
        c["accent_text"] = c["accent"]
        if self.dark_mode:
            c.update(DARK_OVERRIDES.get(self.theme, DARK_OVERRIDES[DEFAULT_THEME]))
            c["accent_text"] = _lighten(c["accent"], 0.45)
        return c

    def colors(self) -> Dict[str, str]:
        c = dict(PALETTES[self.theme])
        if self.custom_accent:
            c["accent"] = self.custom_accent
        return c


# Modo escuro de cada paleta (o fundo escuro acompanha o tom da paleta escolhida)
DARK_OVERRIDES = {
    "caramelo": {"background": "#1C1612", "surface": "#2A211B", "border": "#43362B", "text": "#F1E7DD",
                 "muted": "#B5A494", "accent_soft": "#3B2B20", "sidebar": "#120D0A", "sidebar_active": "#33251C",
                 "previous": "#6B5545"},
    "petroleo": {"background": "#0F1918", "surface": "#172523", "border": "#2A403D", "text": "#E6F1EF",
                 "muted": "#9DB3AF", "accent_soft": "#1D3532", "sidebar": "#0A1312", "sidebar_active": "#17403B",
                 "previous": "#4E6B67"},
    "grafite": {"background": "#141922", "surface": "#1D2431", "border": "#333D4D", "text": "#E8EDF5",
                "muted": "#A3AEC0", "accent_soft": "#25324A", "sidebar": "#0D1118", "sidebar_active": "#2A3446",
                "previous": "#52627A"},
}


def _lighten(hex_color: str, amount: float) -> str:
    """Mistura a cor com branco (amount 0..1)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02X}{:02X}{:02X}".format(*(round(v + (255 - v) * amount) for v in (r, g, b)))


def settings_path() -> Path:
    return app_dir() / "settings.json"


def load(path: Optional[Path] = None) -> Settings:
    """Lê as configurações; arquivo ausente ou corrompido volta ao padrão (sem travar o programa).
    Chaves desconhecidas são ignoradas e valores inválidos são trocados pelo padrão."""
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    known = {f.name for f in fields(Settings)}
    s = Settings(**{k: v for k, v in data.items() if k in known})
    try:
        s.validate()
    except ValueError:
        defaults = Settings()
        for f in fields(Settings):  # mantém o que for válido, troca só o campo ruim
            trial = Settings(**{**asdict(defaults), f.name: getattr(s, f.name)})
            try:
                trial.validate()
            except ValueError:
                setattr(s, f.name, getattr(defaults, f.name))
    return s


def save(settings: Settings, path: Optional[Path] = None) -> None:
    settings.validate()
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")           # grava num arquivo temporário e troca, para nunca deixar JSON pela metade
    tmp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
