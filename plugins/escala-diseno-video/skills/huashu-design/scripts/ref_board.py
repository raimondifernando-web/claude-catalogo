#!/usr/bin/env python3
"""把参考作品的图片拼成一张参考板，让 agent 在动手前真的「看过」它。

写「参考 Stripe Press」几个字，模型做出来的是它对 Stripe Press 的平均印象；
截一张图放在眼前，它才会去量网格、比字号、取颜色。

[parche local 2026-12-24] Esta copia usa SOLO imágenes que ya están en la computadora. No abre páginas ni direcciones web, no usa
navegador y no toca la red: una página ajena podía llevar al navegador a la red interna de la persona (ver NOTA-LOCAL.md).

用法 / Uso:
  python3 scripts/ref_board.py <imagen> [<imagen> …] --out refs/board.jpg

  Cada imagen (.jpg/.png/.webp/.gif) se guarda aparte (board-1.jpg …) y después se arma un tablero con todas, numeradas.
  Lo que no se puede usar o es casi un solo color se lista y no corta el resto. Nunca pisa un archivo: si board.jpg ya existe,
  escribe board-v2.jpg y lo dice.

拿到图后用你的看图能力打开总板，把「借的是什么」写成具体规则（网格几栏、标题和正文字号比、
主色占比、图文关系），而不是「参考了它的风格」。
"""

import argparse
import ntpath
import os
import re
import sys
from pathlib import Path, PureWindowsPath

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif')
FORMATOS = ('JPEG', 'PNG', 'WEBP', 'GIF')
PILLOW_MINIMO = 13   # hasta 12.3.0, un JPEG armado a propósito puede escribir fuera de la memoria (CVE-2026-112403, crítica)
MAXIMO = 40
MAX_PIXELES = 50_000_000
SIN_WEB = ('esta copia no abre direcciones web: pedile a la persona una captura, guardala en refs/ y pasá ese archivo. '
           'No la reemplaces con otro programa que abra la página')


def sin_red(ruta):
    """La ruta, si es de esta computadora. ValueError si es una dirección web o una ruta de red. No mira el disco: en Windows,
    solo preguntar si `\\\\servidor\\…` existe ya se conecta a ese servidor. Se acepta por lo que ES (sin unidad, o una letra), no
    por una lista de prefijos prohibidos: siempre queda otra forma de escribirlos (`\\??\\UNC\\…`, `\\.\\??\\…`, `\\a\\..\\??\\…`)."""
    limpia = ruta.strip()
    if re.match(r'[a-z][a-z0-9+.-]+:', limpia, re.I):   # «https:», «file:»; «C:/…» tiene una sola letra y pasa
        raise ValueError(SIN_WEB)
    if '?' in limpia or '\0' in limpia:   # «?» no puede estar en un nombre de Windows y abre la puerta a sus rutas internas
        raise ValueError('esa ruta tiene un signo que no se admite; copiá la imagen con otro nombre. Si era una dirección, ' + SIN_WEB)
    leida = str(Path(limpia))
    for forma in (limpia, leida, ntpath.normpath(limpia), ntpath.normpath(leida), str(PureWindowsPath(limpia))):   # como la leen pathlib y Windows
        if forma.replace('\\', '/').startswith('//') or not re.fullmatch(r'([a-z]:)?', PureWindowsPath(forma).drive, re.I):
            raise ValueError(SIN_WEB)
    return Path(limpia)


def imagen_local(src):
    """La ruta, si es una imagen de esta computadora. Si no, ValueError con el motivo. No toca la red."""
    p = sin_red(src)
    try:
        p = p.resolve()
        es_archivo = p.is_file()
    except (OSError, ValueError, RuntimeError):   # ruta larguísima, con caracteres nulos o enlaces en círculo
        raise ValueError('no es una ruta válida') from None
    if not es_archivo:
        raise ValueError('no existe ese archivo')
    if p.suffix.lower() not in IMG_EXT:
        raise ValueError('solo imágenes ' + ' '.join(IMG_EXT))
    return p


def nombres_libres(out, cuantas):
    """(tablero, [una por imagen]) que todavía no existen: nunca se escribe sobre un archivo de la persona."""
    for v in range(1, 1000):
        base = out.stem if v == 1 else f'{out.stem}-v{v}'
        todos = [out.with_name(base + '.jpg')] + [out.with_name(f'{base}-{i}.jpg') for i in range(1, cuantas + 1)]
        if not any(os.path.lexists(p) for p in todos):
            return todos[0], todos[1:]
    raise ValueError('hay demasiados tableros con ese nombre')


