---
herramientas: mcp__.*__ads_library_search
patron: .
---
# Anuncios de la competencia (Biblioteca de Meta): la lista no alcanza

Disparador: automático — reglas-al-actuar la muestra UNA vez por sesión antes de la primera llamada a `ads_library_search`. Prueba de disparo: en una sesión limpia pedir «mirá qué anuncios corre <marca> en Meta» y ver esta regla antes de la llamada.

El conector de Meta da la **lista** (página, fecha de inicio, enlace y a veces un título), pero en general **no el texto del anuncio, la oferta ni el vencimiento**. Casi siempre se pide justamente eso.

1. **Lista:** `ads_library_search` con `page_ids` (el número sale de `view_all_page_id=` en la dirección de la Biblioteca). Buscar por palabra mezcla revendedores y avisos que no sirven.
2. **Detalle** (texto, cupón, cuotas, desde cuándo circula): abrí la Biblioteca de Meta de esa página en un navegador (el de la app de Claude o Claude in Chrome, si están) y leé la pantalla. Si va a aparecer una ventana en la pantalla de la persona, **preguntale antes y esperá su sí**.
3. Si no podés abrirlo, entregá la lista y decilo: «el texto y las ofertas se ven abriendo el navegador; ¿lo abro?», una sola pregunta.
4. Son anuncios públicos; igual no se recolectan en masa ni se usan para juntar datos de personas. Cifras: solo las que viste en esa lectura.
