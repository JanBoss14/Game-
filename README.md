# Czy na pewno jestem tu sam?

2D psychological horror (side-scroller), Python + pygame-ce. Plan: `PLAN.md`, grafiki: `ASSETS.md`, zasady: `CLAUDE.md`.

## Uruchomienie
Wymagany Python 3.12 (3.15 nie ma jeszcze paczek pygame-ce).

```
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```
W PyCharmie: Settings → Project → Python Interpreter → wskaż `.venv/bin/python`.

Sterowanie: A/D lub strzałki, E interakcja (drzwi), F5 odśwież grafiki, Esc wyjście.

## Grafiki
Wrzuć plik PNG do `assets/images/` (tła `bg_<pokój>.png`) lub `assets/sprites/`, `assets/ui/` o nazwie z `ASSETS.md`. Gra podmienia prostokąty sama (F5 w grze odświeża bez restartu). Obraz o innym rozmiarze jest przeskalowany do właściwego.
