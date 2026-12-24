#!/usr/bin/env python3
"""把参考作品的图片拼成一张参考板，让 agent 在动手前真的「看过」它。

写「参考 Stripe Press」几个字，模型做出来的是它对 Stripe Press 的平均印象；
截一张图放在眼前，它才会去量网格、比字号、取颜色。

[parche local 2026-12-24] Esta copia usa SOLO imágenes que ya están en la computadora. No abre páginas ni direcciones web, no usa
navegador y no toca la red: una página ajena podía llevar al navegador a la red interna de la persona (ver NOTA-LOCAL.md).

用法 / Uso:
  python3 scripts/ref_board.py <imagen> [<imagen> …] --out refs/board.jpg

  Cada imagen (.jpg/.png/.webp/.gif) se guarda aparte (board-1.jpg …) y después se arma un tablero con todas, numeradas.
  Lo que no se puede usar o es casi un solo color se lista y no corta el resto.

拿到图后用你的看图能力打开总板，把「借的是什么」写成具体规则（网格几栏、标题和正文字号比、
主色占比、图文关系），而不是「参考了它的风格」。
"""

import argparse
import re
import sys
from pathlib import Path

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif')
FORMATOS = ('JPEG', 'PNG', 'WEBP', 'GIF')
SIN_WEB = ('esta copia no abre direcciones web: pedile a la persona una captura, guardala en refs/ y pasá ese archivo. '
           'No la reemplaces con otro programa que abra la página')


def imagen_local(src):
    """La ruta, si es una imagen de esta computadora. Si no, ValueError con el motivo. No toca la red."""
    # `\\servidor\…` va antes de mirar el disco: en Windows, solo preguntar si existe ya se conecta a ese servidor.
    if re.match(r'\s*[\\/]{2}', src) or re.match(r'\s*[a-z][a-z0-9+.-]+:', src, re.I):   # «C:\…» tiene una sola letra: pasa
        raise ValueError(SIN_WEB)
    try:
        p = Path(src).resolve()
        es_archivo = p.is_file()
    except (OSError, ValueError, RuntimeError):   # ruta larguísima, con caracteres nulos o enlaces en círculo
        raise ValueError('no es una ruta válida') from None
    if not es_archivo:
        raise ValueError('no existe ese archivo (' + SIN_WEB + ')')
    if p.suffix.lower() not in IMG_EXT:
        raise ValueError('solo imágenes ' + ' '.join(IMG_EXT))
    return p


def abrir(ruta):
    """La imagen en RGB. Solo los cuatro formatos: el contenido manda, no la extensión."""
    from PIL import Image, ImageOps
    with Image.open(ruta, formats=FORMATOS) as im:
        im = ImageOps.exif_transpose(im).convert('RGBA')
        fondo = Image.new('RGBA', im.size, 'white')
        return Image.alpha_composite(fondo, im).convert('RGB')


def mostly_blank(path):
    """截图几乎是一种颜色：WebGL 站点在无头浏览器里常常是黑的，懒加载的页面是白的。

    判据：和最多的那个颜色明显不同（亮度差 >24）的像素不到 0.8%。实测 WebGL 黑屏约 0.4%，
    最空的极简设计（一个数字加一排细线）约 1.5%。没装 Pillow 时返回 None，表示判断不了。
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    from collections import Counter
    px = Image.open(path).convert('L').resize((360, 225)).tobytes()
    mode = Counter(px).most_common(1)[0][0]
    return sum(1 for v in px if abs(v - mode) > 24) / len(px) < 0.008


def board(shots, out):
    """Tablero de dos columnas de 720 px; cada imagen lleva su número arriba a la izquierda."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        letra = ImageFont.load_default(28)
    except TypeError:   # Pillow anterior a 10.1
        letra = ImageFont.load_default()
    celdas = []
    for ruta, _ in shots:
        with Image.open(ruta) as im:
            im = im.resize((720, max(1, round(im.height * 720 / im.width))))
            celdas.append(im.crop((0, 0, 720, min(im.height, 1100))))
    filas = [celdas[i:i + 2] for i in range(0, len(celdas), 2)]
    altos = [max(c.height for c in f) for f in filas]
    hoja = Image.new('RGB', (1500, 20 + sum(a + 56 for a in altos)), '#dddddd')
    lapiz, y, n = ImageDraw.Draw(hoja), 20, 0
    for fila, alto in zip(filas, altos):
        for x, celda in zip((20, 756), fila):
            n += 1
            lapiz.text((x, y), str(n), fill='#333333', font=letra)
            hoja.paste(celda, (x, y + 36))
        y += alto + 56
    hoja.save(out, 'JPEG', quality=80)


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description='把本地图片拼成参考板 (solo imágenes de esta computadora)')
    ap.add_argument('sources', nargs='+')
    ap.add_argument('--out', default='refs/board.jpg')
    a = ap.parse_args(argv)
    fuentes, failed = [], []
    for src in a.sources:
        try:
            fuentes.append((imagen_local(src), src))
        except ValueError as e:
            failed.append(src)
            print('✗', src[:200], ':', e)
    try:
        import PIL  # noqa: F401
    except ImportError:
        print('Falta Pillow (python3 -m pip install --user pillow). Sin eso no hay tablero: abrí las imágenes de a una con tu vista.')
        return 2
    out = Path(a.out)
    originales = {p for p, _ in fuentes}
    if out.resolve() in originales or out.suffix.lower() not in ('.jpg', '.jpeg'):
        print('✗ --out tiene que ser un .jpg nuevo, no una de las imágenes de entrada')
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    shots = []
    for i, (ruta, src) in enumerate(fuentes, 1):
        one = out.with_name(f'{out.stem}-{i}.jpg')
        while one.resolve() in originales:   # nunca se pisa una imagen de la persona
            one = one.with_name(one.stem + '-shot.jpg')
        try:
            abrir(ruta).save(one, 'JPEG', quality=82)
            if mostly_blank(one):
                failed.append(src)
                print('✗', src, ': es casi un solo color, no sirve de referencia')
                continue
            shots.append((one, src))
            print('✓', len(shots), one, '←', src)
        except Exception as e:
            failed.append(src)
            print('✗', src, ': no es una imagen que se pueda leer', f'({type(e).__name__})')
    if shots:
        board(shots, out)
        print('参考板 →', out)
    elif out.exists():
        print('Ojo:', out, 'es de antes, no de esta corrida')
    if failed:
        print('\nLo que no se pudo usar: pedile a la persona una captura. No hagas de cuenta que lo viste.')
    return 0 if shots else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
