"""Genera la foto de perfil y la portada de Radar Gamer.
Uso: python branding/generar_imagenes.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent
FONTS = Path("C:/Windows/Fonts")
BG_TOP = (6, 10, 20)
BG_BOT = (10, 28, 42)
VERDE = (57, 255, 136)
CIAN = (34, 211, 238)
ROSA = (255, 46, 136)
BLANCO = (245, 250, 255)


def fuente(nombre, tam):
    return ImageFont.truetype(str(FONTS / nombre), tam)


def degradado(w, h):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img.convert("RGBA")


def capa(size):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def con_brillo(base, layer, radio, intensidad=2):
    glow = layer.filter(ImageFilter.GaussianBlur(radio))
    for _ in range(intensidad):
        base = Image.alpha_composite(base, glow)
    return Image.alpha_composite(base, layer)


def dibujar_radar(size, cx, cy, r, anillos=4, grosor=6, alfa=255, barrido=True, blips=True):
    lay = capa(size)
    d = ImageDraw.Draw(lay)
    if barrido:  # cono de barrido con degradado
        sweep = capa(size)
        ds = ImageDraw.Draw(sweep)
        pasos = 60
        for i in range(pasos):
            a = int(150 * (i / pasos) ** 2 * alfa / 255)
            ds.pieslice([cx - r, cy - r, cx + r, cy + r], -150 + i, -149 + i, fill=VERDE + (a,))
        lay = Image.alpha_composite(lay, sweep)
        d = ImageDraw.Draw(lay)
        ang = math.radians(-90)
        d.line([(cx, cy), (cx + r * math.cos(ang), cy + r * math.sin(ang))], fill=VERDE + (alfa,), width=grosor)
    for k in range(1, anillos + 1):
        rr = r * k / anillos
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=VERDE + (int(alfa * (0.35 + 0.65 * k / anillos)),), width=grosor)
    d.line([(cx - r, cy), (cx + r, cy)], fill=VERDE + (int(alfa * 0.35),), width=max(grosor // 2, 1))
    d.line([(cx, cy - r), (cx, cy + r)], fill=VERDE + (int(alfa * 0.35),), width=max(grosor // 2, 1))
    if blips:
        for (fx, fy, col, s) in [(0.42, -0.55, ROSA, 0.075), (-0.6, -0.3, CIAN, 0.05), (0.62, 0.38, VERDE, 0.045)]:
            bx, by, br = cx + fx * r, cy + fy * r, r * s
            d.ellipse([bx - br, by - br, bx + br, by + br], fill=col + (alfa,))
    return lay


def perfil():
    S = 2160  # se dibuja a 2x y se reduce para suavizar bordes
    img = degradado(S, S)
    c = S // 2
    radar = dibujar_radar((S, S), c, c, int(S * 0.43), grosor=14)
    img = con_brillo(img, radar, 18)

    txt = capa((S, S))
    d = ImageDraw.Draw(txt)
    f = fuente("seguibl.ttf", 620)
    # Placa oscura detrás de las letras para que se lean sobre el radar
    d.ellipse([c - 470, c - 470, c + 470, c + 470], fill=BG_TOP + (255,))
    d.text((c, c - 20), "RG", font=f, fill=BLANCO, anchor="mm")
    img = Image.alpha_composite(img, txt)
    acento = capa((S, S))
    da = ImageDraw.Draw(acento)
    da.ellipse([c - 470, c - 470, c + 470, c + 470], outline=VERDE + (255,), width=16)
    img = con_brillo(img, acento, 14)
    img.convert("RGB").resize((1080, 1080), Image.LANCZOS).save(OUT / "perfil_radar_gamer.png")


def portada():
    W, H = 3280, 1248  # 2x de 1640x624 (proporción recomendada por Facebook)
    img = degradado(W, H)

    # Rejilla tipo HUD
    grid = capa((W, H))
    dg = ImageDraw.Draw(grid)
    for x in range(0, W, 120):
        dg.line([(x, 0), (x, H)], fill=CIAN + (18,), width=2)
    for y in range(0, H, 120):
        dg.line([(0, y), (W, y)], fill=CIAN + (18,), width=2)
    img = Image.alpha_composite(img, grid)

    # Radares decorativos a los lados (en móvil se recortan, el texto central siempre se ve)
    img = con_brillo(img, dibujar_radar((W, H), 330, H // 2, 560, grosor=10, alfa=150), 16, 1)
    img = con_brillo(img, dibujar_radar((W, H), W - 330, H // 2, 560, grosor=10, alfa=150, barrido=False), 16, 1)

    # Título con brillo
    tit = capa((W, H))
    d = ImageDraw.Draw(tit)
    f_tit = fuente("seguibl.ttf", 300)
    d.text((W // 2, H // 2 - 130), "RADAR", font=f_tit, fill=BLANCO, anchor="ms")
    d.text((W // 2, H // 2 + 170), "GAMER", font=f_tit, fill=VERDE, anchor="ms")
    img = con_brillo(img, tit, 22)

    sub = capa((W, H))
    ds = ImageDraw.Draw(sub)
    f_sub = fuente("bahnschrift.ttf", 84)
    f_tag = fuente("bahnschrift.ttf", 58)
    ds.text((W // 2, H // 2 + 300), "Noticias de videojuegos al instante", font=f_sub, fill=BLANCO, anchor="ms")
    ds.text((W // 2, H // 2 + 420), "LANZAMIENTOS  •  TRÁILERS  •  FILTRACIONES  •  NOVEDADES", font=f_tag, fill=CIAN, anchor="ms")
    # Etiqueta "EN VIVO"
    px, py = W // 2, H // 2 - 430
    ds.rounded_rectangle([px - 270, py - 58, px + 270, py + 58], radius=58, fill=ROSA + (235,))
    ds.ellipse([px - 222, py - 18, px - 186, py + 18], fill=BLANCO)
    ds.text((px + 30, py + 2), "AL MINUTO", font=fuente("seguibl.ttf", 62), fill=BLANCO, anchor="mm")
    img = Image.alpha_composite(img, sub)

    img.convert("RGB").resize((1640, 624), Image.LANCZOS).save(OUT / "portada_radar_gamer.png")


if __name__ == "__main__":
    perfil()
    portada()
    print("Imágenes generadas en", OUT)
