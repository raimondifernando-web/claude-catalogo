#!/usr/bin/env python3
"""_aparte.py — corre los archivos de prueba más pesados en procesos aparte, a la par del resto.

Disparador: encadenado — lo usan las pruebas que terminan con `load_tests = aparte(__file__)` cuando corre el paquete entero
(`python -m unittest discover -s plugins/metodo/scripts/tests`). Con un solo archivo (`-p test_x.py`) no hace nada: corre como siempre.

Por qué existe (2026-12-23): de a una, las pruebas pasaron los 15 minutos que GitHub le da a Windows. Casi todo ese tiempo es esperar a git.

Cómo: el paquete abre UN proceso (el repartidor) antes de correr la primera prueba y le pasa los archivos; el repartidor los corre de a pocos,
cada uno en su proceso, y deja los resultados en una carpeta. Es un proceso y no un hilo porque hay pruebas que cambian el entorno, la carpeta
actual o `subprocess` mientras corren, y eso no puede tocar a las demás.

Ninguna prueba se pierde: el paquete muestra cada una con su nombre y el resultado que dejó su proceso. Una falla nunca se pisa. Si el proceso
no llegó al final, terminó mal sin decir por qué o no dejó resultado de una prueba, eso es una FALLA, con la última prueba que arrancó.
"""
import atexit
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EN_LA_HIJA = "METODO_PRUEBAS_APARTE"
TOPE = 600   # segundos por archivo: más que eso es un cuelgue, y conviene que diga dónde antes de que GitHub corte todo
A_LA_VEZ = max(1, min(3, (os.cpu_count() or 2) - 1))
GRAVEDAD = {"ok": 0, "salteada": 1, "falla": 2}


def _sumar(dic, clave, estado, detalle):
    """Se queda con lo más grave: una falla no la tapa ni un salteo ni una prueba repetida que después salió bien."""
    if clave not in dic or GRAVEDAD[estado] > GRAVEDAD[dic[clave][0]]:
        dic[clave] = (estado, detalle)


# ---------------------------------------------------------------- en la hija: corre un archivo y anota cada resultado

class Registro(unittest.TextTestResult):
    salida = None

    def anotar(self, **d):
        self.salida.write(json.dumps(d) + "\n")
        self.salida.flush()

    def _estado(self, prueba, estado, detalle=""):
        prueba = getattr(prueba, "test_case", prueba)   # un subTest cuenta para su prueba
        if isinstance(prueba, unittest.TestCase):
            _sumar(self._ahora, prueba.id(), estado, detalle)
        else:   # setUpClass, tearDownClass, setUpModule…: no es una prueba, vale para toda su clase o su archivo
            m = re.search(r"\(([\w.]+)\)", prueba.id())
            self.anotar(grupo=m.group(1) if m else "", estado=estado, detalle=detalle)

    def startTestRun(self):
        self._ahora = {}
        super().startTestRun()

    def startTest(self, test):
        self.anotar(empieza=test.id())
        super().startTest(test)

    def stopTest(self, test):
        estado, detalle = self._ahora.pop(test.id(), ("falla", "terminó sin resultado"))
        self.anotar(id=test.id(), estado=estado, detalle=detalle)
        super().stopTest(test)

    def addSuccess(self, test):
        self._estado(test, "ok")
        super().addSuccess(test)

    def addExpectedFailure(self, test, err):
        self._estado(test, "ok")
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self._estado(test, "falla", "pasó una prueba que se esperaba que fallara")
        super().addUnexpectedSuccess(test)

    def addSkip(self, test, reason):
        self._estado(test, "salteada", reason)
        super().addSkip(test, reason)

    def addFailure(self, test, err):
        self._estado(test, "falla", self._exc_info_to_string(err, test))
        super().addFailure(test, err)

    def addError(self, test, err):
        self._estado(test, "falla", self._exc_info_to_string(err, test) if isinstance(test, unittest.TestCase) else repr(err[1]))
        super().addError(test, err)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self._estado(test, "falla", f"{subtest}\n{self._exc_info_to_string(err, test)}")
        super().addSubTest(test, subtest, err)


def hija(archivo, resultado):
    archivo = Path(archivo)
    suite = unittest.defaultTestLoader.discover(str(archivo.parent), pattern=archivo.name)
    os.environ.pop(EN_LA_HIJA, None)   # las pruebas ven el mismo entorno que siempre
    with open(resultado, "w", encoding="utf-8") as f:
        Registro.salida = f
        r = unittest.TextTestRunner(verbosity=2, resultclass=Registro).run(suite)
        r.anotar(fin=r.wasSuccessful())
    return 0 if r.wasSuccessful() else 1


