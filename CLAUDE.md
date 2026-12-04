# CLAUDE.md: zasady projektu

Gra 2D psychological horror (side-scroller), Python 3.11+ i pygame-ce. Temat hackathonu: „Czy na pewno jestem tu sam?”. Plan etapów: `PLAN.md`, assety: `ASSETS.md`.

## Zasady
- Uruchomienie: `python main.py`. Po każdym etapie i każdym merge'u gra musi się uruchamiać.
- Rozdzielczość wewnętrzna 480x270, skalowanie x4 (nearest-neighbor, okno 1920x1080). Wszystkie współrzędne w pikselach logicznych.
- Dane w JSON (`data/`), nie w kodzie: pokoje, teksty, przedmioty, notatki, zagadki, zakończenia, zdarzenia niepokoju.
- Obrazy i dźwięki ładujemy tylko przez `game/engine/assets.py`. Brak pliku w `assets/` = kolorowy prostokąt z etykietą (dźwięk: cisza), nigdy wyjątek. Pliki z `assets/` podmieniają prostokąty automatycznie.
- Python 3.12 w `.venv` (`pip install -r requirements.txt`). Python 3.15 nie ma jeszcze paczek pygame-ce.
- `assets.py` szuka pliku po nazwie w `assets/images`, `sprites`, `ui` i skaluje go, jeśli rozmiar się różni. F5 w grze odświeża grafiki.
- `game/play_scene.py` jest współdzielony przez A i B. Zmiany w nim uzgadniamy na czacie.
- Podział katalogów (nie edytujemy cudzych):
  - A (mechaniki): `game/engine/`, `game/mechanics/`
  - B (świat i treść): `game/world/`, `game/ui/`, `data/`
  - C (grafika i dźwięk): `assets/`, `tools/`
- Moduły komunikują się przez `GameState` i `EventBus`. Zmiana tego kontraktu lub schematów JSON = osobny PR uzgodniony z zespołem.
- Git: gałęzie `a/<temat>`, `b/<temat>`, `c/<temat>`, małe PR do `main`, rebase przed merge. `main` zawsze działa.
- Teksty dla gracza (notatki, dialogi, radio) po polsku. Rosyjskie napisy na ścianach renderujemy fontem z cyrylicą, a polskie tłumaczenie pokazujemy po obejrzeniu napisu.
- Klimat: bez tanich jumpscare'ów. Jumpscare'y tylko „zasłużone” (`data/jumpscares.json`): złapanie, lustro po ciemku, przepięcie bezpieczników; zawsze po działaniu gracza, nigdy losowo. Postać jest widoczna i groźna tylko przy zgaszonej latarce.
- Zakres: tylko to, co jest w `PLAN.md`. Nie dodajemy funkcji spoza zakresu.
