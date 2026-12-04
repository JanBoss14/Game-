#!/bin/bash
# Uruchamia wersję 3D. Za pierwszym razem instaluje Pythona 3.12 i biblioteki (kilka minut).
cd "$(dirname "$0")" || exit 1

blad() {
    echo
    echo "Coś poszło nie tak. Skopiuj tekst z tego okna i wyślij go Claude."
    read -r -p "Naciśnij Enter, aby zamknąć."
    exit 1
}

PY=""
for c in python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
         /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done

if [ -z "$PY" ]; then
    echo "Brak Pythona 3.12. Pobieram instalator z python.org..."
    PKG="/tmp/python-3.12.10-macos11.pkg"
    curl -fL -o "$PKG" https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg || blad
    echo "Instaluję Pythona 3.12. macOS zapyta o hasło do komputera."
    sudo installer -pkg "$PKG" -target / || blad
    PY=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12
fi

if [ ! -f .venv/.gotowe3d ]; then
    echo "Przygotowuję środowisko gry..."
    "$PY" -m venv .venv || blad
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements3d.txt || blad
    echo ok > .venv/.gotowe3d
fi

echo "Uruchamiam grę..."
.venv/bin/python main3d.py || blad
