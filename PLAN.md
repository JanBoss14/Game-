# PLAN.md

Gra: 2D psychological horror (side-scroller), Python + pygame-ce, 24 h, trzy osoby. Bohater budzi się w pustym postsowieckim bloku, zimą, i szuka siostry. Radio twierdzi, że wszyscy się ewakuowali, i powtarza: „nie otwieraj drzwi nr 7”. Docelowo ok. 10 minut grania lub więcej.

Temat „Czy na pewno jestem tu sam?” realizujemy mechaniką nieufności do własnych zmysłów: kroki za graczem, przesunięte przedmioty, odbicie w lustrze bez gracza, radio, które kłamie, oraz zgaszona latarka, która pokazuje to, czego w świetle nie ma.

## Role
- **A: mechaniki** (`game/engine/`, `game/mechanics/`): pętla gry, gracz, latarka, postać, kryjówki, zagadki, zdarzenia niepokoju, audio.
- **B: świat i treść** (`game/world/`, `game/ui/`, `data/`): pokoje, przedmioty, notatki, dialogi, UI, zakończenia, teksty PL i RU.
- **C: grafika i dźwięk** (`assets/`, `tools/`): generowanie w ChatGPT wg `ASSETS.md`, obróbka, dźwięki. Bez kodu gry.

Kontrakt A↔B (ustalany w etapie 0, potem zmiany tylko osobnym PR): `GameState` (flagi, ekwipunek, zebrane notatki, bateria, licznik niepokoju, bieżący pokój), `EventBus` (np. `emit("note_picked", id=...)`) i schematy JSON.

## Struktura
```
main.py
game/engine/     A  app.py scene.py input.py assets.py audio.py events.py config.py textfx.py
game/mechanics/  A  player.py flashlight.py entity.py hiding.py unease.py puzzles.py
game/world/      B  loader.py room.py interactables.py inventory.py notes.py dialogue.py endings.py
game/ui/         B  hud.py notebook.py dialogue_box.py translation.py
data/            B  rooms/*.json items.json notes.json texts_pl.json graffiti.json puzzles.json endings.json unease_events.json
assets/          C  images/ sprites/ ui/ audio/ fonts/
tools/           C  prep_assets.py
```

## Sterowanie (do potwierdzenia)
A/D lub strzałki: ruch. E: interakcja. F: latarka. Q: ukrycie się. Tab: notatnik. Esc: wyjście.

## Lokacje
mieszkanie → klatka schodowa → mieszkanie sąsiadki (z łazienką) / pralnia → piwnica → pokój za drzwiami nr 7. Dokładny graf ustala B w etapie 2.

## Etapy
Po każdym etapie `python main.py` musi działać. Najpierw grywalna całość na prostokątach (etapy 0–9), potem dopieszczanie (10–15).

| # | Etap | A | B | Test po etapie |
|---|---|---|---|---|
| 0 | Szkielet (razem, ok. 1 h) | pętla, skalowanie 480x270 → x4, input, `assets.py` z placeholderem, `GameState`, `EventBus` | schematy JSON, jeden pokój w JSON, loader | okno, prostokąt na tle, Esc wychodzi |
| 1 | Ruch | gracz, kolizje ze ścianami, kamera przewijana | pokój o szerokości 960 z JSON | chód lewo/prawo, kamera, nie da się wyjść poza pokój |
| 2 | Pokoje i przejścia | fade, zmiana scen | 7 pokoi w JSON (prostokąty), drzwi, graf lokacji | przejście przez wszystkie 7 pokoi i z powrotem |
| 3 | Latarka | stożek światła, ciemność, bateria, klawisz F | baterie jako przedmioty | światło działa, bateria spada, brak baterii = ciemno |
| 4 | Interakcje | prompt „E”, mechanizm interakcji | przedmioty, ekwipunek, 10 notatek, notatnik, klucze i zamknięte drzwi | zebranie, przeczytanie, drzwi otwierane kluczem |
| 5 | Radio i dialogi | (opcjonalnie) dźwięk radia | okno dialogowe, teksty radia PL, „nie otwieraj drzwi nr 7” | tekst pojawia się zgodnie z postępem |
| 6 | Zagadki | `puzzles.py`: zamek szyfrowy i bezpieczniki | `puzzles.json`, wskazówki w notatkach i na ścianach | obie do rozwiązania, nie do ominięcia |
| 7 | Postać | `entity.py`: widoczna i groźna tylko przy zgaszonej latarce, patrol, zbliżanie | trasy i pokoje jej występowania | światło = znika, ciemność = zbliża się |
| 8 | Kryjówki | `hiding.py`: szafa/wnęka, Q, postać mija gracza | rozmieszczenie kryjówek w JSON | ukrycie ratuje, wyjście w złym momencie nie |
| 9 | **M1: grywalna całość na prostokątach** | game over, restart | pokój 7, `endings.json`, 2 zakończenia wg liczby notatek | przejście start → koniec obu ścieżek, ok. 10 min |
| 10 | Zdarzenia niepokoju | `unease.py`: kroki za graczem, przesunięty przedmiot, odbicie w lustrze, wyzwalacze wg licznika | `unease_events.json`, lustro w łazience | zdarzenia nie są jumpscare'ami i nie spamują |
| 11 | Rosyjskie napisy | `textfx.py`: font z cyrylicą, tłumaczenie po obejrzeniu | `graffiti.json` (ru + pl) | tłumaczenie po obejrzeniu, zapamiętane |
| 12 | Grafika | automatyczna podmiana placeholderów, animacje | korekta hitboxów i pozycji | pliki z `assets/` ładują się, brak pliku = prostokąt |
| 13 | Audio | `audio.py`: kroki, drzwi, latarka, radio, ambient, bicie serca przy cieniu | mapowanie dźwięków w JSON | brak pliku = cisza |
| 14 | Dopieszczanie | balans baterii i postaci, vignette, szum, drżenie | edycja tekstów, balans zagadek | pełne przejście bez błędów |
| 15 | Zamrożenie (ostatnie 2 h) | tylko bugfixy | tylko literówki | dwa testowe przejścia, README |

C pracuje równolegle: grafiki od etapu 0 (gra podmienia je sama), audio od etapu 8.

## Fabuła i zagadki (propozycja do dopracowania przez B)
- Zagadka 1: zamek szyfrowy piwnicy, 4 cyfry. Wskazówki: kalendarz u sąsiadki i napis rosyjski w klatce.
- Zagadka 2: trzy bezpieczniki (łazienka, pralnia, mieszkanie) wkładane w kolejności ze schematu w piwnicy. Dają zasilanie i otwierają przejście do drzwi nr 7.
- Postać: widoczna i groźna tylko przy zgaszonej latarce. Napięcie: bateria jest ograniczona, a ciemność oznacza zagrożenie.
- Zakończenia: co najmniej 6 z 10 notatek = prawda o siostrze, mniej = złe zakończenie.

## Weryfikacja
- Po każdym etapie: `python main.py` i test z tabeli.
- Po M1: pełne przejście obu zakończeń.
- Przed oddaniem: usunąć pliki z `assets/` i sprawdzić, że gra nadal działa na prostokątach.
