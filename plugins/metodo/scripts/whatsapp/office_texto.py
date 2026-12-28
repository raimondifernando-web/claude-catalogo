"""Lee Excel (.xlsx), Word (.docx) y CSV/TXT como texto. Corre SOLO dentro del sandbox: documentos.py pasa este código
con `python -I -S -B -c` y la ruta como argumento. Nunca ejecuta macros ni fórmulas (usa el último valor guardado),
no sigue enlaces externos y no escribe nada. Solo stdlib.

Salida: primera línea el tipo (con « cortado» si algo quedó afuera), después el texto. Códigos: 3 = formato que no leo, 4 = demasiado grande por dentro."""
import datetime
import io
import posixpath
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

MAX_PARTE = 20_000_000      # una parte del zip, ya descomprimida
MAX_TOTAL = 40_000_000      # todas las partes leídas (bomba zip)
MAX_CHARS = 24_000
MAX_LINEA = 2000
MAX_CSV = 200_000
MAX_HOJAS = 20
MAX_COMPARTIDOS = 200_000
leido = [0]


class NoLeo(Exception):
    codigo = 3


class Grande(NoLeo):
    codigo = 4


def parte(z, nombre):
    with z.open(nombre) as fh:
        datos = fh.read(MAX_PARTE + 1)
    leido[0] += len(datos)
    if len(datos) > MAX_PARTE or leido[0] > MAX_TOTAL:
        raise Grande()
    # sin DTD ni entidades; sin UTF-16/32 (esconderían la declaración)
    if b"\x00" in datos or b"<!DOCTYPE" in datos or b"<!ENTITY" in datos:
        raise NoLeo()
    return datos


def local(tag):
    return tag.rsplit("}", 1)[-1]


class Salida:
    def __init__(self):
        self.lineas, self.n, self.cortado = [], 0, False

    def sumar(self, linea):
        """False cuando ya no entra más. Todo lo que queda afuera se anota en `cortado`."""
        linea = " ".join(linea.split())
        if self.n >= MAX_CHARS:
            self.cortado = self.cortado or bool(linea)
            return not linea   # un renglón vacío no prueba que se terminó: seguir mirando si después hay algo
        self.cortado = self.cortado or len(linea) > MAX_LINEA
        linea = linea[:MAX_LINEA]
        self.lineas.append(linea)
        self.n += len(linea) + 1
        return True


def texto_de(el):
    """Texto de una cadena de Excel (salteando la guía fonética)."""
    res = []
    for hijo in el:
        t = local(hijo.tag)
        if t == "t":
            res.append(hijo.text or "")
        elif t == "r":
            res.append(texto_de(hijo))
    return "".join(res)


def columna(ref):
    m = re.match(r"[A-Z]{1,3}", ref or "")
    return m.group(0) if m else "?"


def estilos_fecha(z):
    """Índices de estilo cuyo número es una fecha."""
    if "xl/styles.xml" not in z.namelist():
        return set()
    raiz = ET.fromstring(parte(z, "xl/styles.xml"))
    propios, res = {}, set()
    for el in raiz.iter():
        if local(el.tag) == "numFmt":
            f = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", el.get("formatCode", "")).lower()
            propios[el.get("numFmtId")] = bool(re.search(r"[yd]", f))
    for el in raiz:
        if local(el.tag) == "cellXfs":
            for i, xf in enumerate(el):
                n = xf.get("numFmtId", "0")
                if propios.get(n) or (n.isdigit() and (14 <= int(n) <= 22 or 45 <= int(n) <= 47)):
                    res.add(str(i))
    return res


def fecha(v, base):
    try:
        n = float(v)
        if not 1 <= n < 2_958_466:
            return v
        d = base + datetime.timedelta(days=n)
        return d.strftime("%Y-%m-%d %H:%M" if n % 1 else "%Y-%m-%d")
    except (ValueError, OverflowError):
        return v


