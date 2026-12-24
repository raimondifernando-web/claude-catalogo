---
herramientas: Bash|PowerShell|Write|Edit|MultiEdit
patron: (wrangler|vercel|netlify|supabase|firebase|fly|railway)(\.exe)?\s+(\S+\s+)*(deploy|publish|up)\b|wrangler\.(toml|jsonc?)$|vercel\.json$|netlify\.toml$|firebase\.json$|fly\.toml$|railway\.(json|toml)$
lecturas: pasan
---
# Antes de publicar en la nube: hacé la cuenta de pedidos contra el límite

Disparador: automático. reglas-al-actuar la muestra UNA vez por sesión, y también a cada ayudante, antes de publicar con `wrangler`, `vercel`, `netlify`, `supabase`, `firebase`, `fly` o `railway`, o de editar su archivo de configuración. Prueba de disparo: en una sesión limpia editar un `wrangler.jsonc` y comprobar que la regla aparece antes del cambio.

Caso de origen: un servicio consultaba 7 páginas cada 5 segundos aunque nadie las usara. Eso da 7 × 17.280 = 120.960 pedidos por día, contra un límite gratis de 100.000, y el servicio quedó caído hasta el día siguiente. Es un error de diseño que una cuenta de 30 segundos evita.

Antes de publicar, en este orden:
1. **Hacé la cuenta.** Para todo lo que se repite solo (consultas cada X segundos, conexiones que se reintentan, tareas programadas, robots), calculá: pedidos por día = cantidad de cosas × (86.400 ÷ segundos entre repeticiones). Ponela al lado del límite del plan (gratis o pago) del servicio que se usa (pedidos, lecturas, escrituras, minutos, ancho de banda). El límite se lee en la página de precios de ese servicio; no lo saques de memoria.
2. **Si la cuenta pasa el 50 % del límite, rediseñá antes de publicar.**
   - Preferí avisos ante un cambio (eventos, webhooks, conexiones abiertas) a consultar cada tanto.
   - Consultá solo mientras alguien está mirando o editando; sin nadie, no se consulta.
   - Alargá el intervalo y esperá cada vez más entre reintentos, con un máximo.
   - Una sola consulta para muchas cosas, no una por cada cosa.
3. **Poné un freno propio** que corte o avise antes de llegar al límite del servicio, para que el servicio no se caiga sin aviso.
4. **Copias de prueba y de trabajo nunca contra producción:** una copia de trabajo, una prueba o un servidor local no apuntan a la base ni al servicio de producción, porque multiplican la cuenta sin que nadie lo note.
5. **Decí la cuenta en el informe** en una línea («X pedidos/día de un límite de Y»). Si el servicio cobra al pasarse, decí también el costo estimado antes de publicar.

Pasar al plan pago no arregla un diseño que repite pedidos sin necesidad: primero el diseño, y el plan pago solo si el uso normal medido lo necesita, con la decisión de la persona.
