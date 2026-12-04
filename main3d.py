"""Wersja 3D: python main3d.py  (opcje: --game pomija menu, --fps pokazuje licznik klatek)."""
import sys

from game3d.view.app3d import run

if __name__ == "__main__":
    run("game" if "--game" in sys.argv else "title")
