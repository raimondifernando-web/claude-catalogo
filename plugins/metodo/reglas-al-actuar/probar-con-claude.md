---
herramientas: Bash|PowerShell
patron: (?<!\.)\bclaude(\.exe|\.cmd)?["']?[ \t,\\](?:"[^"\n]{0,400}"|'[^'\n]{0,400}'|\\\n|[^\n;|&"']){0,300}?(?<=[\s,])["']?(-p|--print)(?![\w-])
lecturas: pasan
---
Vas a abrir otro Claude por programa. Es una sesión de verdad: con lo que tiene conectado puede mandar mensajes, escribir archivos y gastar el cupo de la persona.

1. **Para probar qué skill o ayudante abre con un pedido,** no abras otro Claude: `python3 "${METODO}/scripts/portero_cobertura.py" '<nombre>'` lo mide con consultas cortas, que no pueden tocar nada.
2. **Para otra cosa,** decí qué herramientas SÍ tiene (`--tools`), no cuáles le sacás: sacarle la de escribir no alcanzó, porque escribió por otra. Sumá `--strict-mcp-config` (sin conectores), `--no-session-persistence` y una carpeta de prueba vacía. Los avisos automáticos (hooks) de la persona y de la carpeta corren igual: nunca lo abras parado en un proyecto ajeno.
3. **El gasto se dice antes:** cuántas corridas y hasta qué cupo. Una tanda por vez; dos a la vez se demoran entre sí y ensucian la medida.
4. **La cifra que vale es con pedidos que nadie usó para corregir.** Repetir los mismos hasta que den bien mide la memoria, no el arreglo.
5. **Si algo falla, primero la causa:** mirá qué contestó y qué tenía delante antes de cambiar el texto.
6. **El programa de prueba va al proyecto, con su prueba,** no a la carpeta temporal: ahí se borra al cerrar la app.

Disparador: automático — reglas-al-actuar.py la muestra una vez por sesión, justo antes de abrir otro Claude por programa.
