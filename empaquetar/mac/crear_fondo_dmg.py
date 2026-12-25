"""Dibuja el fondo de la ventana del .dmg de Mac, con el diseño del programa y casi sin texto: la carpeta, lo que va a
quedar adentro y un puntero que hace doble clic.

Genera fondo.png (660x400) y fondo@2x.png (1320x800) junto a este archivo. Las imágenes se guardan en el
repositorio; la Mac solo las une en fondo.tiff con tiffutil. El ícono «Instalar Comprobantes» queda centrado en
(330, 200) (dmg_ajustes.py) y Finder escribe su nombre unos 84 px más abajo, sobre la píldora."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
K = 2                                   # tamaño «@2x»
S = 2                                   # y se dibuja al doble de ese, para que los bordes queden suaves
Z = K * S
W, H = 660, 400
BODA, XV, MANGO, TINTA, MENTA = "#0B7A63", "#C81F66", "#FFC93D", "#1B2140", "#A6DDCF"


def fuente(nombre, tam):
    return ImageFont.truetype(str(RAIZ / "recursos" / "fuentes" / nombre), round(tam * Z))


def caja(d, x, y, w, h, r, color):
    d.rounded_rectangle((x * Z, y * Z, (x + w) * Z, (y + h) * Z), radius=r * Z, fill=color)


def girada(im, pieza, x, y, grados):
    """Pega una pieza centrada en (x, y), girada."""
    p = pieza.rotate(-grados, expand=True, resample=Image.BICUBIC)
    im.alpha_composite(p, (round(x * Z - p.width / 2), round(y * Z - p.height / 2)))


def dia(numero, color):
    im = Image.new("RGBA", (84 * Z, 112 * Z), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    caja(d, 0, 0, 84, 112, 16, color)
    d.text((42 * Z, 42 * Z), str(numero), font=fuente("ClashDisplay-Variable.ttf", 44), fill="white", anchor="mm")
    caja(d, 14, 88, 56, 8, 4, "#D9628F")
    caja(d, 14, 88, 32, 8, 4, MANGO)
    return im


def comprobante():
    im = Image.new("RGBA", (92 * Z, 128 * Z), (0, 0, 0, 0))
    caja(ImageDraw.Draw(im), 0, 0, 92, 128, 6, "white")
    foto = Image.open(RAIZ / "empaquetar" / "windows" / "comprobante.jpg").convert("RGBA")
    im.paste(foto.resize((86 * Z, 122 * Z), Image.LANCZOS), (3 * Z, 3 * Z))
    return im


def copias():
    im = Image.new("RGBA", (96 * Z, 120 * Z), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    caja(d, 14, 0, 80, 108, 9, MANGO)
    caja(d, 2, 10, 80, 108, 9, "white")
    for j in range(4):
        caja(d, 15, 27 + j * 19, 34 if j == 0 else 54, 10 if j == 0 else 7, 3.5, TINTA if j == 0 else "#D6D9E3")
    return im


def fondo():
    im = Image.new("RGBA", (W * Z, H * Z), BODA)
    d = ImageDraw.Draw(im)
    # la carpeta: atrás, lo que asoma y la tapa
    caja(d, 178, 70, 126, 80, 20, MENTA)
    caja(d, 178, 94, 304, 226, 22, MENTA)
    girada(im, dia(18, XV), 240, 92, -9)
    girada(im, comprobante(), 326, 82, 4)
    girada(im, copias(), 412, 96, 12)
    sombra = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).ellipse((176 * Z, 312 * Z, 484 * Z, 336 * Z), fill=(27, 33, 64, 70))
    im.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(3 * Z)))
    d = ImageDraw.Draw(im)
    a, b, y0, y1, r = 152, 165, 126, 324, 22             # tapa: medio ancho abajo y arriba, y de dónde a dónde
    tapa = Image.new("L", im.size, 0)
    t = ImageDraw.Draw(tapa)
    t.polygon([((330 - b) * Z, y0 * Z), ((330 + b) * Z, y0 * Z), ((330 + a) * Z, y1 * Z), ((330 - a) * Z, y1 * Z)], fill=255)
    tapa = tapa.filter(ImageFilter.GaussianBlur(r * Z / 2.2)).point(lambda v: 255 if v > 127 else 0)
    tapa = tapa.filter(ImageFilter.GaussianBlur(S * 0.7))
    im.paste(Image.new("RGBA", im.size, "white"), (0, 0), tapa)
    d = ImageDraw.Draw(im)
    # píldora debajo del nombre del ícono (Finder lo escribe en negro o en blanco según el modo: se leen los dos)
    caja(d, 226, 268, 208, 30, 15, XV)
    # el puntero, con las ondas de dos clics
    for radio, alfa in ((30, 60), (19, 110)):
        onda = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(onda).ellipse(((396 - radio) * Z, (232 - radio) * Z, (396 + radio) * Z, (232 + radio) * Z),
                                     outline=(27, 33, 64, alfa), width=round(3.4 * Z))
        im.alpha_composite(onda)
    d = ImageDraw.Draw(im)
    flecha = [(0, 0), (0, 19), (4.6, 15), (7.6, 21.6), (11, 20), (8.1, 13.7), (14, 13.4)]
    puntos = [((396 + x * 1.7) * Z, (232 + y * 1.7) * Z) for x, y in flecha]
    d.line(puntos + puntos[:2], fill="white", width=round(5 * Z), joint="curve")
    d.polygon(puntos, fill=TINTA)
    # lo único escrito: qué hacer si macOS lo bloquea (no está firmado por Apple)
    d.text((330 * Z, 372 * Z), "¿No abre?  Ajustes › Privacidad y seguridad › Abrir igualmente",
           font=fuente("Poppins-Medium.ttf", 11.5), fill="#DDF3EC", anchor="mm")
    return im.convert("RGB").resize((W * K, H * K), Image.LANCZOS)


if __name__ == "__main__":
    grande = fondo()
    grande.save(AQUI / "fondo@2x.png", dpi=(144, 144))
    grande.resize((W, H), Image.LANCZOS).save(AQUI / "fondo.png", dpi=(72, 72))
    print("fondo.png y fondo@2x.png listos en", AQUI)
