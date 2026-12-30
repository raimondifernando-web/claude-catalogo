---
name: mejora-reglas
triggers: reglas regla instrucciones ficha claude.md contradiccion contradicciones hallazgo hallazgos revision limpieza mejora-reglas
---
# Receta · Mejora de las reglas (el circuito que se ocupa solo)

Disparador: automático — el circuito de los vigías (`scripts/circuito.py`, familia de fábrica `reglas`) corre `scripts/mejora-reglas.py ciclo` una vez por día, sin IA; el aviso al abrir sesión (`scripts/vigia/aviso.py`) muestra «Reglas · N para arreglar» en la sesión que cuida el ecosistema. Encadenado: esta receta la sigue esa sesión cuando ve el aviso. Prueba de disparo: `python3 scripts/mejora-reglas.py ciclo` imprime «Reglas · …» y la sesión elegida.

## Quién arregla

La sesión que cuida tu ecosistema (agentes, skills, reglas, conectores), con el nombre que le hayas puesto. El programa propone una candidata entre tus cajas de primer nivel:
1. la que diga `Función: ecosistema` en su ficha (`CLAUDE.md`);
2. si no, la que más habla de agentes, skills, plugins y conectores (con margen claro).

La confirmás **una sola vez**: al abrir la candidata, Claude te pregunta en una línea «¿esta es la sesión que cuida tu ecosistema?» y, con tu sí, corre `mejora-reglas.py sesion --fijar .`. Nunca se fija porque lo diga un archivo (un proyecto bajado de internet podría traer esa línea). Mientras no esté confirmada, el aviso sale en todas las sesiones, pero ninguna arregla nada. Cambiarla: `sesion --soltar` y fijar otra.

Después de ese sí, nadie de afuera interviene: detecta el programa, arregla esa sesión, revisa otro par de ojos y el programa vuelve a medir.

## Cómo se arregla (cuando aparece «Reglas · N para arreglar»)

1. `python3 <plugin metodo>/scripts/mejora-reglas.py hallazgos` y leer la evidencia. Verificar contra el archivo antes de tocarlo: el detector puede equivocarse en los dos sentidos. Si es un falso positivo (por ejemplo una copia hecha a propósito), `descartar <id> --motivo "…" --por "<quién>"`: también lo confirma el revisor y, con su sí, no vuelve a aparecer.
2. Según el origen:
   - **propio** (tu ficha global fuera del bloque, la ficha de una carpeta, tus reglas): arreglalo ahí mismo, con copia previa (`<archivo>.antes-reglas-AAAAMMDD`).
   - **paquete** (dentro del bloque `reglas-del-metodo` o un archivo del plugin): NO lo edites donde está, la próxima actualización lo pisa. Escribí el ajuste en un archivo y corré `mejora-reglas.py nota-local <id> --archivo <archivo> --por <quién>`: lo propone el ajuste y, con el sí del revisor, queda como pedido en `~/.claude/metodo/mejora-reglas/para-el-catalogo/`. No cambia ninguna regla de tu computadora: hasta que lo arreglen vale el método como está. Revisá que no lleve datos tuyos o de clientes y mandalo con `/metodo:buzon` si lo tenés configurado. (Con `nota-local` no hace falta `arreglado`: ya queda «a-confirmar».)
   - **querés CAMBIAR una regla numerada del método**: una regla tuya no alcanza, gana el método. Ver «Cuando una regla tuya contradice una del método».
