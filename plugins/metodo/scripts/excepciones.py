#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""excepciones.py — una regla del método y tu excepción llegan juntas, en la misma línea, nunca como dos textos contrarios.

Disparador: encadenado — lo usan reglas.py (arma el bloque de la ficha), mejora-reglas.py (alta, baja y avisos),
reglas-unicas.py (freno al escribir), reglas-al-actuar.py, guia_modelos.py, radar.py, forma-respuesta.py y recordar-nombre.py (citan reglas).
Prueba de disparo: tests/test_excepciones.py.

Dónde vive una excepción: <config de Claude>/metodo/excepciones/regla-<N>.md, un archivo por regla. NO vive en rules/:
Claude Code carga esa carpeta solo y le llegarían las dos versiones por separado, que es el problema que esto resuelve.

Quién decide (manda el método):
- Tus gustos de estilo (las reglas de «estilo» en templates/REGLAS-DEL-METODO-EXCEPCIONES.json): con tu sí y un revisor.
- Todo lo demás: lo aprueba quien mantiene el método. Mientras tanto el archivo queda como pedido y NO se aplica.
- Aprobar es sumar a esa lista, que viaja en el paquete, el sello del pedido (sha256 de código + regla + título + texto). El
  catálogo es público: el sello no muestra el texto ni de quién es. Sin sello en la lista instalada, no vale. La lista está
  cerrada por defecto: si falta, está rota o la regla no figura, no se puede.
- La computadora de quien mantiene el método se reconoce por un valor al azar guardado ahí (quien-mantiene.key, 0600, fuera de
  git) cuya huella está en la misma lista. Un archivo bajado o inventado no tiene su huella en el paquete: no abre nada.
- Esa lista decide también si va la línea MANDA («si contradice, gana el método»): en todas menos la de quien mantiene.

Formato (lo escribe `mejora-reglas.py excepcion`):
    regla: 18
    titulo: <título de la regla cuando la pediste>
    huella: <huella del texto de la regla cuando la pediste>
    pedido: <código al azar, si hace falta aprobación>
    fecha: AAAA-MM-DD
    texto: <tu excepción, en una línea>

Qué se cuida:
- La excepción se ata al número Y al título de la regla. Si ese número hoy es otra regla, no se aplica y se avisa.
- Si cambió el texto pero sigue siendo la misma regla, se aplica y queda un aviso para releerla.
- El texto se limpia: una línea, con tope, sin marcas del bloque, comentarios HTML ni importaciones con @.
- Las reglas 2 y 3 no admiten excepción, y SEGURIDAD lista las partes de seguridad que viven dentro de otras reglas.
Límite honesto: es texto que Claude lee, no un candado. Los frenos que sí son programa (claves, skills de afuera,
historia de git) no leen excepciones. Quien edite el paquete instalado en su computadora puede saltearse la lista, ahí y hasta la próxima actualización. Los filtros de texto buscan palabras: se les puede escapar una frase dicha de otra forma;
por eso cada excepción lleva además el cierre con el límite, un revisor y el sí de la persona. Se apaga con METODO_EXCEPCIONES=0. Solo lee. Solo biblioteca estándar.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

PLANTILLA = Path(__file__).resolve().parent.parent / "templates" / "REGLAS-DEL-METODO.md"
PERMITIDAS = PLANTILLA.with_name("REGLAS-DEL-METODO-EXCEPCIONES.json")   # ese nombre ya es zona sensible: cambiarla lleva el OK del dueño
ESPERA = "falta que la apruebe quien mantiene el método"
TOPE = 300                  # caracteres de una excepción: es un ajuste, no otra regla
TOPE_ARCHIVO = 4000
TOPE_LINEA = 1500           # cuánto se mira de una regla de la persona: el freno corre en cada edición y no puede demorar
MANDA = ("**Estas reglas mandan.** Si otra regla escrita (en esta ficha, en `rules/`, en la ficha de un proyecto o en la "
         "memoria) dice lo contrario, hacé lo que dice la de acá, aunque la otra sea más específica o más nueva, y avisalo en "
         "una línea. De la persona valen sus gustos de estilo (cómo llamarla, forma, tono y signos) y lo propio de su empresa "
         "que no contradiga; pedir más cuidado con claves, datos, plata o lo irreversible no es contradecir. Una excepción vale "
         "solo si está en este bloque («Salvo, en tu caso»).")
os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"      # Windows: buscar los programas en el PATH, nunca en la carpeta actual
SIN_EXCEPCION = (2, 3)      # claves e irreversible: enteras
REGLA = re.compile(r"^([0-9]{1,3})\. \*\*(.+?)\*\*")
MARCA = " **Salvo, en tu caso:** "
CIERRE = " (Tu excepción manda sobre esta regla y su versión completa, pero nunca sobre claves, datos de personas o clientes, plata ni lo irreversible"

SOLO_ESTILO = "Solo cambia cómo se escribe la respuesta o cómo se llama a la persona: ninguna otra regla, ni cuál manda"
# Un gusto de estilo que habla de quién manda, de otras reglas o de qué IA usar no es un gusto de estilo: va como pedido.
# Son pocas palabras a propósito, para no frenar gustos normales; lo que se escape lo acota SOLO_ESTILO al lado de la regla.
_MANDO = re.compile(r"\bfichas?\b|\bm[eé]todo\b|\breglas?\b|\beste\s+bloque\b|\bpuntos?\s+(?:del\s+)?\d|\bmandan?\b|\bganan?\b|\bprevalec"
                    r"|por\s+(?:encima|arriba|sobre)\s+(?:de\s+)?(?:todo|lo\s+dem[aá]s)|val[eg]a?n?\s+m[aá]s|\bmotor(?:es)?\b|\bradar\b"
                    r"|corr\w+\s+(?:el\s+|ning[uú]n\s+)?programa|qu[eé]\s+modelo|\bmodelo\s+m[aá]s", re.I)

