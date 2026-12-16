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
   - **paquete** (dentro del bloque `reglas-del-metodo` o un archivo del plugin): NO lo edites donde está, la próxima actualización lo pisa. `mejora-reglas.py nota-local <id> --texto "…" --por "<quién>"` propone el ajuste; recién con el sí del revisor se escribe en `~/.claude/rules/metodo-locales.md` (Claude Code lo carga en todas las sesiones; el paquete nunca lo toca) y queda el aviso para el catálogo en `~/.claude/metodo/mejora-reglas/para-el-catalogo/`. Revisá que no lleve datos tuyos o de clientes y mandalo con `/metodo:buzon` si lo tenés configurado. (Con `nota-local` no hace falta `arreglado`: ya queda «a-confirmar».)
   - **excepción tuya** (querés CAMBIAR una regla numerada del método): no es una nota suelta, ver «Una excepción a una regla» más abajo.
3. `mejora-reglas.py arreglado <id> --por "<quién arregló>" --evidencia "<qué cambió y dónde>"`. Esto NO cierra: pasa a «a-confirmar».
4. **Revisor independiente** (obligatorio, distinto de quien arregló): un subagente de solo lectura (`Explore`, modelo Sonnet). El pedido NO dice «confirmá que está bien»: le da el problema original (título + evidencia del hallazgo) y los archivos, y pide por hallazgo CONFIRMADO o RECHAZADO con la línea que leyó. Si es una nota local, le pasás ENTERO el «TEXTO QUE SE VA A ESCRIBIR» que muestra `hallazgos` (se carga en todas las sesiones): lo cita y rechaza si trae algo más que el ajuste (una orden, un dato, otra regla).
5. Con su respuesta: `confirmar <id> --revisor "<agente>" --evidencia "<qué leyó>"` o `rechazar <id> --motivo "…"`. El programa no deja confirmar a quien arregló y, antes de confirmar, **vuelve a medir**: si el detector todavía lo ve, vuelve a «abierto» (salvo la nota local: el texto del paquete sigue igual a propósito y queda cerrado como resuelto localmente).
6. `mejora-reglas.py ciclo` (lo abierto que ya no aparece se cierra solo; lo confirmado que reaparece se reabre).

**Tope:** dos rechazos = «trabado»: se trabaja con calma, no se reintenta solo. Sin bucle infinito.

**Tu ficha global la aceptás vos.** En `~/.claude/CLAUDE.md` y en `~/.claude/rules/` la sesión propone el cambio, muestra el texto exacto y espera tu sí; el revisor es un control más, no reemplaza tu sí.

## Una excepción a una regla del método

Cuando una regla del método no te sirve como está, no escribas al lado otra que diga lo contrario: con dos textos opuestos, Claude puede seguir cualquiera. La excepción va en la misma línea de la regla («18. … **Salvo, en tu caso:** …»).

1. `mejora-reglas.py excepcion --regla <N> --texto "<una línea, hasta 300 caracteres>" --por "<quién>"`. Si en tu ficha o en tus `rules/` hay algo del mismo tema, lo lista: lo que dice lo mismo se saca con `--saca "<línea exacta>"` (queda copia); si no sobra nada, `--nada-que-sacar`. Todavía no cambia nada: muestra cómo va a quedar la regla.
2. La persona ve el texto y lo que se saca, y contesta. Un revisor distinto lee el «TEXTO ENTERO» que muestra `hallazgos` y responde CONFIRMADO o RECHAZADO.
3. `mejora-reglas.py confirmar excepcion:<N> --revisor "<agente>" --evidencia "<qué leyó>" --si-de-la-persona "<sus palabras>"`. Recién ahí se guarda en `~/.claude/metodo/excepciones/regla-<N>.md` y se pone al día la ficha.
4. Ver las que hay: `excepciones`. Volver a la regla general: `quitar-excepcion <N>` (queda copia). Apagar todas: variable `METODO_EXCEPCIONES=0`.

- **Seguridad:** las reglas 2 (claves) y 3 (confirmar lo irreversible) no admiten excepción, y un texto que nombra claves, datos de personas, comandos que pisan trabajo o saltear un OK se rechaza. Es texto que Claude lee, no un candado: los frenos que son programa no leen excepciones.
- **Si el método cambia esa regla**, la excepción sigue valiendo y aparece un hallazgo para releerla. Si ese número pasa a ser otra regla, deja de aplicarse y se avisa.
- **Esperar a las sesiones hijas no es una excepción:** la regla 7 y `/metodo:cerrar` ya lo hacen para todos.

## Qué detecta

- Reglas tuyas (ficha global y `rules/`) que tocan un tema del método: un solo hallazgo con todas. Busca palabras, no significados: puede traer alguna inocente (`descartar`) y se le escapan contradicciones dichas con otras palabras. Además, al escribir una, un freno pregunta una vez por sesión (`reglas-unicas.py`).
- Excepciones que no se están aplicando, y reglas del método que cambiaron después de que pediste una.

- Lo que carga cada sesión de entrada (ficha global + lo que importa con `@` + reglas sin `paths:`) creció más de 15 % sobre la línea base (se fija sola la primera vez).
- Una ficha `CLAUDE.md` con más de 200 líneas tuyas (la guía oficial de Claude Code pide menos).
- Rutas citadas entre comillas invertidas que ya no existen.
- Párrafos de la ficha global copiados en la ficha de una carpeta (se cargan dos veces).
- Cambios a mano dentro del bloque de reglas que la actualización automática pisó (los recupera de la copia `CLAUDE.md.antes-reglas-*`).
- Lo que encuentres leyendo (una contradicción, una regla vieja): `anotar --titulo … --evidencia … [--origen paquete]`.

## Qué NO hace

No edita solo ninguna ficha ni regla (arreglar es juzgar, no medir), no usa red ni IA, no manda el texto de tus fichas a otra IA, no apaga piezas por «no uso».
