# paneles

## 0.7.0 — 2026-12-30
**Cada sesión arranca más liviana, en Mac.** Se aplica solo con la actualización; no hay nada que correr y los paneles se ven igual.
- **Qué cambia:** al abrir, Claude recibe la lista de herramientas de tus conectores y la de ayudantes. Antes repetían el nombre del conector o los mismos permisos en cada renglón; ahora van una sola vez. Con muchos conectores, la primera lista queda a menos de la mitad. Claude sigue viendo todos los nombres y todas las explicaciones: nada se apaga.
- **Si algo no encaja,** pasa la lista original, sin tocar.
- **En Windows queda apagado** hasta probarlo en una computadora de verdad. En Mac se apaga con la variable `PANELES_LISTAS=0`.

## 0.6.4 — 2026-12-29
Solo cambia un comentario del código. Los paneles se ven y andan igual.

## 0.6.3 — 2026-12-29
**Los paneles cargan mucho menos tu computadora. Se ven y se actualizan igual (cada 5 segundos).** Se aplica solo con la actualización; no hay nada que correr.
- **Qué cambia:** «Actividad» vuelve a leer un registro solo si cambió (antes releía todos en cada vuelta, en cada sesión abierta) y «Tareas y pendientes» pregunta una sola vez dónde está el proyecto (antes abría varios programas cada 5 segundos). Las listas largas de pendientes se leen muchísimo más rápido.

## 0.6.2 — 2026-12-15
**El porcentaje de contexto de «Uso» ahora coincide con el de la app.** Se aplica solo con la actualización; no hay nada que correr.
- **Qué cambia:** el panel contaba sobre la ventana completa del modelo (1 millón) y la app cuenta hasta el punto en que la sesión se compacta sola, que suele ser menor: con 302 mil tokens uno decía 30 % y la app 66 %. Ahora muestra los dos datos: «302K de 1M · 30 % del total» y «66 % hacia compactar · faltan 155K».
- Si la sesión no tiene un punto de compactación menor que la ventana, queda como antes.

## 0.6.1 — 2026-12-06
**Los saldos que se acaban se ven en un rojo suave.** Se aplica solo con la actualización; no hay nada que correr.
- **Qué cambia:** el saldo con plata sigue en gris; el que se está agotando o está agotado va en un rojo opaco y suave (antes, un rojo y un ámbar fuertes).
- **Va junto con `metodo` 0.79.3,** que hace que la barra compare contra lo cargado y no contra el propio saldo.

## 0.6.0 — 2026-12-04
**«Uso y actividad» muestra los saldos de tus IA de pago por uso y el cupo de Codex.** Se aplica solo con la actualización; no hay nada que correr.
- **Saldos de pago por uso:** Gemini API, OpenRouter, Perplexity y Claude API, cada una con su monto y la edad del dato; la agotada en rojo; lo vencido o sin llave, «sin dato» en gris (nunca un número viejo como actual). De la API de Claude, lo gastado hoy y en el mes y un estimado de lo que queda del crédito anotado.
- **Otras IA:** el cupo de Codex (5 horas y semana) y el de Gemini, si hay datos, con cuándo se renueva.
- Los datos los deja `metodo` (`scripts/saldos-ia.py`, 0.79.0) en la misma carpeta que lee el radar; el panel solo lee, nunca toca llaves. Sin esos archivos, las secciones no aparecen.

## 0.5.6 — 2026-11-27
**«Actividad» ahora muestra bien a los subagentes.** Se aplica solo con la actualización; no hay nada que correr.
- **El Bicho encabeza cada conversación** y todo lo que ella lanza (y lo que lanzan sus subagentes) se dibuja como luciérnaga. Antes, lo que lanzaba la conversación salía como otro Bicho y parecía que no había subagentes.
- **Un subagente reanudado vuelve a verse trabajando.**
- **El estado se corrige contra la lista del motor:** si un aviso se perdió, el panel enciende al que sigue trabajando (también al que espera algo en segundo plano) y apaga al que ya terminó.