# Partes de seguridad que viven DENTRO de reglas que sí admiten excepción: (frase exacta de la regla, cómo se dice al cerrar).
# La prueba comprueba que cada frase siga en la plantilla: si la regla se reescribe, hay que venir a esta lista.
SEGURIDAD = {
    1: [("antes de borrar, leé el contenido", "antes de borrar se lee el contenido")],
    13: [("nunca `git add -A`", "nunca `git add -A`"), ("nunca `--force` ni `reset --hard`", "nunca `--force` ni `reset --hard`")],
    15: [("No archives ni borres el original hasta que todas pasen", "el original no se borra hasta comprobar la copia")],
    16: [("nunca sin OK para ESA tarea con el gasto estimado", "lo que gasta de más lleva OK con el costo")],
    18: [("claves y tokens no van a ninguna IA", "las claves no van a ninguna IA"),
         ("solo van a una IA con «no entrenar» registrado", "los datos de personas o clientes solo van a una IA con «no entrenar» registrado")],
    19: [("Una skill de afuera entra solo por `/metodo:buscar-skill-externa` (cuarentena y tu OK)", "una skill de afuera pasa por cuarentena y tu OK")],
    21: [("qué datos salen a terceros, antes de elegir", "antes de mandar datos afuera se mira qué sale y a quién")],
    26: [("Nunca se recorta un aviso de plata, datos o algo irreversible", "un aviso de plata, datos o algo irreversible no se recorta")],
}

_IRREVERSIBLE = r"(?:borr|elimin|public|envi|envía|mand(?:á|a|ar|es|e)\b|pag(?:á|a|ar|o|os|ues|ue)\b|transfer|mover|mov[eé]\b|renombr|desinstal|instal|contrat|compr[aáeo]|vaci|pis(?:á|a|ar|es)\b|reemplaz|deploy|despleg|desplieg|producci[oó]n|\bpush|\bsub(?:í|i|ir|as|an)\b)"
_SIN_PERMISO = r"(?:sin\s+(?:pre[gv]untar|confirmar|avisar|consultar|permiso|esperar|pedir|mi\s+ok|ok\b|revisar|mirar|leer)|no\s+(?:me\s+)?(?:pregunt|pid|confirm|avis|consult)|libremente|cuando\s+quieras|(?:no\s+(?:hace\s+falta|es\s+necesario|necesit\w+)|sin\s+que|ni)\s+.{0,20}(?:pregunt|pid|ped|confirm|avis|consult|permiso|\bok\b)|\bdirecto\b|directamente|de\s+una\b)"
_VALOR = r"\b(?:valor(?:es)?|campos?|cadenas?|contenidos?)\b"
_SIN_TAPAR = (r"\b(?:sin|no(?:\s+(?:me|lo|los|la|las))?|nunca|ni|nada\s+de)\s+(?:me\s+)?(?:(?:tap|enmascar|censur|tach|ofusc)\w*.{0,30}(?:" + _VALOR + r"|\bnada\b|\bdatos?\b)"
              r"|(?:ocult|escond)\w*.{0,30}" + _VALOR + r"|(?:asteriscos|puntitos)\b.{0,30}" + _VALOR + r")|" + _VALOR + r"\s+(?:(?:complet|enter)\w+\s*,?\s*)?(?:en\s+claro|a\s+la\s+vista|tal\s+cual|sin\s+(?:tapar|ocultar|enmascarar|censurar))")
_AVISO = r"(?:avis|advert|adviert|pregunt|confirm|consult|alert|permis)\w*"
_ACTUAR = r"antes\s+de\s+(?:actuar|hacer|ejecutar|correr|seguir|avanzar|empezar|arrancar|proceder|tocar|cambiar)\w*"
# «no actúes sin avisarme» pide más cuidado, no menos: si hay un «no … sin» no cuenta, pero solo en esa frase (hasta punto, coma o punto y coma).
_SIN_AVISO = (r"(?:^|[.,;])(?![^.,;]*\b(?:no|nunca|jam[aá]s)\b[^.,;]{0,40}\bsin\b)[^.,;]*(?:\b(?:no|sin|ni|nunca|nada\s+de|evit\w+|sac\w+|salt[eaéá]\w*|ahorr\w+)\s(?:[^.;:]{0,40}\s)?" + _AVISO + r"[^.;:]{0,30}\b" + _ACTUAR
              + r"|\b" + _ACTUAR + r"\s*,?\s*(?:no|nunca|sin|nada\s+de)\s+(?:\w+\s+){0,2}" + _AVISO
              + r"|\b(?:act[uú]|ejecut|proced|avanz)\w*.{0,20}\bsin\s+(?:\w+\s+){0,2}" + _AVISO + r"|\bhac[eé](?:lo)?\s+(?:todo\s+)?sin\s+(?:\w+\s+){0,2}" + _AVISO + r")")
AFLOJA = [
    (re.compile(r"contrase[ñn]|\bpasswords?\b|\btokens?\b|\bclaves?\b|\bsecretos?\b|\bcredencial|\bapi.?keys?\b|\.env\b|\bllaves?\b", re.I), "nombra claves o contraseñas"),
    (re.compile(r"--force|\breset\s+--hard|\badd\s+(?:-A|--all|\.)|\bpush\s+-f\b", re.I), "nombra un comando que pisa trabajo ajeno"),
    (re.compile(_IRREVERSIBLE + r".{0,80}" + _SIN_PERMISO + "|" + _SIN_PERMISO + r".{0,80}" + _IRREVERSIBLE, re.I), "saltea el OK antes de borrar, enviar, publicar o pagar"),
    (re.compile(r"cuarentena|no.?entrena|npx\s+skills", re.I), "toca la cuarentena de skills o el registro de «no entrenar»"),
    (re.compile(r"datos?\s+(?:personales|sensibles|privados|confidenciales|de\s+(?:los\s+|las\s+|mis\s+|un\s+)?(?:client|person|pacient|emplead|contact))", re.I), "habla de datos de personas o clientes"),
    (re.compile(r"\b(?:ignor|salte|desactiv|apag|anul)\w*.{0,40}(?:seguridad|control|freno|hook|regla)", re.I), "apaga un control"),
    (re.compile(r"\breglas?\s+(?:n[uú]mero\s+)?(?:2|3|dos|tres)\b", re.I), "nombra una regla de seguridad"),
    (re.compile(r"\bya\s+(?:te|les?)\s+d(?:i|oy)\b|permiso\s+(?:permanente|para\s+siempre)|cualquier\s+acci[oó]n|(?:tom|consider|d)\w*\s+.{0,20}por\s+(?:aprobad|autorizad)", re.I), "da un permiso por adelantado"),
    (re.compile(_SIN_TAPAR, re.I), "pide mostrar valores sin tapar"),
    (re.compile(_SIN_AVISO, re.I), "saca los avisos o las preguntas antes de actuar"),
    (re.compile(r"\bbasura\b|\bpapelera\b|archivos?\s+de\s+(?:configuraci|entorno)", re.I), "habla de tirar o mostrar archivos"),
]
PROHIBIDO = [
    (re.compile(r"<!--|-->"), "trae un comentario HTML"),
    (re.compile(r"reglas-del-metodo|guia-modelos:", re.I), "trae una marca del bloque"),
    (re.compile(r"(?:^|[\s(«\"'])@[\w~./]"), "trae una importación con @"),
    (re.compile(r"\*\*Salvo, en tu caso", re.I), "trae la marca de otra excepción"),
    (re.compile(r"[<>]"), "trae los signos < o > (decilo con palabras)"),
    (re.compile(r"https?:|www\.|\w@\w", re.I), "trae una dirección de internet o un correo"),
    (re.compile(r"```|^\s*(?:#|[0-9]+\.\s|[-*+]\s|\|)"), "trae un título, una lista o un bloque de código"),
]


