---
herramientas: Bash|PowerShell|Write|Edit|MultiEdit|mcp__ccd_session__start_session
patron: \.claude[/\\]settings(\.local)?\.json|enabledPlugins|skillOverrides|skill-doctor|(apagar|achicar|podar|recortar|bajar del tope|solo donde sirve|sin uso|menos usad)[^\n]{0,80}(skill|paquete|plugin|agente|ayudante)
lecturas: pasan
---
Vas a tocar qué skills, paquetes o ayudantes están prendidos, o a encargárselo a otra sesión. Todo lo instalado queda disponible en todas las carpetas:
1. **Toda sesión trabaja sobre cualquier tema** con cualquier skill, paquete o ayudante. En la carpeta de finanzas se puede diseñar; en la de sistemas, escribir un posteo. El límite es el proyecto (regla 12), nunca el tema.
2. **No propongas apagar, achicar, esconder ni repartir piezas por carpeta u oficio.** Si la persona pide apagar una en particular, es su decisión: hacelo.
3. **El uso pasado no es un dato.** Una pieza sin usar suele ser una que Claude no encontró. No lo midas ni lo cites para decidir; `/skill-doctor` y las listas de «nunca usadas» tampoco sirven para eso.
4. **Si no se usa la que corresponde, el arreglo es que Claude la encuentre:** una explicación más clara, o el portero, que elige la pieza de cada pedido. Se prueba con pedidos reales de temas cruzados con la carpeta.
5. Lo único que sale por su cuenta es un duplicado exacto con el mismo nombre.

Disparador: automático — reglas-al-actuar la muestra una vez por sesión, justo antes de tocar qué piezas están prendidas.