# ---------------------------------------------------------------- el repartidor: recibe archivos y los corre de a pocos

def _matar(p):
    """El proceso y lo que haya lanzado."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass


def repartidor(carpeta):
    """Lee de la entrada un pedido por renglón. Cuando la entrada se cierra (el paquete terminó o lo cortaron) mata lo que quede y se va."""
    carpeta, turnos = Path(carpeta), threading.Semaphore(A_LA_VEZ)
    vivos, candado, cerrando = set(), threading.Lock(), threading.Event()   # el candado: que al cerrar no quede uno arrancando sin anotar

    def correr(n, archivo, tope):
        final = {"codigo": "no pudo arrancar", "segundos": 0}
        with turnos:
            t0 = time.monotonic()
            try:
                (carpeta / f"{n}.entrada").touch()   # un archivo vacío y no DEVNULL: Windows dice que DEVNULL es una terminal
                with open(carpeta / f"{n}.pantalla", "wb") as pantalla, open(carpeta / f"{n}.entrada", "rb") as entrada:
                    with candado:
                        if cerrando.is_set():
                            return
                        p = subprocess.Popen([sys.executable, str(AQUI / "_aparte.py"), "hija", archivo, str(carpeta / f"{n}.resultado")],
                                             stdin=entrada, stdout=pantalla, stderr=subprocess.STDOUT,
                                             env={**os.environ, EN_LA_HIJA: "1"}, start_new_session=True)
                        vivos.add(p)
                    try:
                        final["codigo"] = p.wait(tope)
                    except subprocess.TimeoutExpired:
                        _matar(p)
                        p.wait()
                        final["codigo"] = f"cortado a los {tope} segundos"
                    finally:
                        with candado:
                            vivos.discard(p)
            except Exception as e:   # queda dicho en el final: sin resultados, cada prueba de este archivo falla con este motivo
                final["codigo"] = f"no pudo correr: {e!r}"
            final["segundos"] = round(time.monotonic() - t0, 1)
        try:
            (carpeta / f"{n}.tmp").write_text(json.dumps(final), encoding="utf-8")
            os.replace(carpeta / f"{n}.tmp", carpeta / f"{n}.final")
        except OSError:
            if not cerrando.is_set():   # sin dónde dejar el final, el paquete esperaría para siempre: cortado, da falla
                os._exit(1)

    hilos = []
    for renglon in sys.stdin:
        hilos.append(threading.Thread(target=correr, args=json.loads(renglon), daemon=True))
        hilos[-1].start()
    with candado:
        cerrando.set()
        quedan = list(vivos)
    for p in quedan:
        _matar(p)
        p.wait()
    for h in hilos:   # que suelten sus archivos: Windows no deja borrar uno abierto
        h.join(5)
    shutil.rmtree(carpeta, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0)


# ---------------------------------------------------------------- en el paquete: pide y después muestra cada resultado

class Reparto:
    """El repartidor, visto desde el paquete. Arranca al pedir el primer archivo (antes de que corra ninguna prueba)."""

    def __init__(self):
        self.carpeta = Path(tempfile.mkdtemp(prefix="pruebas-aparte-"))
        self.p = subprocess.Popen([sys.executable, str(AQUI / "_aparte.py"), "repartidor", str(self.carpeta)], stdin=subprocess.PIPE,
                                  start_new_session=True)
        self.cuantos, self.tiempos = 0, []

    def pedir(self, archivo, tope):
        self.cuantos += 1
        self.p.stdin.write((json.dumps([self.cuantos, str(Path(archivo).resolve()), tope]) + "\n").encode("ascii"))
        self.p.stdin.flush()
        return self.cuantos

    def cerrar(self):
        self.p.stdin.close()
        try:
            self.p.wait(60)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        if self.tiempos:
            print("\nEn procesos aparte: " + " | ".join(self.tiempos), file=sys.stderr, flush=True)


class Archivo:
    """Los resultados de un archivo que corre aparte."""

    def __init__(self, reparto, archivo, pruebas, tope=TOPE):
        self.pedidas = {p.id() for p in pruebas}
        self.nombre, self.reparto = Path(archivo).name, reparto
        self.n = reparto.pedir(archivo, tope)
        self.leido = False

    def _leer(self):
        final = self.reparto.carpeta / f"{self.n}.final"
        while not final.is_file() and self.reparto.p.poll() is None:
            time.sleep(0.05)
        self.leido, self.pruebas, self.grupos, self.ultima, self.fin = True, {}, {}, "ninguna", None
        self.codigo = "el repartidor se cortó"
        if final.is_file():
            d = json.loads(final.read_text(encoding="utf-8"))
            self.codigo = d["codigo"]
            self.reparto.tiempos.append(f"{self.nombre} {d['segundos']} s")
        textos = {}
        for que in ("resultado", "pantalla"):
            ruta = self.reparto.carpeta / f"{self.n}.{que}"
            textos[que] = ruta.read_text(encoding="utf-8", errors="replace") if ruta.is_file() else ""
        self.pantalla = textos["pantalla"][-3000:]
        for linea in textos["resultado"].splitlines():
            try:
                d = json.loads(linea)
            except ValueError:   # el proceso se cortó en medio de un renglón: no hay renglón final y falla todo
                continue
            if "empieza" in d:
                self.ultima = d["empieza"]
            elif "fin" in d:
                self.fin = d["fin"]
            elif "grupo" in d:
                _sumar(self.grupos, d["grupo"], d["estado"], d["detalle"])
            else:
                _sumar(self.pruebas, d["id"], d["estado"], d["detalle"])
        todas = [*self.pruebas.values(), *self.grupos.values()]
        hubo = any(e == "falla" for e, _ in todas)
        # Sano = llegó al final, el código de salida dice lo mismo que el final y, si terminó mal, está anotado qué falló.
        # Y todo lo anotado es de una prueba pedida (o de su clase o su archivo): lo que nadie va a mostrar no se puede perder callado.
        clases = {i.rpartition(".")[0] for i in self.pedidas}
        conocidos = clases | {k.partition(".")[0] for k in clases}
        self.sano = (self.fin is not None and self.codigo == (0 if self.fin else 1) and self.fin == (not hubo)
                     and set(self.pruebas) <= self.pedidas and set(self.grupos) <= conocidos)

    def resultado(self, prueba):
        if not self.leido:
            self._leer()
        clase = prueba.id().rpartition(".")[0]
        grupos = [self.grupos[g] for g in (clase, clase.partition(".")[0]) if g in self.grupos]
        propio = self.pruebas.get(prueba.id())
        for r in (propio, *grupos):
            if r and r[0] == "falla":
                return r
        if not self.sano or not (propio or grupos):
            return "falla", (f"el proceso de {self.nombre} no terminó sano (salida: {self.codigo}), no corrió esta prueba o "
                             f"corrió otras: {sorted(set(self.pruebas) - self.pedidas)[:5]} {sorted(self.grupos)[:5]}. "
                             f"Última que arrancó: {self.ultima}\n{self.pantalla}")
        return propio or grupos[0]


class Eco(unittest.TestCase):
    """Muestra, con el nombre de la prueba original, el resultado que dejó su proceso."""

    def __init__(self, original, archivo):
        super().__init__("runTest")
        self.original, self.archivo = original, archivo

    def id(self):
        return self.original.id()

    def __str__(self):
        return str(self.original)

    def shortDescription(self):
        return self.original.shortDescription()

    def runTest(self):
        estado, detalle = self.archivo.resultado(self.original)
        if estado == "salteada":
            self.skipTest(detalle)
        if estado != "ok":
            self.fail(f"(en su proceso aparte)\n{detalle}")


def una_por_una(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from una_por_una(t)
        else:
            yield t


_reparto = None


def aparte(archivo):
    def load_tests(loader, tests, pattern):
        global _reparto
        # Solo cuando corre el paquete entero: con archivos o pruebas elegidos a mano, o ya adentro de la hija, van como siempre.
        if os.environ.get(EN_LA_HIJA) or pattern != "test*.py" or loader.testNamePatterns:
            return tests
        if _reparto is None:
            _reparto = Reparto()
            atexit.register(_reparto.cerrar)
        pruebas = list(una_por_una(tests))
        pedido = Archivo(_reparto, archivo, pruebas)
        return unittest.TestSuite(Eco(t, pedido) for t in pruebas)
    return load_tests


if __name__ == "__main__":
    sys.exit({"hija": hija, "repartidor": repartidor}[sys.argv[1]](*sys.argv[2:]))