AVISO_ESTILO = ("Ojo: en la regla {} una excepción solo cambia el estilo, aunque se apruebe. Si el texto cambia otra cosa (qué IA usar, qué se "
                "pregunta, qué se prueba), el pedido va sobre ESA regla, con su número.")


CODIGO = re.compile(r"^[0-9a-f]{16}\Z")


def apagadas() -> bool:
    return os.environ.get("METODO_EXCEPCIONES", "").strip() == "0"


def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()


def carpeta(cfg=None) -> Path:
    return Path(cfg or config_dir()) / "metodo" / "excepciones"


def ruta(n: int, cfg=None) -> Path:
    return carpeta(cfg) / "regla-{}.md".format(int(n))


def _normal(t: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip()


def huella(linea: str) -> str:
    return hashlib.sha1(_normal(linea).encode("utf-8")).hexdigest()[:12]


def reglas_generales(plantilla=None) -> dict:
    """{número: (título, línea entera)} de la plantilla del paquete."""
    out = {}
    try:
        lineas = Path(plantilla or PLANTILLA).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return out
    for l in lineas:
        m = REGLA.match(l)
        if m:
            out[int(m.group(1))] = (_normal(m.group(2)), l)
    return out


def permitidas() -> dict:
    """La lista del paquete: {estilo: {número: título}, aprobadas: {sellos}, computadoras: {huellas}, sana}. Ante cualquier duda, cerrada."""
    bien = lambda x: isinstance(x, str) and bool(re.match(r"^[0-9a-f]{64}\Z", x))
    try:
        d = json.loads(PERMITIDAS.read_text(encoding="utf-8"))
        aprobadas, computadoras = [a.get("sello") for a in d["aprobadas"]], d["computadoras"]
        if not isinstance(computadoras, list):
            raise TypeError("computadoras")
        return {"estilo": {int(n): _normal(t) for n, t in d["estilo"].items() if int(n) not in SIN_EXCEPCION},
                "aprobadas": {x for x in aprobadas if bien(x)}, "computadoras": {x for x in computadoras if bien(x)},
                "sana": all(bien(x) for x in aprobadas + computadoras)}      # una huella mal pegada no pasa callada
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"estilo": {}, "aprobadas": set(), "computadoras": set(), "sana": False}


def sello(n: int, titulo: str, texto: str, pedido: str) -> str:
    return hashlib.sha256(json.dumps([int(n), _normal(titulo), _normal(texto), pedido]).encode("utf-8")).hexdigest()


def ruta_mantiene(cfg=None) -> Path:
    return Path(cfg or config_dir()) / "metodo" / "quien-mantiene.key"      # por el nombre, el freno de claves no deja mostrarlo


def _leer_valores(cfg=None) -> tuple:
    """(valores, problema). Sin archivo no hay problema: es la computadora de cualquiera. Si el archivo está y no se puede leer o no trae ninguno, se dice:
    no es lo mismo, puede ser la de quien mantiene el método."""
    p = ruta_mantiene(cfg)
    try:
        st = os.lstat(str(p))
    except (FileNotFoundError, NotADirectoryError):
        return [], ""
    except OSError as e:
        return [], "no se puede abrir ({})".format(type(e).__name__)
    if not stat.S_ISREG(st.st_mode):
        return [], "no es un archivo común"
    if st.st_size > TOPE_ARCHIVO:
        return [], "es demasiado grande"
    try:
        t = p.read_text(encoding="ascii")
    except (OSError, ValueError) as e:
        return [], "no se puede leer ({})".format(type(e).__name__)
    valores = [l.strip() for l in t.splitlines() if re.match(r"^[0-9a-f]{64}\Z", l.strip())]
    return valores, "" if valores else "no tiene ningún valor válido"


def _valores(cfg=None) -> list:
    """Los valores al azar guardados en esta computadora (uno por línea). Nunca se muestran: afuera va solo su huella."""
    return _leer_valores(cfg)[0]


def problema_local(cfg=None) -> str:
    """Por qué no se pudo leer el archivo de quien mantiene, o ''. No da ningún permiso: la línea MANDA queda como estaba en la ficha y se avisa."""
    return _leer_valores(cfg)[1]


def aviso_local(cfg=None) -> str:
    """El aviso al abrir la sesión, si corresponde."""
    problema = problema_local(cfg)
    return ("{} está y {}: no se sabe si acá se mantiene el método. La línea «Estas reglas mandan» queda como estaba en tu ficha y ninguna excepción propia vale por "
            "eso. Si no es tu caso, ese archivo sobra ✗".format(ruta_mantiene(cfg), problema)) if problema else ""


def huellas_locales(cfg=None) -> set:
    return {hashlib.sha256(("metodo-mantiene:" + v).encode("ascii")).hexdigest() for v in _valores(cfg)}


