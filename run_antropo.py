"""Ponto de entrada usado pelo PyInstaller (o __main__ do pacote usa imports relativos)."""
import sys

from antropo.ui.app import main

if __name__ == "__main__":
    sys.exit(main())
