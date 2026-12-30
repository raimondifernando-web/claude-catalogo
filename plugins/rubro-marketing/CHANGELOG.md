# rubro-marketing

## 0.6.0 — 2026-12-30
**Cuatro guías nuevas para publicidad, contenido y SEO.** Llegan solas con el paquete; no hay nada que correr.
- `meta-ads-analyzer`: por qué rinden como rinden tus campañas de Facebook e Instagram, y qué no conviene pausar. Usa el conector oficial de Meta o un archivo exportado; no pide claves.
- `google-ads-strategist`: palabras clave, anuncios, negativas, pujas y estructura para el buscador de Google.
- `content-pipeline`: de una idea a textos listos para Instagram, LinkedIn, WhatsApp y mail.
- `seo-audit-full`: auditoría de tu sitio comparada con tus competidores, con plan de 90 días.
- `analytics`: al medir con Google, el aviso de cookies ahora cubre los cuatro permisos que Google pide, y los píxeles de anuncios no se disparan si la persona dijo que no.
- Las cuatro recomiendan: ningún cambio en una campaña ni publicación sale sin tu sí.

## 0.5.4 — 2026-12-23
- `achicar-datos-grandes` se ofrece antes de abrir el archivo grande, no después.

## 0.5.3 — 2026-12-22
- **16 skills de marketing al día con su autor:** correo en frío (tamaño de muestra, envíos), cro (simplificar pantallas), lanzamientos (semana de lanzamiento), revops (cuentas del embudo) `sales-enablement` deja de inventar porcentajes y hay arreglos en el resto. Cada cambio se leyó y se auditó. No entraron las versiones nuevas de `ads`, `ai-seo` ni `seo-audit`: agregaban programas o recomendaban productos del autor.

## 0.5.2 — 2026-12-16
- Retoques del instalador de `revisar-perfiles` y `achicar-datos-grandes`: entiende una ruta con varias barras al final, avisa si la carpeta está detrás de un enlace, y en Windows usa rutas que funcionan con cualquier configuración de Git.

## 0.5.1 — 2026-12-15
**`revisar-perfiles` y `achicar-datos-grandes`, preparadas para Windows.** Se instalan con el Python de tu computadora, verificando cada archivo. Falta la prueba completa en una Windows de verdad.
- Si la instalación se corta a la mitad, la próxima vez se rehace entera. Por eso, la primera vez después de esta versión vuelven a instalarse solas o te dan el comando, también en Mac.
- **El instalador nunca vacía una carpeta que no creó él.** Si le indicás una que ya existe y tiene algo, o si en la suya hay cosas tuyas, se niega, te lo explica y no toca nada. Tampoco acepta rutas con `..`.
- `achicar-datos-grandes` usa siempre su carpeta (`~/.cache/headroom`). La variable `HEADROOM_VENV` se fue: instalaba en otra carpeta que el programa después no miraba.
- Los agentes ya no nombran una carpeta que solo existe en la computadora de tu consultor.

## 0.5.0 — 2026-12-07
- Nueva skill `revisar-perfiles`: dice en qué sitios existe un nombre de usuario (de tu marca, una empresa o un proveedor) y verifica cuenta por cuenta si es de quien se busca (confirmada, posible, de otro), con el porqué. Usa Maigret (MIT) instalado aparte y con versión fija la primera vez que se usa; los resultados quedan en tu computadora y no van a otra IA. Antes de buscar a una persona avisa qué pide la Ley 25.326. No sirve para evaluar candidatos laborales.


## 0.4.2 — 2026-11-27
- Sincronizadas skills desde ~/.claude/skills.


## 0.4.1 — 2026-11-16
- Sincronizadas skills desde ~/.claude/skills.


## 0.4.0 — 2026-10-30
**18 agentes nuevos para vender y comunicar:** `pm-empresa` (jefe general de pyme), `pm-marketing-pyme`, `pm-ventas`, `estratega-de-negocio`, `estratega-de-contenido`, `especialista-cro`, `social-media-manager`, `guardian-de-marca`, `comunicaciones-y-prensa`, `creativo-de-anuncios`, `auditor-de-tracking`, `ecommerce-manager-ar`, `coach-de-discovery`, `redactor-de-propuestas`, `analista-de-pipeline`, `ejecutivo-de-cuentas`, `vendedor-whatsapp-b2b` y `soporte-al-cliente`. Cada uno cita sus fuentes y marca lo que no pudo verificar. Se aplican solos con la actualización.

## 0.3.0 — 2026-10-29
**4 agentes nuevos para vender y retener:** `especialista-seo`, `especialista-paid-media` (propone, no ejecuta cambios sin tu OK), `prospector-outbound` (clientes nuevos con motivo real, sin spam) y `customer-success` (salud de cuentas y prevención de bajas). Cada uno marca lo que no pudo verificar y cita sus fuentes. Se aplican solos con la actualización.

## 0.2.8 — 2026-10-22
**Dos skills nuevas para mails:** `email-html-mjml` (mails en HTML que se ven bien en Gmail y Outlook, armados con MJML) y `ecommerce-email-marketing-builder` (secuencias de mails para tiendas online: bienvenida, carrito abandonado, recompra). Se aplican solas con la actualización.


## 0.2.7 — 2026-10-18
- Sincronizadas skills desde ~/.claude/skills.


## 0.2.6 — 2026-10-11
- `claude-ecom`: ya no tiene la terminal aprobada de antemano (pregunta si la necesita; la skill solo lee y escribe archivos).

## 0.2.5 — 2026-10-08
- `achicar-datos-grandes`: la explicación del formato achicado estaba mal (decía que cada columna trae todos los valores; en realidad `@campo` es un diccionario de valores únicos y cada fila lleva el índice). Corregida en la skill y escrita dentro de cada archivo achicado para que no se lea mal un total.

## 0.2.4 — 2026-10-08
- `achicar-datos-grandes` para instalaciones por plugin: las rutas de los scripts ya no dependen de `~/.claude/skills/`, el instalador encuentra `uv` aunque la app no vea `~/.local/bin` (y si falta dice «corré Poner todo al día»), y todo se instala verificado por hash (`requisitos.txt`).

## 0.2.3 — 2026-10-08
- Skill nueva `achicar-datos-grandes`: cuando una consulta devuelve miles de filas (Ads, tienda, ERP/CRM, logs), las recodifica sin perder ninguna para gastar menos tokens (40-67 % medido en listas de filas; 0 % en código y texto). Usa Headroom 0.40.0 en un entorno aparte, con telemetría apagada y sin conexión propia. La primera vez corre un instalador de un comando.


## 0.2.2 — 2026-10-07
- 5 skills al día con su autor (v2.11.18): `ads`, `ai-seo`, `launch`, `programmatic-seo` y `site-architecture` suman guías nuevas (plataformas para armar sitios, migraciones, revisión antes de lanzar un sitio, WebMCP). Solo texto.

## 0.2.1 — 2026-10-06
- Sincronizadas skills desde ~/.claude/skills.


## 0.2.0 — 2026-10-03
- **Nuevo agente `marketing-analyst`:** mide qué canal te trae clientes, cuánto te cuesta cada uno y dónde conviene poner la plata. Pedile a Claude «que marketing-analyst mire mis campañas».

## 0.1.1 — 2026-10-03
- requisitos.md real (qué necesita cada skill y qué pasa si falta).

## 0.1.0 — 2026-10-03
- Incorporación inicial de skills.