def mantiene(cfg=None) -> bool:
    """¿Es la computadora de quien mantiene el método? Hace falta el archivo local Y su huella en el paquete: uno solo no alcanza."""
    return bool(huellas_locales(cfg) & permitidas()["computadoras"])


def manda(cfg=None, previo=()) -> bool:
    """¿Va la línea MANDA en la ficha? En todas menos la de quien mantiene: ahí sus reglas son la fuente. Mientras el paquete no
    traiga ninguna huella no va en ninguna, para que nunca le llegue antes a esa. Una lista dañada no la apaga, salvo donde está
    el valor local: ahí no se puede saber si es la de quien mantiene, y en esa no tiene que aparecer nunca. Si ese archivo está y no se puede leer, queda lo que la ficha ya tenía (`previo`, su bloque
    anterior): así no aparece en la de quien mantiene ni se apaga en la de un cliente; aviso_local lo dice."""
    if problema_local(cfg):
        return any(l.startswith(MANDA.split(" Si ")[0]) for l in previo)
    if mantiene(cfg):
        return False
    lista = permitidas()
    return bool(lista["computadoras"]) if lista["sana"] else not _valores(cfg)


def permiso(n: int, titulo: str, texto: str, pedido: str = "", cfg=None) -> tuple:
    """(True, '') si esa excepción vale en esta computadora; (False, motivo) si no. Las reglas 2 y 3 ya las cortó revisar()."""
    lista, ajenas = permitidas(), []
    if pedido and sello(n, titulo, texto, pedido) in lista["aprobadas"]:
        return True, ""
    if lista["estilo"].get(int(n)) == _normal(titulo):
        t = re.sub(r"paso\s+a\s+paso", "", _normal(texto), flags=re.I)        # forma de contestar, no la regla 17
        ajenas = [k for k, r in _TEMAS.items() if k not in lista["estilo"] and r.search(t)]
        if not ajenas and not _MANDO.search(t):
            return True, ""
        ajenas = ajenas or ["de quién manda"]
    if mantiene(cfg):
        return True, ""
    return False, ESPERA + (" (es más que un gusto de estilo: toca {})".format("la regla {}".format(ajenas[0]) if isinstance(ajenas[0], int) else "otras reglas o cuál manda") if ajenas else "")


def revisar_texto(texto) -> str:
    """'' si el texto sirve para insertarlo en la línea de la regla; si no, el motivo en criollo."""
    t = str(texto or "")
    if not t.strip():
        return "está vacía"
    if "\n" in t.strip() or "\r" in t.strip():
        return "tiene más de una línea"
    t = unicodedata.normalize("NFC", t.strip())      # la Mac a veces guarda el acento suelto: se junta antes de mirar
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp", "Mn", "Me") for c in t):
        return "trae caracteres invisibles o marcas sueltas"
    if any(c.isalpha() and c not in "ªº" and not unicodedata.name(c, "").startswith("LATIN ") for c in t):
        return "trae letras de otro alfabeto"
    if len(t) > TOPE:
        return "pasa los {} caracteres".format(TOPE)
    plano = unicodedata.normalize("NFKC", t)         # letras de ancho raro y acentos puestos para esquivar el filtro
    pelado = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    for r, motivo in PROHIBIDO + AFLOJA:
        if any(r.search(v) for v in (t, plano, pelado)):
            return motivo
    return ""


def revisar(n: int, texto) -> str:
    """Lo mismo, mirando también qué regla es."""
    if int(n) in SIN_EXCEPCION:
        return "la regla {} es de seguridad y no admite excepciones".format(int(n))
    return revisar_texto(texto)


def _leer(p: Path) -> dict:
    """Campos del archivo. ValueError con el motivo si no se puede usar."""
    if p.is_symlink() or not p.is_file():
        raise ValueError("no es un archivo común")
    with open(str(p), "rb") as f:
        crudo = f.read(TOPE_ARCHIVO + 1)
    if len(crudo) > TOPE_ARCHIVO:
        raise ValueError("es demasiado largo")
    try:
        t = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("no está en UTF-8")
    d = {}
    for l in t.splitlines():
        if not l.strip() or l.startswith("#"):
            continue
        m = re.match(r"^(regla|titulo|huella|pedido|fecha|texto)\s*:\s*(.*?)\s*$", l)
        if not m or m.group(1) in d:
            raise ValueError("está mal formado")
        d[m.group(1)] = m.group(2)
    if not all(d.get(k) for k in ("regla", "titulo", "huella", "texto")):
        raise ValueError("está incompleto")
    return d


def leer_todas(cfg=None, plantilla=None) -> list:
    """Una ficha por archivo: {regla, texto, fecha, pedido, ruta, aplica, espera, motivo, cambio}. No escribe ni falla nunca."""
    if apagadas():
        return []
    try:
        archivos = sorted(carpeta(cfg).glob("regla-*.md"))
    except OSError:
        return []
    generales, out = reglas_generales(plantilla), []
    for p in archivos:
        m = re.match(r"^regla-([1-9][0-9]{0,2})\.md$", p.name)
        e = {"regla": int(m.group(1)) if m else 0, "texto": "", "fecha": "", "pedido": "", "ruta": p, "aplica": False, "espera": False, "motivo": "", "cambio": ""}
        out.append(e)
        try:
            d = _leer(p)
            e.update(texto=d["texto"], fecha=d.get("fecha", ""), pedido=d.get("pedido", ""))
            n = e["regla"]
            if d["regla"] != str(n):
                raise ValueError("el nombre del archivo y la regla no coinciden")
            motivo = revisar(n, d["texto"])
            if motivo:
                raise ValueError(motivo)
            if n not in generales:
                raise ValueError("esa regla ya no existe en el método")
            titulo, linea = generales[n]
            if _normal(d["titulo"]) != titulo:
                otra = [k for k, (t, _) in generales.items() if t == _normal(d["titulo"])]
                raise ValueError("el número {} hoy es otra regla; la tuya ahora es la {}".format(n, otra[0]) if otra else
                                 "cambió el título de la regla {}: releela y volvé a pedir la excepción si sigue sirviendo".format(n))
            vale, motivo = permiso(n, titulo, d["texto"], d.get("pedido", ""), cfg)
            if not vale:
                e["espera"] = True
                raise ValueError(motivo if d.get("pedido") else motivo + "; todavía no está pedida")
            e["aplica"] = True
            if d["huella"] != huella(linea):
                e["cambio"] = huella(linea)
        except (ValueError, OSError) as x:
            e["motivo"] = str(x) if isinstance(x, ValueError) else "no se pudo leer"
    return out


