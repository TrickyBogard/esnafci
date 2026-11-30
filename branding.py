"""Canonical Esnafci Anadolu mark. Original geometric artwork, no external assets."""
BACKGROUND = "#20252c"
GOLD = "#cba36c"
RADIUS = 27
VIEWBOX = 128
SEAL = ((64,17),(81,35),(93,35),(93,47),(111,64),(93,81),(93,93),(81,93),
        (64,111),(47,93),(35,93),(35,81),(17,64),(35,47),(35,35),(47,35))
LETTER = ((46,45),(84,45),(84,56),(57,56),(57,60),(77,60),(77,71),
          (57,71),(57,76),(84,76),(84,87),(46,87))


def _path(points):
    return "M" + "L".join(str(x) + " " + str(y) for x, y in points) + "Z"


def svg_markup():
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
        f'<rect width="128" height="128" rx="{RADIUS}" fill="{BACKGROUND}"/>'
        f'<path d="{_path(SEAL)}" fill="{GOLD}"/>'
        f'<path d="{_path(LETTER)}" fill="{BACKGROUND}"/>'
        '</svg>\n'
    )
