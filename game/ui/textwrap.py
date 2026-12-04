from ..engine import assets


def wrap_text(string: str, size: int, width: int) -> list[str]:
    """Zawija tekst do podanej szerokości w pikselach."""
    font = assets.font(size)
    lines: list[str] = []
    for paragraph in string.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if line and font.size(candidate)[0] > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines
