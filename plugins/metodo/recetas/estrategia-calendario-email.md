---
name: estrategia-calendario-email
triggers: estrategia calendario email mail newsletter boletin ciclo vida lifecycle segmentacion segmentos cadencia frecuencia retencion recompra carrito abandono bienvenida reactivacion b2b b2c medicion
---
# Receta: estrategia y calendario de email (a empresas y a consumidores)

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran al arrancar un trabajo de estrategia o calendario de email.

Los subagentes no heredan las skills: nombralas en cada pedido. Usá las piezas que tengas instaladas; si falta una, decilo en una línea y seguí.

Orden de trabajo (cada paso deja un archivo antes de pasar al siguiente):

| # | Paso | Piezas | Salida |
|---|---|---|---|
| 1 | **Diagnóstico:** qué se manda hoy, a quién y con qué resultado | skills `analytics`, `campaign-analytics`, `customer-research`; agentes `data-analyst`, `marketing-analyst` | tabla de envíos de los últimos 90 días y qué se mide hoy (aperturas, clics, ventas atribuidas) |
| 2 | **Segmentos** (lista, comportamiento, empresas o consumidores) | agente `data-analyst`; skill `revops` (venta a empresas) | 5 a 8 segmentos con regla exacta de pertenencia y tamaño medido, nunca estimado |
| 3 | **Ciclo de vida del consumidor:** bienvenida, abandono, post-compra, recompra, reactivación, limpieza | skills `emails`, `ecommerce-email-marketing-builder`, `churn-prevention`; agente `customer-success` | mapa de flujos: disparador, espera, mail, salida |
| 4 | **Cadencia a empresas** (comercios, distribuidores) | skills `cold-email`, `sales-enablement`, `revops` | cantidad de contactos, separación entre ellos, canal (mail o WhatsApp) y regla de salida |
| 5 | **Calendario** (campañas, fechas comerciales, tope de frecuencia) | skills `marketing-ideas`, `content-strategy`; agente `estratega-de-contenido` | calendario de 90 días y tope de envíos por persona por semana |
| 6 | **Textos y diseño** | skills `copywriting`, `copy-editing`, `email-html-mjml`; `humanizalo` para todo lo que sale a un tercero; receta `gif-animado-mail` | piezas listas para mandar una prueba |
| 7 | **Medición** | skills `ab-testing`, `campaign-analytics` | qué se mide por mail y por flujo, prueba A/B con tamaño de muestra e informe mensual |

## Reglas
- **Cada paso con dato verificado:** tamaños de segmento y resultados salen de tu plataforma de envío y de tu sistema de gestión, no de la memoria. Si el dato no está, el paso lo dice.
- **El envío real no es de esta receta:** el último botón lo aprieta una persona.
- **Cifras de referencia** (aperturas, frecuencia) que traigan las skills: sirven como dirección, no como meta.
- **Calendario:** `ecommerce-email-marketing-builder` trae fechas de Estados Unidos. Leé antes su `NOTA-LOCAL.md` y pasalo a las fechas de tu mercado.