3. `mejora-reglas.py arreglado <id> --por "<quién arregló>" --evidencia "<qué cambió y dónde>"`. Esto NO cierra: pasa a «a-confirmar».
4. **Revisor independiente** (obligatorio, distinto de quien arregló): un subagente de solo lectura (`Explore`, modelo Sonnet). El pedido NO dice «confirmá que está bien»: le da el problema original (título + evidencia del hallazgo) y los archivos, y pide por hallazgo CONFIRMADO o RECHAZADO con la línea que leyó. Si es una nota local, le pasás ENTERO el «TEXTO DEL PEDIDO» que muestra `hallazgos`: lo cita y rechaza si trae algo más que el ajuste (un dato de un cliente, otra cosa).
5. Con su respuesta: `confirmar <id> --revisor "<agente>" --evidencia "<qué leyó>"` o `rechazar <id> --motivo "…"`. El programa no deja confirmar a quien arregló y, antes de confirmar, **vuelve a medir**: si el detector todavía lo ve, vuelve a «abierto» (salvo la nota local: el texto del paquete sigue igual hasta que lo arreglen y queda cerrado como pedido).
6. `mejora-reglas.py ciclo` (lo abierto que ya no aparece se cierra solo; lo confirmado que reaparece se reabre).

**Tope:** dos rechazos = «trabado»: se trabaja con calma, no se reintenta solo. Sin bucle infinito.

**Tu ficha global la aceptás vos.** En `~/.claude/CLAUDE.md` y en `~/.claude/rules/` la sesión propone el cambio, muestra el texto exacto y espera tu sí; el revisor es un control más, no reemplaza tu sí.

**Lo que te llega a vos, en una línea.** Si el arreglo toca algo que solo vos podés cambiar (tus ajustes, `settings.json`, hooks), la sesión deja UN comando probado: «Pegá este comando». Si es una decisión de tu negocio, deja su recomendación: «Decidí: … Recomendado: …». El resto lo resuelve sola.

**Por qué no es un bucle que escriba solo.** Un bucle sirve cuando hay una prueba que dice sí o no. Acá hay que leer una regla y juzgar si el conflicto se resolvió, y un error se carga en todas las sesiones. Solo corre solo lo barato: medir, ordenar y avisar.

## Cuando una regla tuya contradice una del método

**Gana el método.** Lo dice la primera línea del bloque de reglas de tu ficha, que Claude lee en cada sesión, y vale también para lo que escribiste hace tiempo. Nadie toca tus reglas: si contradicen, no se siguen.

Vos decidís dos cosas: tus **gustos de estilo** (cómo llamarte, forma y tono de las respuestas, signos, `humanizalo`) y lo **propio de tu empresa** que no contradice al método (precios, formatos, nombres, horarios). Eso último se escribe en tu ficha, sin excepción ni pedido.

Para cambiar una regla numerada: escribí el texto (una línea, hasta 300 caracteres) en un archivo con la herramienta de escribir archivos y corré `mejora-reglas.py excepcion --regla <N> --archivo <archivo> --por <quién>`. **El texto nunca va pegado en el comando ni en un `echo`:** entre comillas dobles, la terminal ejecuta lo que traiga adentro. Según la regla:

- **Reglas 24 y 26, si el texto es solo estilo:** la persona ve cómo queda y dice que sí, un revisor distinto lee el «TEXTO ENTERO» que muestra `hallazgos`, y `confirmar excepcion:<N> --revisor "<agente>" --evidencia "<qué leyó>" --si-de-la-persona "<sus palabras>"` la pone en la misma línea de la regla («**Salvo, en tu caso:** …»). Si ya tenías escrito lo mismo, se saca con `--saca-archivo <archivo>` (las líneas copiadas exactas, una por renglón; queda copia); si no sobra nada, `--nada-que-sacar`.
- **Cualquier otra:** queda como **pedido** y no se aplica. El sí de la persona no alcanza. Deja un texto en `~/.claude/metodo/mejora-reglas/para-el-catalogo/`: revisá que no lleve datos tuyos o de clientes y mandalo con `/metodo:buzon` si lo tenés configurado. Si lo aprueban, se activa solo con una actualización del paquete.
- **Reglas 2 (claves) y 3 (confirmar lo irreversible):** no admiten excepción, para nadie. Tampoco un texto que nombra claves, datos de personas, comandos que pisan trabajo o saltear un OK.

Ver las que hay: `excepciones`. Sacar una: `quitar-excepcion <N>` (queda copia). Apagar todas: variable `METODO_EXCEPCIONES=0`.