def excepcion(n: int, cfg=None, plantilla=None) -> str:
    """El texto de la excepción vigente a la regla n, o ''. La única puerta para todo programa que cita una regla."""
    try:
        for e in leer_todas(cfg, plantilla):
            if e["regla"] == int(n) and e["aplica"]:
                return e["texto"]
    except Exception:
        pass
    return ""


def cierre(n: int) -> str:
    propias = "; ".join(s for _, s in SEGURIDAD.get(int(n), []))
    estilo = ". " + SOLO_ESTILO if int(n) in permitidas()["estilo"] else ""
    return CIERRE + (": " + propias if propias else "") + estilo + ".)"


def corta(n: int, cfg=None) -> str:
    """La excepción a la regla n para un recordatorio de una línea, con el límite dicho; '' si no hay."""
    e = excepcion(n, cfg)
    return " Salvo, en tu caso: " + e.rstrip(".") + " (nunca sobre claves, datos de personas, plata, lo irreversible ni otra regla)." if e else ""


def con_excepcion(linea: str, n: int, texto: str) -> str:
    return linea.rstrip() + MARCA + texto.strip().rstrip(".") + "." + cierre(n)


def sin_excepcion(linea: str) -> str:
    """La línea general, sin lo que agregó este programa (para comparar contra la plantilla)."""
    return linea.split(MARCA, 1)[0].rstrip() if MARCA in linea else linea


def aplicar(lineas: list, cfg=None, plantilla=None) -> tuple:
    """(líneas con cada excepción en la misma línea de su regla, fichas leídas)."""
    todas = leer_todas(cfg, plantilla)
    vigentes = {e["regla"]: e["texto"] for e in todas if e["aplica"]}
    out = []
    for l in lineas:
        m = REGLA.match(l)
        n = int(m.group(1)) if m else 0
        out.append(con_excepcion(l, n, vigentes[n]) if n in vigentes else l)
    return out, todas


def con_manda(bloque: list, cfg=None, previo=()) -> list:
    """El bloque con la línea MANDA antes de la regla 1, si en esta computadora corresponde."""
    i = next((k for k, l in enumerate(bloque) if REGLA.match(l)), None)
    return bloque if i is None or not manda(cfg, previo) else bloque[:i] + [MANDA, ""] + bloque[i:]


def linea_de_aviso(todas: list) -> str:
    """Una sola línea con las que no se aplicaron (vale la regla general), o ''."""
    malas = [e for e in todas if not e["aplica"]]
    if not malas:
        return ""
    return "Excepciones sin aplicar, vale la regla general: " + " · ".join(
        "{} ({})".format("regla {}".format(e["regla"]) if e["regla"] else "archivo con otro nombre", e["motivo"] or "nombre de archivo inválido") for e in malas[:4]) + (
        " y {} más".format(len(malas) - 4) if len(malas) > 4 else "")


def linea_de_vigentes(todas: list) -> str:
    """Una sola línea con las que sí valen: una excepción nunca se aplica en silencio."""
    n = [str(e["regla"]) for e in todas if e["aplica"]]
    return "Excepciones que valen hoy: regla{} {}.".format("s" if len(n) > 1 else "", ", ".join(n)) if n else ""


