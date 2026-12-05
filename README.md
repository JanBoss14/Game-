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

## Sterowanie
| Klawisz | Akcja |
|---|---|
| A / D, strzałki | ruch |
| Shift | bieg (głośniej) |
| F | latarka |
| R | wymiana baterii |
| E | interakcja (drzwi, przedmioty, notatki) |
| Q | ukryj się / wyjdź z kryjówki |
| Tab / N | notatnik (notatki i kieszenie) |
| cyfry, Enter | zamek szyfrowy i skrzynka bezpieczników |
| F11 | pełny ekran |
| F5 | odśwież grafiki |
| Esc | pauza |

## Prolog filmowy (wersja 2D)
Po wybraniu „Nowa gra” leci około 1,5-minutowy prolog: zimowe miasto przy elektrociepłowni gaśnie w jednej chwili, w dwóch
blokach gasną świece, ostatni autobus ewakuacyjny staje w ciemności, a w korytarzach bloku 12 zostajesz tylko ty.
E przewija do następnego ujęcia, Esc pomija. Ujęcia, napisy i dźwięki są w `data/prologue.json`, kod w
`game/prologue_scene.py`, obrazy korytarzy i mieszkań w `assets/images/prolog_*.png`. Ten sam film jako plik MP4:
```
python tools/render_prologue.py prolog.mp4             # 1920x1080 (wymaga ffmpeg)
python tools/render_prologue.py prolog.mp4 --scale 2   # 960x540, mniejszy plik
```

## Film końcowy (wersja 2D)
Po prawdziwym zakończeniu (co najmniej 6 notatek, łóżko za drzwiami nr 7) leci krótki film z oczu bohatera: w ciemności
ostatnie myśli ze snu, potem powieki się otwierają, obraz wyostrza się w ciepłym porannym świetle, ktoś puka i siostra
wchodzi do pokoju ze śniadaniem. Na koniec napisy i ekran tytułowy. Złe zakończenie zostaje bez zmian.
Enter/Spacja dopisuje linię albo przechodzi dalej, przytrzymanie Esc przez 1 s pomija film (w napisach: wraca do menu).
Ujęcia, teksty, dźwięki i zdarzenia są w `data/ending_film.json`, odtwarzacz w `game/ending_film_scene.py`.
Podgląd bez przechodzenia gry:
```
python main.py --film
```
Film działa bez nowych grafik (brakujące obrazy to prostokąty zastępcze); lista grafik do wygenerowania jest w `ASSETS.md`.

## Jumpscare'y
Trzy „zasłużone” momenty, w 2D i 3D, zawsze po działaniu gracza i w ciemności: złapanie przez Widmo (twarz rzuca się
na ekran przed planszą złapania), spojrzenie w lustro przy zgaszonej latarce (raz na grę) i przepięcie przy złej
kolejności bezpieczników (raz na grę). Ustawienia w `data/jumpscares.json`, twarz w `assets/images/jumpscare_face.png`,
krzyk w `assets/audio/jumpscare.ogg`.
Wszystkie trzy nagrane z gry do jednego pliku wideo: `python tools/render_jumpscares.py jumpscare.mp4` (wymaga ffmpeg).

## Wersja 3D (eksperymentalna)
Ta sama historia w pierwszej osobie, w stylu low-poly PS1 (Ursina/Panda3D). Pakiet `game3d/`, dane `data/rooms3d/`
i `data/unease3d.json`; teksty, notatki, zagadki, dźwięki i font są wspólne z wersją 2D, która zostaje bez zmian.
Najprościej: dwuklik w `Graj3D-Windows.bat` (Windows) albo `Graj3D-macOS.command` (macOS, za pierwszym razem
prawy przycisk → Otwórz). Skrypt sam instaluje Pythona 3.12 (jeśli go brakuje) i biblioteki, a potem włącza grę.
Ręcznie:
```
.venv/bin/pip install -r requirements3d.txt
.venv/bin/python main3d.py          # ekran tytułowy
.venv/bin/python main3d.py --game   # od razu gra
```
| Klawisz | Akcja |
|---|---|
| W/S/A/D, strzałki | ruch |
| mysz | rozglądanie się |
| Shift | bieg |
| F | latarka |
| R | wymiana baterii |
| E / lewy przycisk | interakcja |
| Q | ukryj się / wyjdź z kryjówki |
| Tab / N | notatnik |
| cyfry, Enter | zamek szyfrowy i skrzynka bezpieczników |
| F11 | pełny ekran |
| Esc | pauza |

Tekstury 3D są generowane w locie. Plik `assets/textures3d/<nazwa>.png` (np. `wall_flat.png`) podmienia wygenerowaną teksturę.

## O grze
Zima, trzeci dzień blackoutu w bloku numer 12. Radio twierdzi, że wszystkich ewakuowano. Twoja siostra Kasia
wyszła w nocy sprawdzić, kto chodzi po klatce, i nie wróciła. W ciemności coś chodzi za tobą. Widać to tylko przy zgaszonej latarce, a światło je rozwiewa i zjada baterię. Siedem pomieszczeń,
dziesięć notatek, rosyjskie napisy na ścianach (tłumaczenie po obejrzeniu), zamek szyfrowy, skrzynka
bezpieczników i dwa zakończenia: dobre od sześciu zebranych notatek, złe poniżej. Gra zapisuje punkt kontrolny
przy wejściu do pokoju i przy każdym znalezisku. Po złapaniu wracasz do ostatniego punktu.

## Assety
Grafiki i dźwięki w repozytorium są wygenerowane proceduralnie przez skrypty z `tools/`:
```
python tools/gen_assets.py          # tła, sprite'y, UI (assets/images, sprites, ui)
python tools/gen_assets.py --keep   # bez nadpisywania istniejących plików
python tools/gen_audio.py           # efekty i pętle .ogg (wymaga numpy i ffmpeg)
```
Font: Pixelify Sans (licencja OFL, `assets/fonts/OFL.txt`) z dorysowanymi glifami (szczegóły w `assets/fonts/README.md`).

## Testy
```
pip install pytest fonttools
python -m pytest tests -q
python tests/bot.py      # bot przechodzi grę obiema ścieżkami i wypisuje statystyki
python tests/bot3d.py    # to samo w wersji 3D (sama logika, bez okna)
```
Testy sprawdzają spójność danych JSON, glify fontu, obecność assetów oraz pełne przejście do obu zakończeń,
złapanie i powrót do punktu kontrolnego, ukrywanie się, rozwiewanie Widma światłem i grę bez żadnych assetów.

## Grafiki
Wrzuć plik PNG do `assets/images/` (tła `bg_<pokój>.png`) lub `assets/sprites/`, `assets/ui/` o nazwie z `ASSETS.md`. Gra podmienia prostokąty sama (F5 w grze odświeża bez restartu). Obraz o innym rozmiarze jest przeskalowany do właściwego.