## 0.5.5 — 2026-10-27
**El panel de pendientes ya lee los estados cortos que escribe `/cerrar`.** Se aplica solo con la actualización; no hay nada que correr.
- **El problema:** el panel decía «No pude leer bien PENDIENTES.md» en casi todas las listas después de cada cierre. `/metodo:cerrar` y la plantilla escriben «espera dato» y «espera OK», y el panel solo conocía «espera dato de F» y «espera OK de F».
- **Qué cambia:** el panel acepta las dos formas (y también «espera dato de Ana», con cualquier mayúscula) y las muestra igual: ✋ «te llama» y el aviso «Hay N que dependen de vos». La forma corta es la que escribe el método.
- **Para que no vuelva a pasar:** una prueba compara el panel con el chequeo de listas (`pendientes-check.py`) y falla si dejan de aceptar los mismos estados.

## 0.5.4 — 2026-10-17
Retoques al panel «Uso y actividad»:
- **«Actividad» va en una barra de punta a punta** que separa el panel en dos.
- **Más compacto arriba:** sin huecos entre los bloques de Uso, para darle lugar a Actividad.
- **Sin textos repetidos:** el «nada trabajando» de la barra ya no aparece (queda «Nada activo.» en «Ahora»); con agentes corriendo se ve «● N trabajando».

## 0.5.3 — 2026-10-17
- **«Uso» y «Actividad» ahora son un solo panel, «Uso y actividad».** Arriba, lo de siempre (contexto, límites del plan, qué gastó más); abajo, la actividad de agentes, subagentes y skills. `/uso` y `/actividad` abren el mismo panel.
- **El detalle de colores del contexto (los puntitos) ahora se pliega:** arranca cerrado y se abre tocando «Detalle del contexto».
- Pruebas actualizadas (49).

## 0.5.2 — 2026-10-17
Arreglo en «Actividad»: ahora los agentes se ven encendidos mientras trabajan.
- Antes, el panel solo se enteraba de que un agente empezó por un aviso que no le llega a todos (los que lanza una skill o se reanudan con un mensaje terminaban sin haber avisado). Resultado: aparecían recién al terminar, o nunca. Ahora cada vez que un agente empieza un turno o usa una herramienta, el panel lo anota en ese momento y lo muestra en verde (sin preguntar cada tanto). Sigue guardando solo el tipo, nunca el pedido ni la descripción.
- El aviso «terminó» llega cuando el agente entrega su informe, aunque siga trabajando en segundo plano (un caso real: «terminó» a los 12 s y siguió 13 minutos). Ahora, si el agente vuelve a hacer algo después de esa parada, vuelve a verde hasta la parada final.
- Un agente anotado dos veces cuenta una sola. Pruebas nuevas (49 en total).

## 0.5.1 — 2026-10-16
Arreglo de seguridad: el panel único de 0.5.0 había perdido tres protecciones de 0.3.1/0.4.0.
- **git no ejecuta nada de la carpeta ajena.** Todas las llamadas a `git` vuelven a apagar `core.fsmonitor` y `core.untrackedCache` y a no tomar bloqueos opcionales. Sin esto, un repositorio ajeno con `core.fsmonitor=<comando>` ejecutaba ese comando en tu Mac al abrir el panel.
- **No sube a carpetas madre.** Busca la lista solo en la carpeta de la sesión y en la raíz de su repo, no en 3 niveles más arriba (podía mostrar la de otro proyecto o cliente).
- **Topes de tamaño.** Un `PENDIENTES.md` de más de 300.000 caracteres se corta, se leen como máximo 500 filas y 200 tareas: un archivo enorme ya no cuelga el panel.
- Pruebas nuevas para cada una (47 en total).

## 0.5.0 — 2026-10-16
- **Un solo panel, «Tareas y pendientes», en lugar de «Pendientes» y «Tareas».** Arriba, «ESTA SESIÓN» (las tareas de la sesión, con `.claude/tareas.json` o lo que la sesión anota); abajo, «PENDIENTES QUE ARRASTRAMOS» (`.claude/PENDIENTES.md`: prioridad 1 abierta, 2 y 3 plegadas). Lo que está en las dos listas se marca «en sesión» abajo; no se esconde. Se abre con `/tareas` (y `/pendientes`).
- Símbolos: ○ por hacer · ◐ en curso · ✋ espera algo tuyo · ✅ hecho · › / ⌄ detalle · ↳ espera a la de arriba.
- Tocar un pendiente despliega su detalle (de qué depende, qué desbloquea, esfuerzo, quién). Los «Cambios» salen de comparar con la versión anterior en git (solo lectura).
- Uso y Actividad no cambian. Si ya tenías abiertos los paneles viejos, se reemplazan solos al empezar una sesión nueva.
- Probado con 44 pruebas automáticas.

## 0.4.0 — 2026-10-16
- **Cuarto panel, «Actividad»** (`/actividad`): ves qué agente, subagente o skill se activó, a quién llamó cada uno y cuáles están trabajando ahora. Árbol por sesión: cada skill cuelga del agente que la usó y cada subagente de quien lo lanzó. El agente se dibuja como un Bicho, el subagente como una luciérnaga y la skill como una hoja de archivo (son instrucciones); verde y animado = trabajando, gris = terminó. En la terminal se ven como símbolos de texto.
- **Qué guarda (único panel que escribe):** un archivo por día y por sesión en `<carpeta de Claude>/actividad/` con tipo, nombre, hora, id corto de sesión y carpeta. Nunca el pedido, la descripción ni los argumentos. No manda nada afuera. Se registra solo, sin que nadie corra nada.
- Los paneles de Uso, Pendientes y Tareas no cambian.

## 0.3.1 — 2026-10-15
- **Pendientes y Tareas ya no suben a carpetas de afuera de tu repositorio.** Buscaban la lista hasta 3 carpetas más arriba y podían mostrar la de otro proyecto. Ahora miran solo la carpeta de la sesión y la raíz de su repo.

## 0.3.0 — 2026-10-14
Los tres paneles quedan iguales a los de Fernando.
- **Tareas ya no queda vacío.** Solo se actualizaba con un reloj interno que en la app puede no latir; ahora también se actualiza con cada mensaje y al terminar cada turno.
- **Los tres paneles se abren con tu mensaje.** Un panel que se abre solo no se dibuja en ventanas angostas; el que se abre como respuesta a tu mensaje, sí. Si cerrás un panel a mano, no se vuelve a abrir solo hasta que lo pidas con su comando (`/uso`, `/pendientes`, `/tareas`).
- **Carpeta que cambia.** Si la sesión quedó en una subcarpeta, Pendientes y Tareas buscan la lista en las carpetas de arriba (hasta 3 niveles) y el panel dice «Lista de <carpeta>».
- **Panel que no se vacía.** Si la app reinicia sus valores (otra sesión, /clear), los paneles se vuelven a llenar solos.
- **Uso y errores.** Si una lectura falla al arrancar, el panel igual se abre; un error al actualizar Pendientes ya no deja avisos sueltos.
- Probado con pruebas automáticas (41); falta confirmarlo abriendo una sesión nueva.

## 0.2.1 — 2026-10-11
- **El panel Tareas se arma solo.** Además de lo que anota la sesión, muestra lo que sale de `.claude/PENDIENTES.md` y de git: lo que está «en curso» (▶), lo urgente (prioridad 1) y lo nuevo de esta semana (○), y lo que se cerró desde la versión anterior del archivo, hasta 2 días atrás (✓ tachado). Si la misma tarea está también en `tareas.json`, manda PENDIENTES. Sin lista de pendientes, el panel funciona como antes. Nadie tiene que acordarse de actualizarlo.

## 0.2.0 — 2026-10-11
- Tercer panel, **Tareas**: las tareas de la sesión en vivo (lo hecho se tacha). Se alimenta de lo que la sesión anota con sus herramientas de tareas, o de `.claude/tareas.json` de la carpeta si existe. Se abre solo y con `/tareas`.
- Arreglo: los paneles podían nacer vacíos al abrir una sesión nueva (se arreglaban solos recién cuando cambiaba el archivo). Ahora cada sesión empieza de cero. Probable causa, no reproducida en las pruebas automáticas: confirmar abriendo una sesión nueva.

## 0.1.0 — 2026-10-10
- Primera versión. Dos paneles a la derecha de la app, que se abren solos al empezar una sesión:
  - **Uso**: cuánto contexto llevás gastado (partido por categoría), cuánto te queda del cupo del plan y qué comando gastó más en la sesión. Se abre también con `/uso`.
  - **Pendientes**: la lista de `.claude/PENDIENTES.md` de la carpeta donde trabajás (o de la raíz de su repo): lo que va ya, lo de esta semana, los cambios y la próxima fecha. Se abre también con `/pendientes`. Si la carpeta no tiene lista, lo dice en castellano.
- Solo leen: no escriben archivos ni mandan nada a internet.