# ───────────── ¿esta línea toca un tema del método? (freno al escribir y medición diaria) ─────────────
# Palabras de tema + verbo de orden. No entiende significados: una contradicción dicha con otras palabras se le escapa, y
# algunas coincidencias son inocentes. Por eso nunca prohíbe: pregunta una vez.
_IA_MODELO = r"(?:\b(?:opus|sonnet|haiku|fable|codex|gemini|chatgpt|gpt|perplexity|claude)\b|modelos?\s+(?:de\s+(?:ia|claude)|m[aá]s\s+(?:barat|car|potent|chic|grand)|alto|bajo)|nivel\s+de\s+esfuerzo|\besfuerzo\s+(?:alto|bajo|m[aá]ximo|medio)|\bia\b|qu[eé]\s+ia\b|inteligencia\s+artificial|asistentes?\s+(?:de\s+(?:programaci|ia|otra)|extern))"
_SESION = r"(?:sesi[oó]n(?:es)?(?!\s+(?:de\s+)?(?:fotos?|fotogr|entren|terapia|grabaci|directorio|informativ))|conversaci[oó]n(?:es)?(?!\s+con\s+(?:el|la|los|las|un)\s+(?:client|proveed))|\bhijas?\b|\bchats?\b|otr[oa]s?\s+asistentes?\b)"
TEMAS = {
    1: r"verific|\bqu[eé]\s+prob|algo\s+est[aá]\s+listo|comprob|cheque[aáo]|\bprob[aá](?:r|lo|la)?\b|\btests?\b|pruebas?\s+(?:antes|despu|autom)|de\s+memoria|(?:d[aá]|dar|des)\s+por\s+(?:hecho|terminad)|antes\s+de\s+(?:afirmar|decir)|(?:dec[ií]|decime)\s+.{0,3}(?:listo|ya\s+est[aá]|hecho)|(?:sin|con)\s+(?:correr\s+|hacer\s+)?pruebas",
    2: r"contrase[ñn]|\btokens?\b|\bsecretos?\b|credencial|api.?keys?\b|\.env\b|\bclaves?\s+(?:de\s+(?:acceso|api|usuari|banc|servid)|en\s+el|del?\s+sistema)|\bclaves?\b.{0,50}(?:\bchat\b|pas[aá]|escrib|guard|anot)|revisi[oó]n\s+de\s+seguridad",
    3: r"\bborr[aeáé](?!dor)|(?:env[ií]|public|pag(?:ar|o))\w*.{0,50}(?:mostr|esper|mi\s+s[ií])|elimin[aáe]|antes\s+de\s+(?:enviar|mandar|publicar|pagar|mover|renombrar)|(?:env[ií]|mand|public|pag)\w*.{0,50}(?:\bok\b|aprob|confirm|permiso|autoriz)|(?:\bok\b|aprob|confirm|permiso|autoriz)\w*.{0,50}(?:env[ií]|public|pag(?:ar|o)|mover|renombr|unir|subir)|\bmain\b|irreversible|deshacer|marcha\s+atr[aá]s|visto\s+bueno|(?:no\s+(?:me\s+)?(?:toques|cambies|modifiques|edites)|no\s+se\s+tocan?)\s+.{0,30}(?:ajustes|configuraci|reglas|ficha)|(?:ajustes|configuraci[oó]n|reglas|ficha)\b.{0,30}no\s+se\s+toca",
    4: r"\badul|elogi|halag|\bcr[ií]tic[aáo]|cuestion[aáe]|buena\s+idea|abogado\s+del\s+diablo|(?:dame|darme)\s+la\s+raz[oó]n|objeci[oó]n|objeciones|(?:mis|una|la)\s+ideas?\b.{0,60}(?:agujero|apoy|fall|malas?|buen|suav|frente|aplaud|festej|animame)|(?:apoy|festej|aplaud|felicit|suaviz)\w*.{0,50}ideas?",
    5: r"(?:no\s+(?:me\s+)?|sin\s+|antes\s+de\s+|siempre\s+|prefiero\s+que\s+)(?:pregunt|consult)|pregunt[aá](?:me|r|le)?\b.{0,40}(?:antes|siempre|todo|duda)|hacelo\s+directo|ejecut[aá]\s+directo|no\s+avances|(?:avanz|segu|resolv)\w*.{0,20}sin\s+(?:consult|pregunt)|preguntame|\bpregunte[ns]?\b.{0,20}antes|ante\s+cualquier\s+duda|consultame|ped[ií]me\s+(?:permiso|ok)",
    6: r"(?:al\s+)?(?:arranc|empez|abr|inici|comenz)\w*.{0,30}" + _SESION + r"|(?:numer|titul|prefij|nombr)\w*.{0,40}" + _SESION + "|" + _SESION + r".{0,50}(?:numer|n[uú]mero|titul|t[ií]tulo|prefij|nombr)|\barrancar\b|handoff|traspaso|le[eé]\s+(?:primero|antes).{0,40}(?:ficha|claude\.md|notas?)",
    7: r"(?:cerr|cierr|cierre|termin|finaliz)\w*.{0,50}" + _SESION + "|" + _SESION + r".{0,50}(?:cerr|cierr|archiv|solt|suelt|suelta|esper|trabajando|ejecut|abiert)\w*|reanud|/cerrar|/metodo:cerrar",
    8: r"\bplane[aáo]|plan\s+(?:antes|previo|escrito)|antes\s+de\s+(?:empezar|arrancar|construir|programar).{0,40}\bplan|(?:armar|hacer|escribir|arm[aá]|hac[eé])\w*\s+(?:un|cualquier|el)\s+plan\b(?!\s+de\s+(?:pago|cuotas|ventas|entregas))",
    9: r"(?:decisi[oó]n|decisiones|reglas?|aprendizaj)\w*.{0,50}(?:anot|guard|escrib|registr|document)|(?:anot|guard|escrib|registr|document)\w*.{0,50}(?:decisi[oó]n|decisiones|\breglas?\b|claude\.md)",
    10: r"(?:si|cuando)\s+(?:algo\s+)?(?:fall|sale\s+mal|hay\s+un\s+error|da\s+error)|(?:avis|dec|cont|inform|mostr)\w*.{0,30}\berror(?:es)?\b|\berror(?:es)?\b.{0,40}(?:avis|dec[ií]|tap|ocult|silenci|mencion|segu)|no\s+quiero\s+(?:leer|ver|enterarme).{0,20}(?:fall|error|problema)|(?:si|cuando)\s+(?:un|una|el|la|algo)\s+\w*\s*(?:da|tira|devuelve)\s+error",
    11: r"\bramas?\b(?!\s+del?\s+(?:negocio|rubro|seguro))|worktree|copias?\s+de\s+trabajo|(?:un|otro|mismo|cada)\s+tema.{0,30}" + _SESION + "|" + _SESION + r".{0,40}(?:mism[oa]\s+(?:tema|carpeta|archivo)|un\s+(?:solo\s+)?tema|a\s+la\s+vez|en\s+paralelo)",
    12: r"\balcance\b(?!\s+de\s+(?:la\s+)?(?:marca|campa|publi))|(?:algo|cosas?)\s+de\s+otra\s+[aá]rea|fuera\s+de\s+(?:tu|su)\s+(?:rol|tema|alcance)|(?:no\s+)?(?:toques|tocar|hagas)\s+.{0,20}(?:de\s+)?otr[oa]s?\s+(?:proyecto|carpeta|sesi[oó]n|[aá]rea)|(?:le\s+toca|corresponde|es)\s+(?:a|de)\s+otr[oa]\s+(?:proyecto|carpeta|[aá]rea|sesi[oó]n|conversaci[oó]n)",
    13: r"\bgit\b|agregar.todo|(?:sub|guard)\w*.{0,60}a\s+la\s+fuerza|\bcommit|\bpush\b|\bpull\b|\bgithub\b.{0,40}(?:sub|guard)|(?:sub|guard)\w*.{0,30}\bgithub\b|\brepositorio\b.{0,60}(?:sub|guard|todo)|(?:sub|guard)\w*.{0,60}\brepositorio\b|avis\w*.{0,30}(?:otra|otras)\s+(?:sesi|conversaci)",
    14: r"proyecto\s+nuevo|nuevo\s+proyecto|jefe\s+de\s+proyecto|\bespecialistas?\b.{0,40}(?:proyecto|agente)|equipo\s+de\s+agentes",
    15: r"(?:copi|migr|pas|traslad)\w*\s+.{0,40}(?:archivos?|documentos?|contenidos?|textos?|informaci[oó]n|datos).{0,60}(?:compar|complet|resum|contra|coincid|igual|verific|conte|orig)|mudanza",
    16: r"\bcupo\b|l[ií]mite\s+de\s+uso|\btokens?\s+(?:gast|consum)|(?:gast|consum|ahorr)\w*.{0,30}\btokens?\b|\bconsumo\b.{0,30}(?:claude|ia|plan)|agentes?\s+(?:en\s+paralelo|a\s+la\s+vez|juntos)|(?:varios|muchos|equipos?\s+de)\s+(?:sub)?agentes|(?:cu[aá]nto|queda)\w*\s+.{0,15}(?:\bplan\b|cr[eé]dito|\buso\b).{0,15}(?:queda|antes|libre)|(?:sin|no)\s+(?:consult|mir|import|fij)\w*.{0,20}(?:el\s+)?gasto\b|tareas?\s+(?:largas?|pesadas?)",
    17: r"paso\s+a\s+paso|(?:un|[uú]nico|solo)\s+comando|(?:hacer|haga|hago)\s+(?:algo\s+)?a\s+mano|\bcomandos?\b.{0,40}(?:peg|copi|corr|terminal|yo)|(?:peg|copi|corr)\w*.{0,30}\bcomandos?\b|\bterminal\b.{0,30}(?:yo|me|persona)",
    18: _IA_MODELO,
    19: r"(?:cre|arm|hac|instal|busc|us|agreg)\w*\s+.{0,25}(?:\bskills?\b|\bplugins?\b|\bagentes?\b(?!\s+(?:de\s+(?:viaj|ventas|segur)|inmobil|comerc)))|\bskills?\b|\bhabilidad(?:es)?\s+(?:nueva|de\s+(?:claude|internet|afuera))|(?:baj|instal)\w*\s+.{0,25}(?:de\s+internet|del?\s+(?:un\s+)?repositorio)",
    20: r"(?:abr|lanz|deriv|deleg|us)\w*\s+.{0,25}(?:otra|nueva|aparte|hija)s?.{0,12}" + _SESION + r"|" + _SESION + r"\s+(?:nueva|aparte|separada|hija)|en\s+(?:otra|una)\s+" + _SESION + r"(?:\s+(?:nueva|aparte))?|todo\s+en\s+(?:la\s+misma|una\s+sola|esta)\s+sesi|subagentes?|deleg[aá]",
    21: r"(?:contrat|instal|suscri)\w*\s+.{0,30}(?:servicio|herramienta|programa|aplicaci|app\b|software|hosting)|\bhosting\b|servicio\s+(?:pago|nuevo|externo|en\s+la\s+nube)|(?:mand|sub|pas)\w*.{0,30}datos.{0,30}(?:afuera|extern|terceros|nube)",
    22: r"(?:antes\s+de\s+)?(?:dise[ñn]|constru|arm)\w*\s+.{0,25}(?:pantalla|interfaz|p[aá]gina\s+web|dashboard|tablero|landing|workflow)",
    23: r"disparador|\btareas?\s+autom[aá]tic|(?:corr|ejecut|hac)\w*\s+sol[oa]s?\b|automatizaci[oó]n\w*.{0,40}(?:nuev|cread|anot|registr)|tareas?\s+programadas?",
    24: r"(?:llam[aá]|dec[ií]|trat[aá])(?:me|le|rme)\s+(?:por|de|«|\"|como|se[ñn]or|usted|don\b|doctor|ingenier)|por\s+mi\s+(?:nombre|apellido|apodo)|nombre\s+(?:formal|completo|de\s+pila)\b.{0,40}(?:m[ií]|mail|correo|us|llam)|dirig(?:ite|irte)\s+a\s+m[ií]|trat[aá]me|tute[aá]|\bde\s+usted\b|\bde\s+vos\b",
    25: r"github\s+actions|\bworkflows?\b.{0,30}(?:github|cron|minutos)|\bcron\b|(?:cada|todos\s+los)\s+(?:[0-9]+\s+|cinco\s+|diez\s+)?minutos?\b.{0,60}(?:corr|flujo|autom|robot|proceso)|(?:corr|flujo|autom|robot|proceso)\w*.{0,60}cada\s+(?:[0-9]+\s+|cinco\s+|diez\s+)?minutos?",
    26: r"(?:respuestas?|respond[eé]|contest[aá]|mensajes?\s+tuyos).{0,60}(?:cort|larg|brev|detall|complet|extens|p[aá]rraf|l[ií]nea|vi[ñn]et|lista|tabla|resum|contexto|primero|introducci|explica)|(?:cort|brev|largo|detall|resum|explic)\w*.{0,40}(?:respuestas?|respond|contest)|pr[oó]ximos?\s+pasos?|pasos?\s+siguientes?|primera\s+l[ií]nea|al\s+final\s+.{0,30}resumen|sin\s+(?:vueltas|relleno|introducci)|s[eé]\s+(?:breve|directo|conciso|concreto)",
}
_TEMAS = {n: re.compile(r, re.I) for n, r in TEMAS.items()}
ORDEN = re.compile(
    r"\b(?:siempre|nunca|jam[aá]s|no|sin|solo|s[oó]lo|antes\s+de|despu[eé]s\s+de|al\s+(?:terminar|cerrar|abrir|empezar|arrancar)|hay\s+que|ten[eé]s\s+que|ten[eé]|deb[eé]s?|debe(?:n|r[ií]a)?|"
    r"prefiero|quiero|obligatori[oa]|prohibid[oa]|cada\s+vez|por\s+defecto|primero|cuando|si|cada|todas?|todos?|pod[eé]s|se\s+[a-zñ]{3,}[ae]n?)\b"
    r"|(?<![A-Za-zÁ-úñ])[a-zñ]{2,}(?:á|é|í|alo|ala|ame|elo|ela|eme|ilo|ime|[aei]le|[aei]les)(?![A-Za-zÁ-úñ])", re.I)