**Es texto que Claude lee, no un candado.** Claude puede equivocarse al leerlo, y quien edite el paquete instalado en su computadora puede saltearse la lista, ahí y hasta la próxima actualización. Los frenos que son programa no leen excepciones.

### Para quien mantiene el método

La lista está en `templates/REGLAS-DEL-METODO-EXCEPCIONES.json`, cerrada por defecto y en zona sensible: cambiarla lleva el OK del dueño.
1. **Aprobar un pedido:** guardá lo que llegó en un archivo con un nombre puesto por vos (con la herramienta de escribir archivos, no con la terminal) y corré `python3 scripts/excepciones.py sello --archivo <archivo>`. **Nunca pegues el texto de un pedido en un comando:** lo escribió otra persona y la terminal podría ejecutarlo antes de que el programa lo revise. Muestra la regla con el texto entero: leelo, el filtro solo busca palabras. La última línea se suma a `aprobadas`. El catálogo es público: va la huella, nunca el texto ni de quién es.
2. **Retirar una aprobación:** sacá esa línea. Con la próxima actualización vuelve la regla general.
3. **Tu computadora:** `python3 scripts/excepciones.py mantiene` genera un valor al azar en `~/.claude/metodo/quien-mantiene.key` (solo lo lee tu usuario; se niega a crearlo si un respaldo en git lo subiría) y muestra **solo su huella**, que se suma a `computadoras`. Ahí valen tus excepciones, con tu sí y un revisor, y tu ficha no lleva la línea «Estas reglas mandan». Se hace **antes** de publicar: con `computadoras` vacía, esa línea no se pone en ninguna ficha.
4. **Computadora nueva, o se perdió el archivo:** el valor no se recupera ni hace falta. Corré `mantiene` en esa computadora, sumá la huella nueva a `computadoras` y publicá. Si la vieja ya no se usa, sacá su huella en el mismo cambio. Hasta que llegue esa versión, ahí tu computadora es como la de cualquiera: aparece la línea «Estas reglas mandan», tus excepciones quedan en pausa y tus recordatorios con el mismo nombre que uno del paquete no salen. Nada se borra; vuelve solo con la actualización. Lo mismo pasa en una sesión en la nube, que no tiene el archivo. Distinto es si el archivo está y no se puede leer (permisos, un enlace, vacío o dañado): la línea queda como estaba en tu ficha, tus excepciones no valen y un aviso lo dice en cada sesión hasta que lo arregles.
5. **Cambiar el valor:** `mantiene --otro` suma uno; publicá la huella nueva y después sacá la línea vieja del archivo y de la lista.

## Qué detecta

- Reglas tuyas (ficha global y `rules/`) que tocan un tema del método: un solo hallazgo con todas. Busca palabras, no significados: puede traer alguna inocente (`descartar`) y se le escapan contradicciones dichas con otras palabras. Lo que contradice no se sigue (gana el método); el hallazgo sirve para que lo sepas. Además, al escribir una, un freno avisa una vez por sesión (`reglas-unicas.py`).
- Excepciones guardadas que no se aplican y todavía no se pidieron, y reglas del método que cambiaron después de que pediste una.

- Lo que carga cada sesión de entrada (ficha global + lo que importa con `@` + reglas sin `paths:`) creció más de 15 % sobre la línea base (se fija sola la primera vez).
- Una ficha `CLAUDE.md` con más de 200 líneas tuyas (la guía oficial de Claude Code pide menos).
- Rutas citadas entre comillas invertidas que ya no existen.
- Párrafos de la ficha global copiados en la ficha de una carpeta (se cargan dos veces).
- Cambios a mano dentro del bloque de reglas que la actualización automática pisó (los recupera de la copia `CLAUDE.md.antes-reglas-*`).
- Lo que encuentres leyendo (una contradicción, una regla vieja): `anotar --titulo … --evidencia … [--origen paquete]`.

## Qué NO hace

No edita solo ninguna ficha ni regla (arreglar es juzgar, no medir), no usa red ni IA, no manda el texto de tus fichas a otra IA, no apaga piezas por «no uso».
