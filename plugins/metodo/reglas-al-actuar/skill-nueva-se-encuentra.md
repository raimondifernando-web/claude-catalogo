---
herramientas: Bash|PowerShell|Write|Edit|MultiEdit
patron: (^|[/\\\s"'])(skills[/\\][^/\\\s"']+[/\\]SKILL\.md|\.claude[/\\]agents[/\\][^\s"']+\.md)|\bclaude\s+plugin\s+(install|enable)\b|\b(cp|mv|ln|rsync|Copy-Item|Move-Item|git\s+clone|unzip|tar|cd)\b[^\n;|&]{0,400}\.claude[/\\](skills|agents)\b
lecturas: pasan
---
Vas a instalar, crear o cambiar una skill o un ayudante. Tenerla instalada no alcanza: si Claude no la encuentra cuando hace falta, es como no tenerla.

1. **La explicación decide.** Claude elige leyendo solo las primeras 300 letras de `description`. Ahí va qué resultado da, con las palabras con que lo pediría una persona, y en qué se distingue de las parecidas. Lo demás, después.
2. **Probala antes de decir «hecho»** (son consultas cortas del plan, un par de minutos). No hace falta reiniciar:
   `CLAUDE_PROJECT_DIR=${CARPETA} python3 "${METODO}/scripts/portero_cobertura.py" '<nombre>'`
   (Windows, desde Git Bash: `py -3` en lugar de `python3`.) Contesta una línea por pieza, ✓ o ✗, y dice qué archivo probó. Prueba lo instalado y lo propio de la carpeta donde lo corrés: si editaste una copia que todavía no está instalada, en el reporte va «no medida».
3. **Si no la encuentra,** mejorá su explicación si es tuya y repetí, dos vueltas como mucho. Si es de otro autor no se toca su archivo: el programa le agrega una explicación en esta computadora. Si sigue sin aparecer, decíselo a la persona.
4. **Un paquete entero** se prueba solo, de a 60 piezas, y avisa al terminar; no lo pruebes a mano.
5. **Esto dice si se encuentra, no si es segura:** lo de afuera se lee entero y se audita antes de instalarlo.
6. **Queda disponible en todas las carpetas.** No propongas limitarla a un proyecto ni apagarla porque «no se usa»: si no se usa, lo primero a mirar es si se encuentra.
7. **Decí cuándo actúa** en una línea que empiece con `Disparador:` (automático · la llama otra pieza · por intención, con las frases · manual a propósito, y por qué). Lo que controla, revisa, respalda o sincroniza nunca queda solo «por intención»: necesita algo que lo lance.

En el reporte va: «la encuentra: sí / no (probado) / no medida».

Disparador: automático — reglas-al-actuar.py la muestra una vez por sesión, justo antes de escribir o instalar la pieza.
