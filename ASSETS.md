# ASSETS.md

Wymiary w pikselach logicznych (ekran 480x270, w grze skalowany x4). Do gry trafiają pliki o dokładnie tych nazwach i rozmiarach. Brak pliku = prostokąt zastępczy (dźwięk: cisza), więc można dodawać po jednym.

## Generowanie w ChatGPT
- Rozmiary w ChatGPT muszą mieć obie krawędzie podzielne przez 16 (i proporcje nie szersze niż ok. 3:1). Rozmiary docelowe z tego pliku są tylko dla gry, nie dla generowania. Potem `tools/prep_assets.py` kadruje i zmniejsza metodą nearest. Surowe pliki trzymamy w `assets/_raw/` (nie trafiają do gita).
- **Tła:** generuj 1920x1088, skrypt kadruje do 1920x1080 i zmniejsza 4x do 480x270. Pokój wieloekranowy (960 szer.) to dwa osobne obrazy 1920x1088 sklejone obok siebie. W promptach drugiego ekranu opisz, że lewa krawędź ma pasować do prawej krawędzi pierwszego.
- **Sprite'y postaci i rekwizyty:** generuj pojedynczo (jedna poza = jeden obraz) w 1024x1024 na zielonym tle. Skrypt wycina tło, przycina do zawartości, skaluje do komórki z tabeli i składa klatki w spritesheet. Nie generuj całego arkusza naraz, bo ChatGPT nie utrzyma stałych odstępów.
- **Przedmioty 16x16 i ikony UI:** generuj w 512x512, skrypt zmniejsza.
- **Interfejs (`note_paper`, `dialogue_box`):** 1600x1120 (podzielne przez 16), skrypt skaluje do 260x180 lub 440x60 po przycięciu.
- Wspólny opis stylu w każdym prompcie: „dark pixel art, 2D side view, desaturated winter palette, grimy Soviet panel block apartment, Lone Survivor mood”.
- Przezroczystość: sprite generować na jednolitym zielonym tle, skrypt wycina kolor.
- Postać i gracz: ten sam układ klatek w jednym wierszu (spritesheet), klatki obok siebie, bez odstępów.

## Tła (`assets/images/`)
Szerokość = 480 × liczba ekranów, wysokość 270. Podłoga na wysokości y=220.

| Plik | Wymiar | Ekranów |
|---|---|---|
| `bg_mieszkanie.png` | 960x270 | 2 |
| `bg_klatka.png` | 960x270 | 2 |
| `bg_sasiadka.png` | 960x270 | 2 |
| `bg_lazienka.png` | 480x270 | 1 |
| `bg_pralnia.png` | 960x270 | 2 |
| `bg_piwnica.png` | 960x270 | 2 |
| `bg_pokoj7.png` | 480x270 | 1 |

## Prolog (`assets/images/`)
Ilustracje do prologu filmowego (`data/prologue.json`), dowolny rozmiar 16:9 (gra skaluje do 960x540 i robi najazd kamery):
`prolog_korytarz14.png`, `prolog_korytarz15.png`, `prolog_pokoj_okno.png`, `prolog_pokoj_szafa.png`.
Panorama miasta, bloki i autobus są rysowane w kodzie.

## Jumpscare (`assets/images/`)
`jumpscare_face.png`: twarz Widma z bliska, 2 klatki 120x136 w jednym wierszu (240x136), przezroczyste tło.
Dźwięk: `assets/audio/jumpscare.ogg`.

## Film końcowy (opcjonalne, `data/ending_film.json`)
Film jest z pierwszej osoby: bohater leży w łóżku i patrzy w stronę drzwi swojego pokoju. Działa bez tych plików:
brak tła lub siostry = prostokąt zastępczy z etykietą, brak kołdry = kształt rysowany w kodzie. Styl: „dark pixel art,
first person view, same art style as a grimy Soviet panel block horror game, but this is a cozy, warm, clean family
apartment on a sunny winter morning, golden morning light through the window, soft warm palette, Lone Survivor style”.

| Plik | Wymiar (gra) | Generuj | Opis |
|---|---|---|---|
| `images/fp_pokoj.png` | 480x270 | 1920x1088 | pokój nastolatka widziany z łóżka: na wprost drzwi z wyblakłą naklejką „7” (gra rysuje na nich `prop_door` w x=300, podłoga na y=200), okno ze śniegiem w słońcu, plakaty, półka, kaloryfer ze skarpetkami; u góry kawałek sufitu (kamera zaczyna od sufitu) |
| `images/fp_koldra.png` | 480x80 | 1920x320 | brzeg kołdry na pierwszym planie, u dołu ekranu, przezroczyste tło nad kołdrą |
| `images/fp_siostra.png` | 40x84 (gra powiększa do ok. 128x269) | 1024x1024 na zielonym tle | młodsza siostra, ok. 15–16 lat, ciepły sweter, przodem do patrzącego, trzyma tacę z kubkiem kakao i talerzem kanapek, uśmiech |

