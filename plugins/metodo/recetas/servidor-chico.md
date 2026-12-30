---
name: servidor-chico
triggers: servidor server fastapi sqlite docker compose contenedor uvicorn loopback tailscale respaldo backup cifrado extracto extractos banco bancario pdf lector lectores parser parsers homebanking
---
# Receta: servidor chico propio

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran al arrancar un trabajo de servidor, respaldo o lectura de extractos.

FastAPI, SQLite y Docker para pocas personas de la empresa, con datos reales. Si el servicio es público o de muchos usuarios, no es esta receta: `decisiones-tecnicas` primero.

1. **Red:** el puerto se publica solo en la propia máquina (`"127.0.0.1:8000:8000"`, nunca `"8000:8000"`, que Docker abre a toda la red y puede saltearse el firewall). Adentro del contenedor el servidor escucha en `0.0.0.0`: la protección es cómo se publica. Verificá con `docker ps --format '{{.Ports}}'`. En un servidor alquilado: cero puertos públicos, acceso por una red privada (por ejemplo `tailscale serve`) y Docker Engine 28 o más.
2. **Contenedor:** usuario sin privilegios, `read_only: true` salvo el volumen de datos y un `tmpfs`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, imagen base fijada por su huella y dependencias con versión y hash (`pip install --require-hashes`), auditadas con `pip-audit`. Ningún secreto en la imagen, en el compose ni en el repositorio. Con datos reales: documentación automática apagada, lista de dominios permitidos y política de contenido estricta.
3. **Cifrado, dos capas**
   - Disco: cifrado prendido (FileVault en Mac, `fdesetup status`; en Windows, BitLocker o Cifrado de dispositivo; la edición Home puede no tenerlo: si falta, decilo y no cargues datos reales) y la base fuera del repositorio, con acceso solo para tu usuario. SQLite no cifra sola.
   - Copias: con `age`, clave pública en el servidor y privada con la persona, para que el servidor no pueda descifrar sus respaldos. Pedí el sí antes de instalar `age`. Dos copias de la clave privada, con el lugar anotado: si se pierde, los respaldos no se abren más.
4. **Respaldo:** la copia que trae Python (`Connection.backup`) o `VACUUM INTO`, nunca copiar el archivo en uso. Verificar integridad, empaquetar, cifrar y guardar la huella. Retención corta local y larga en otro lado. Nada sin cifrar sale de la máquina. **Una copia no probada no existe:** programa de restauración desde cero y prueba mensual que corre la persona (es quien tiene la clave), anotada en la ficha del proyecto.
5. **Cambios en la base:** archivos numerados, en orden, cada uno en una transacción y con respaldo previo. En dos pasos (agregar, pasar los datos y recién después quitar), con plan de vuelta.
6. **Lectores de extractos:** uno por banco o plataforma, todos con la misma salida: filas o un error claro, todo o nada, sin descartar ni recortar en silencio. Cada uno se escribe y se prueba contra un extracto **FALSO armado a mano** con el mismo formato. Si cambia el formato, falla y dice qué cambió. Importes en `Decimal`, nunca `float`.
7. **Los extractos reales no salen de tu computadora o de tu servidor propio:** ni a otra IA, ni a un servicio web, ni al chat. Los carga la persona por la pantalla de subida; el agente no los abre. Si un lector falla con uno real, la persona pega solo los títulos de las columnas (sin nombre ni número de cuenta) o 2 o 3 filas inventadas con el mismo formato.
8. **Equipo** (los subagentes no heredan skills: nombralas en su pedido y verificá que las usó): agentes `python-pro` (API y código), `sql-pro` (esquema y cambios), `data-engineer` (lectores). Skills, según toque: `markitdown`, `excel-analysis`; si están, `agent-skills:api-and-interface-design` y `agent-skills:test-driven-development`.
9. **Circuito por etapa:** qué hay que hacer → `/metodo:planear` → implementar con la prueba primero (documentación vigente del conector `context7`, si está) → pruebas → revisión de código (agente `code-reviewer`) → seguridad → probar en el navegador, escritorio y celular.
10. **Revisión antes de cargar datos reales** y después de tocar secretos o servidor: agente `security-reviewer` (pasale los archivos) y `/escala-desarrollo:revision-seguridad`. En etapas con plata, datos o ingreso de usuarios, sumá el agente `critic`.