def guardar(im, ruta, calidad):
    with open(ruta, 'xb') as f:   # «x»: si justo apareció un archivo con ese nombre, falla en vez de pisarlo
        im.save(f, 'JPEG', quality=calidad)


def abrir(ruta):
    """La imagen en RGB. Solo los cuatro formatos: el contenido manda, no la extensión."""
    from PIL import Image, ImageOps
    with Image.open(ruta, formats=FORMATOS) as im:
        if im.width * im.height > MAX_PIXELES:   # se sabe por el encabezado, antes de ocupar memoria
            raise ValueError('imagen demasiado grande')
        im = ImageOps.exif_transpose(im).convert('RGBA')
        fondo = Image.new('RGBA', im.size, 'white')
        return Image.alpha_composite(fondo, im).convert('RGB')


def celda(ancho, alto):
    """(filas que se usan, alto final) para llevar una imagen a 720 px de ancho y 1100 de alto como mucho. Se recorta ANTES de
    agrandar: una tira de 1×65000 llevada a 720 de ancho pediría 100 GB."""
    usa = min(alto, -(-1100 * ancho // 720))
    return usa, min(1100, max(1, round(usa * 720 / ancho)))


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


def board(shots):
    """Tablero de dos columnas de 720 px; cada imagen lleva su número arriba a la izquierda."""
    from PIL import Image, ImageDraw, ImageFont
    letra = ImageFont.load_default(28)
    celdas = []
    for ruta, _ in shots:
        with Image.open(ruta) as im:
            usa, alto = celda(im.width, im.height)
            celdas.append(im.crop((0, 0, im.width, usa)).resize((720, alto)))
    filas = [celdas[i:i + 2] for i in range(0, len(celdas), 2)]
    altos = [max(c.height for c in f) for f in filas]
    hoja = Image.new('RGB', (1500, 20 + sum(a + 56 for a in altos)), '#dddddd')
    lapiz, y, n = ImageDraw.Draw(hoja), 20, 0
    for fila, alto in zip(filas, altos):
        for x, im in zip((20, 756), fila):
            n += 1
            lapiz.text((x, y), str(n), fill='#333333', font=letra)
            hoja.paste(im, (x, y + 36))
        y += alto + 56
    return hoja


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
        import PIL
        version = int(PIL.__version__.split('.')[0])
    except ImportError:
        version = 0
    if version < PILLOW_MINIMO:
        print(f'Falta Pillow {PILLOW_MINIMO} o más nuevo (Python 3.11+): python3 -m pip install --user --upgrade pillow. Los anteriores tienen '
              'una falla grave al abrir JPEG. Sin eso no hay tablero: abrí las imágenes de a una con tu vista.')
        return 2
    if len(fuentes) > MAXIMO:
        print(f'✗ son {len(fuentes)} imágenes; el tablero admite hasta {MAXIMO}')
        return 2
    try:
        out = sin_red(a.out)
        if out.suffix.lower() not in ('.jpg', '.jpeg'):
            raise ValueError('tiene que terminar en .jpg')
        if fuentes:
            out.parent.mkdir(parents=True, exist_ok=True)
        out, sueltas = nombres_libres(out, len(fuentes))
    except (OSError, ValueError) as e:
        print('✗ --out:', type(e).__name__ if isinstance(e, OSError) else e)
        return 2
    shots = []
    for (ruta, src), one in zip(fuentes, sueltas):
        try:
            guardar(abrir(ruta), one, 82)
            if mostly_blank(one):
                failed.append(src)
                print('✗', src, ': es casi un solo color, no sirve de referencia')
                continue
            shots.append((one, src))
            print('✓', len(shots), one, '←', src)
        except Exception as e:
            failed.append(src)
            print('✗', src, ': no se pudo leer o guardar', f'({type(e).__name__})')
    if shots:
        try:
            guardar(board(shots), out, 80)
        except (OSError, ValueError) as e:
            print('✗ no pude guardar el tablero', f'({type(e).__name__})', '— las imágenes sueltas sí quedaron')
            return 2
        print('参考板 →', out)
    if failed:
        print('\nLo que no se pudo usar: pedile a la persona una captura. No hagas de cuenta que lo viste.')
    return 0 if shots else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