Dźwięki filmu (`assets/audio/`, generowane w `tools/gen_audio.py`): `music_ending` (pozytywka, pętla),
`ambient_morning` (ptaki i zegar, pętla), `door_knock`, `cups`.

## Sprite'y postaci (`assets/sprites/`)
| Plik | Komórka | Klatki (w jednym wierszu) | Razem |
|---|---|---|---|
| `player.png` | 32x56 | idle 2, walk 6, hide 1, idle bez latarki 2 | 11 (352x56) |
| `entity.png` (Widmo) | 40x64 | idle 4, walk 6, reach 3 | 13 (520x64) |

## Przedmioty (`assets/sprites/`, 16x16, 1 klatka)
`item_battery.png`, `item_key_cellar.png`, `item_key_7.png`, `item_fuse_a.png`, `item_fuse_b.png`, `item_fuse_c.png`, `item_note.png`, `item_lighter.png`

## Rekwizyty (`assets/sprites/`)
| Plik | Komórka | Klatki |
|---|---|---|
| `prop_door.png` | 32x64 | 2 (zamknięte, otwarte) |
| `prop_door7.png` | 32x64 | 2 (zamknięte, otwarte) |
| `prop_wardrobe.png` (kryjówka) | 40x72 | 2 (zamknięta, ktoś w środku) |
| `prop_mirror.png` | 32x48 | 2 (odbicie gracza, odbicie bez gracza) |
| `prop_radio.png` | 24x16 | 2 (wyłączone, grające) |
| `prop_codelock.png` | 24x32 | 1 |
| `prop_fusebox.png` | 32x40 | 2 (otwarta, zamknięta) |
| `prop_wall.png` (pod graffiti) | 64x32 | 1 |
| `prop_calendar.png` | 16x24 | 1 |

Obiekty interaktywne z `data/rooms/*.json` (pole `sprite`; gdy go nie ma: `item_<przedmiot>` dla podnoszonych, `obj_<id>` dla reszty):

| Plik | Komórka | Klatki | Użycie |
|---|---|---|---|
| `prop_wardrobe.png` | 40x72 | 2 (zamknięta, otwarta / ktoś w środku) | szafy, skrzynie, kryjówki |
| `obj_okno.png` | 32x48 | 1 | okno w mieszkaniu |
| `obj_lozko.png` | 60x30 | 1 | łóżko w pokoju 7 |
| `prop_wall.png`, `prop_calendar.png`, `prop_mirror.png`, `prop_fusebox.png` | jak wyżej | wg tabeli | napis na ścianie, kalendarz, lustro, skrzynka bezpieczników |

Nowy obiekt = nowy wpis w JSON pokoju, a plik graficzny `obj_<id>.png` (rozmiar z pola `size`) podmieni prostokąt automatycznie.

Przesuwany przedmiot (zdarzenie niepokoju) używa tego samego sprite'a co oryginał, tylko w innym miejscu.

## UI (`assets/ui/`)
| Plik | Wymiar | Klatki |
|---|---|---|
| `hud_battery.png` | 24x10 (komórka) | 5 (pusta..pełna) |
| `note_paper.png` | 260x180 | 1 |
| `dialogue_box.png` | 440x60 | 1 |
| `prompt_e.png` | 12x12 | 1 |

Maska światła latarki (stożek, vignette) jest generowana w kodzie i nie wymaga pliku.

## Audio (`assets/audio/`, .ogg)
Lista wszystkich dźwięków i pętli wraz z głośnością: `data/sounds.json` (generator: `tools/gen_audio.py`).
Pętle: `ambient_flat`, `ambient_stairs`, `ambient_clock`, `ambient_drip`, `ambient_cellar`, `ambient_room7`,
`ambient_title`, `ambient_wind`, `heartbeat`, `entity_breath`, `radio_static`. Brak pliku = cisza.

## Fonty (`assets/fonts/`)
Jeden pikselowy font z polskimi znakami i cyrylicą, licencja OFL (np. Pixelify Sans albo Press Start 2P). Plik: `main.ttf`. Wszystkie napisy, także rosyjskie, renderujemy tym fontem.