def hojas(z):
    """[(nombre visible, parte)] en el orden del libro, y la fecha cero."""
    nombres = set(z.namelist())
    wb = ET.fromstring(parte(z, "xl/workbook.xml"))
    rels = {}
    if "xl/_rels/workbook.xml.rels" in nombres:
        for r in ET.fromstring(parte(z, "xl/_rels/workbook.xml.rels")):
            if r.get("TargetMode") != "External":
                t = r.get("Target", "")
                rels[r.get("Id")] = t.lstrip("/") if t.startswith("/") else posixpath.normpath("xl/" + t)
    base1904 = any(local(e.tag) == "workbookPr" and e.get("date1904") in ("1", "true") for e in wb.iter())
    res = []
    for s in (e for e in wb.iter() if local(e.tag) == "sheet"):
        rid = next((v for k, v in s.attrib.items() if local(k) == "id"), None)
        if rels.get(rid) in nombres:
            res.append((s.get("name", "?"), rels[rid]))
    return res, datetime.datetime(1904, 1, 1) if base1904 else datetime.datetime(1899, 12, 30)


def xlsx(z, out):
    compartidos = []
    if "xl/sharedStrings.xml" in z.namelist():
        for _, el in ET.iterparse(io.BytesIO(parte(z, "xl/sharedStrings.xml"))):
            if local(el.tag) == "si":
                compartidos.append(" ".join(texto_de(el).split())[:MAX_LINEA + 1])   # uno de más: así `sumar` se entera de que estaba cortado
                el.clear()
                if len(compartidos) > MAX_COMPARTIDOS:
                    raise Grande()
    fechas = estilos_fecha(z)
    lista, base = hojas(z)
    out.cortado = len(lista) > MAX_HOJAS
    for nombre, p in lista[:MAX_HOJAS]:
        if not out.sumar("== Hoja: %s ==" % nombre):
            return
        for _, el in ET.iterparse(io.BytesIO(parte(z, p))):
            if local(el.tag) != "row":
                continue
            celdas = []
            for c in el:
                tipo, v = c.get("t", "n"), ""
                for h in c:
                    if local(h.tag) == "v":
                        v = h.text or ""
                    elif local(h.tag) == "is":
                        v = texto_de(h)
                if tipo == "s" and v.isdigit() and int(v) < len(compartidos):
                    v = compartidos[int(v)]
                elif tipo == "b":
                    v = "VERDADERO" if v == "1" else "FALSO"
                elif tipo == "n" and v and c.get("s", "0") in fechas:
                    v = fecha(v, base)
                if v != "":
                    celdas.append("%s=%s" % (columna(c.get("r")), v))
            fila = el.get("r", "?")
            el.clear()
            if celdas and not out.sumar("%s: %s" % (fila, " | ".join(celdas))):
                return


def docx(z, out):
    renglon = []
    for _, el in ET.iterparse(io.BytesIO(parte(z, "word/document.xml"))):
        t = local(el.tag)
        if t == "t":
            renglon.append(el.text or "")
        elif t in ("tab", "br"):
            renglon.append(" ")
        elif t == "p":
            linea = "".join(renglon)
            renglon = []
            el.clear()
            if linea.strip() and not out.sumar(linea):
                return


def leer(ruta, ext):
    out = Salida()
    with open(ruta, "rb") as fh:
        inicio = fh.read(4)
    if inicio == b"PK\x03\x04":
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            if "xl/workbook.xml" in nombres:
                tipo = "xlsx"
                xlsx(z, out)
            elif "word/document.xml" in nombres:
                tipo = "docx"
                docx(z, out)
            else:
                raise NoLeo()
    elif ext in ("csv", "txt", "tsv"):
        tipo = ext
        with open(ruta, "rb") as fh:
            datos = fh.read(MAX_CSV + 1)
        if len(datos) > MAX_CSV:   # se corta en un fin de renglón: en medio de una letra con tilde se leería todo mal
            out.cortado = True
            datos = datos[:datos.rfind(b"\n", 0, MAX_CSV) + 1] or datos[:MAX_CSV]
        if b"\x00" in datos:
            raise NoLeo()
        try:
            texto = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = datos.decode("latin-1")
        for linea in texto.splitlines():
            if not out.sumar(linea):
                break
    else:
        raise NoLeo()
    return tipo + (" cortado" if out.cortado else ""), "\n".join(out.lineas)


if __name__ == "__main__":
    try:
        tipo, texto = leer(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
        sys.stdout.buffer.write((tipo + "\n" + texto).encode("utf-8", "replace"))
    except NoLeo as e:
        sys.exit(e.codigo)
    except MemoryError:
        sys.exit(4)
    except Exception:
        sys.exit(2)
