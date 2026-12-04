#!/usr/bin/env python3
"""Contador de gasto de Perplexity: intermediario LOCAL (solo 127.0.0.1) entre el servidor oficial y la API.
Reenvía todo tal cual y anota cuánto costó cada llamada (el servidor oficial no lo muestra; la API sí: usage.cost.total_cost).

Disparador: encadenado — lo lanza `scripts/perplexity-mcp` antes de arrancar el servidor y muere con él.
Prueba de disparo: `bash scripts/tests/probar.sh` (sección contador) y, en uso real, una línea nueva en el registro tras una búsqueda.

Dónde anota: $CEREBRO_HOME/perplexity-gasto.jsonl; si no está definido, ~/.cerebro/ si esa carpeta existe; si no,
${CLAUDE_CONFIG_DIR:-~/.claude}/metodo/perplexity-gasto.jsonl. Una línea por llamada:
  {"ts", "herramienta", "costo_usd" (número o null), "ok"[, "estimado": true]}
herramienta: ask (fast) · reason (medium) · research (high) · low · xhigh · ultra · context · search · otra.
NUNCA anota la pregunta, la respuesta ni la clave (la cabecera Authorization viaja de paso y no se guarda).
Si este programa no arranca, el servidor funciona igual, directo, sin anotar.
Uso: perplexity-gasto-proxy.py --pid N  → imprime «PUERTO <n>» y queda sirviendo; sale cuando el proceso N termina.
"""
import argparse, http.client, json, os, re, ssl, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PRUEBA = os.environ.get("PERPLEXITY_PRUEBA") == "1"  # solo las pruebas pueden cambiar el destino o ir sin cifrar
UPSTREAM = os.environ.get("PERPLEXITY_UPSTREAM", "api.perplexity.ai") if PRUEBA else "api.perplexity.ai"
NIVELES = {"fast": "ask", "medium": "reason", "high": "research", "low": "low", "xhigh": "xhigh", "ultra": "ultra"}
COSTO = re.compile(rb'"total_cost"\s*:\s*([0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?)')
ID = re.compile(rb'"id"\s*:\s*"([A-Za-z0-9_.:-]{1,200})"')
LOCK = threading.Lock()
PENDIENTES = {}  # pedidos en segundo plano: id → herramienta (el costo llega cuando se consulta el resultado terminado)


def ruta_registro():
    if os.environ.get("CEREBRO_HOME"):
        return os.path.join(os.environ["CEREBRO_HOME"], "perplexity-gasto.jsonl")
    cerebro = os.path.expanduser("~/.cerebro")
    if os.path.isdir(cerebro):
        return os.path.join(cerebro, "perplexity-gasto.jsonl")
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return os.path.join(base, "metodo", "perplexity-gasto.jsonl")


def anotar(herramienta, costo, ok, estimado=False):
    reg = {"ts": int(time.time()), "herramienta": herramienta, "costo_usd": costo, "ok": ok}
    if estimado:
        reg["estimado"] = True  # la búsqueda no trae el costo: tarifa publicada (US$5 cada 1.000; US$1 la rápida)
    try:
        ruta = ruta_registro()
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with LOCK:
            fd = os.open(ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(fd, (json.dumps(reg) + "\n").encode())
            finally:
                os.close(fd)
    except OSError:
        pass  # anotar es secundario: nunca debe romper la búsqueda


def _limpia(path):
    return path.split("?", 1)[0].rstrip("/")


def es_agente(path):
    p = _limpia(path)
    return p.endswith("/v1/agent") or p.endswith("/v1/responses")


def id_de_consulta(path):
    """GET /v1/agent/<id> o /v1/responses/<id> → id; si no, None."""
    m = re.search(r"/v1/(?:agent|responses)/([A-Za-z0-9_.:-]+)$", _limpia(path))
    return m.group(1) if m and m.group(1) != "cancel" else None


def herramienta_de(path, cuerpo):
    """Qué herramienta es un POST. None = no es una llamada de pago (cancelar, etc.)."""
    p = _limpia(path)
    if p.endswith("/search") or p.strip("/") == "search":
        return "search"
    if p.endswith("/v1/context"):
        return "context"
    if es_agente(path):
        try:
            d = json.loads(cuerpo)
            nivel = str(d.get("effort") or d.get("preset") or "").split("@", 1)[0]
            return NIVELES.get(nivel, "otra")
        except (ValueError, AttributeError):
            return "otra"
    return None


def en_segundo_plano(cuerpo):
    try:
        return json.loads(cuerpo).get("background") is True
    except (ValueError, AttributeError):
        return False


class Paso(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _reenviar(self):
        try:
            n = max(0, min(int(self.headers.get("Content-Length") or 0), 50_000_000))
        except ValueError:
            n = 0
        cuerpo = self.rfile.read(n) if n else b""
        herr = herramienta_de(self.path, cuerpo) if self.command == "POST" else None
        fondo = bool(herr) and es_agente(self.path) and en_segundo_plano(cuerpo)
        consulta = id_de_consulta(self.path) if self.command == "GET" else None
        cab = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection", "accept-encoding", "content-length")}
        cab["Accept-Encoding"] = "identity"  # sin comprimir: así se puede leer el costo
        cab["Content-Length"] = str(len(cuerpo))
        costo, ok, cabeza, cola = None, False, b"", b""
        try:
            if PRUEBA and os.environ.get("PERPLEXITY_UPSTREAM_PLANO"):  # solo para las pruebas (servidor falso local)
                con = http.client.HTTPConnection(UPSTREAM, timeout=330)
            else:
                con = http.client.HTTPSConnection(UPSTREAM, timeout=330, context=ssl.create_default_context())
            con.request(self.command, self.path, body=cuerpo, headers=cab)
            r = con.getresponse()
            ok = 200 <= r.status < 300
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("transfer-encoding", "connection", "content-length", "content-encoding"):
                    self.send_header(k, v)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            while True:
                trozo = r.read1(8192) if hasattr(r, "read1") else r.read(8192)
                if not trozo:
                    break
                self.wfile.write(b"%x\r\n" % len(trozo) + trozo + b"\r\n")
                self.wfile.flush()
                if len(cabeza) < 2000:
                    cabeza = (cabeza + trozo)[:2000]  # el id del pedido viene al principio
                cola = (cola + trozo)[-6000:]  # el costo viene al final
                m = COSTO.findall(cola)
                if m:
                    costo = float(m[-1])
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            con.close()
        except Exception:
            try:
                self.send_error(502, "contador: no se pudo llegar a Perplexity")
            except Exception:
                pass
        finally:
            if herr and fondo and ok and costo is None:
                m = ID.search(cabeza)
                if m:  # en segundo plano el costo llega al consultar el resultado: se anota ahí, una sola vez
                    with LOCK:
                        PENDIENTES[m.group(1).decode()] = herr
                    return
            if herr:
                est = False
                if herr == "search" and ok and costo is None:
                    costo, est = (0.001 if b'"fast"' in cuerpo else 0.005), True
                anotar(herr, costo, ok, est)
            elif consulta and ok and costo is not None:
                with LOCK:
                    h = PENDIENTES.pop(consulta, None)
                if h:
                    anotar(h, costo, True)

    do_POST = do_GET = do_DELETE = _reenviar


def vigilar(pid, srv):
    while True:
        try:
            os.kill(pid, 0)
        except OSError:
            srv.shutdown()
            return
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Paso)
    srv.daemon_threads = True
    print("PUERTO %d" % srv.server_address[1], flush=True)
    threading.Thread(target=vigilar, args=(a.pid, srv), daemon=True).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