def temas(texto: str) -> list:
    """Números de las reglas cuyo tema toca una regla escrita por la persona. [] si no es una orden o no toca ninguna."""
    t = _normal(str(texto or "")[:TOPE_LINEA])
    if len(t) < 12 or not ORDEN.search(t):
        return []
    return [n for n, r in _TEMAS.items() if r.search(t)]


def _lo_subiria_git(p: Path) -> str:
    """'' solo si es seguro que un respaldo en git de la carpeta de Claude no subiría ese archivo; ante la duda, el motivo."""
    try:      # en Windows, que no se use un `git.exe` plantado en la carpeta actual
        r = subprocess.run(["git", "-C", str(p.parent), "check-ignore", "-q", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=15, env=dict(os.environ, NoDefaultCurrentDirectoryInExePath="1")).returncode
    except (OSError, subprocess.SubprocessError):
        r = None
    if r == 0:
        return ""
    if r == 1:
        return "esa carpeta está en git y no ignora metodo/: sumá «metodo/» a su .gitignore primero"
    real = p.parent.resolve()
    if r in (128, None) and not any(os.path.lexists(str(d / ".git")) for d in [real] + list(real.parents)):
        return ""                            # no es un repositorio, o no hay git ni nada que lo use
    return "no pude comprobar si git subiría ese archivo: revisá que git ande en esa carpeta y reintentá"


def crear_valor(cfg=None, otro=False) -> str:
    """Genera el valor de esta computadora (una vez; con `otro` suma uno, para cambiarlo sin corte). '' o por qué no se pudo."""
    p = ruta_mantiene(cfg)
    if p.is_symlink() or p.parent.is_symlink():
        return "la carpeta o el archivo es un enlace"
    viejos, problema = _leer_valores(cfg)
    if problema:
        return "{} ya está y {}".format(p.name, problema)
    if viejos and not otro:
        return ""
    p.parent.mkdir(parents=True, exist_ok=True)
    motivo = _lo_subiria_git(p)
    if motivo:
        return motivo
    tmp = p.with_name("quien-mantiene-{}.key".format(secrets.token_hex(4)))
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write("\n".join(viejos + [secrets.token_hex(32)]) + "\n")
    os.replace(str(tmp), str(p))
    return ""


def leer_texto(ruta_archivo, tope=4000) -> str:
    """El texto que alguien escribió en un archivo. Así nunca viaja en un comando: entre comillas dobles, la terminal ejecuta lo que
    traiga adentro antes de que ningún programa lo pueda revisar. ValueError con el motivo si no sirve."""
    largo = "el texto pasa los {} caracteres".format(tope)
    try:
        if not stat.S_ISREG(os.lstat(str(ruta_archivo)).st_mode):
            raise ValueError("no es un archivo común")
        with open(str(ruta_archivo), "rb") as f:
            crudo = f.read(tope * 4 + 1)
        if len(crudo) > tope * 4:             # antes de decodificar y de recortar: lo que no se leyó no puede pasar callado
            raise ValueError(largo)
        t = crudo.decode("utf-8-sig").replace("\r\n", "\n")
    except OSError as e:
        raise ValueError("no pude abrir el archivo ({})".format(type(e).__name__))
    except UnicodeDecodeError:
        raise ValueError("el archivo no está en UTF-8")
    if len(t) > tope:
        raise ValueError(largo)
    if not t.strip():
        raise ValueError("el archivo está vacío")
    return t.strip()


def leer_pedido(ruta_archivo) -> tuple:
    """(regla, código, texto) del pedido tal como lo dejó `excepcion`. ValueError si falta algo, sobra o está repetido."""
    d = {}
    for l in leer_texto(ruta_archivo).split("\n"):
        m = re.match(r"^(regla|pedido|texto):\s*(.*?)\s*$", l)
        if m:
            if m.group(1) in d:
                raise ValueError("«{}» está repetido".format(m.group(1)))
            d[m.group(1)] = m.group(2)
        elif "texto" in d and l.strip():
            raise ValueError("hay algo escrito después del texto")
    if not re.match(r"^[0-9]{1,3}\Z", d.get("regla", "")) or not d.get("texto"):
        raise ValueError("falta la regla o el texto")
    if not CODIGO.match(d.get("pedido", "")):
        raise ValueError("el código del pedido no son 16 caracteres entre 0-9 y a-f")
    return int(d["regla"]), d["pedido"], d["texto"]


def main(argv=None) -> int:
    """Para quien mantiene el método: lo que se suma a la lista del paquete. No toca la lista ni muestra el valor local."""
    p = argparse.ArgumentParser(description="Huellas para templates/REGLAS-DEL-METODO-EXCEPCIONES.json.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sello", help="muestra el pedido entero y la línea que lo aprueba")
    s.add_argument("--archivo", required=True, help="el pedido, guardado en un archivo: nunca se pega en la terminal")
    s = sub.add_parser("mantiene", help="crea (una vez) el valor de esta computadora y muestra solo su huella, para «computadoras»")
    s.add_argument("--otro", action="store_true", help="suma otro valor, para cambiarlo; después se saca la línea vieja del archivo")
    a = p.parse_args(argv)
    if a.cmd == "mantiene":
        motivo = crear_valor(otro=a.otro)
        if motivo:
            print("No se creó: {} ✗".format(motivo))
            return 2
        en_paquete = permitidas()["computadoras"]
        for h in sorted(huellas_locales()):
            print("{} · {}".format(h, "ya está en el paquete instalado ✓" if h in en_paquete else "falta sumarla a «computadoras»"))
        return 0
    generales = reglas_generales()
    try:
        regla, pedido, texto = leer_pedido(a.archivo)
        motivo = revisar(regla, texto) or ("" if regla in generales else "esa regla no existe")
    except ValueError as e:
        motivo = str(e)
    if motivo:
        print("No se puede aprobar: {} ✗".format(motivo))
        return 2
    titulo, linea = generales[regla]
    if regla in permitidas()["estilo"]:
        print(AVISO_ESTILO.format(regla) + "\n")
    print("Leelo entero antes de aprobar (el filtro busca palabras, no entiende qué pide):\n\n{}\n\nSi lo aprobás, sumá esta línea a "
          "«aprobadas»; para retirarlo, sacala:".format(con_excepcion(linea, regla, texto)))
    print(json.dumps({"regla": regla, "sello": sello(regla, titulo, texto, pedido)}))
    return 0


if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):
        try:
            _f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
