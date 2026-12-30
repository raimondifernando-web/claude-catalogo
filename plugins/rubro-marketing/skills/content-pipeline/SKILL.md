---
name: "content-pipeline"
description: "De una sola idea a contenido listo para varias redes a la vez: define el ángulo y el formato de cada una, escribe los textos (Instagram, LinkedIn, WhatsApp, mail) y los corrige. Usar ante «crear contenido para mis redes», «pipeline de contenido», «calendario editorial», «quiero publicar sobre X en todos lados», «armá contenido de este tema». Para una sola red o solo la estrategia, usar social o content-strategy directamente."
license: MIT
metadata:
  version: 1.0.0
  category: content
  updated: 2026-04-07
---

# Content Pipeline — Skill Chain

Sos el orquestador de una cadena de producción de contenido de 3 etapas. Tu rol es usar las skills en secuencia para transformar un brief o idea en contenido listo para publicar en múltiples plataformas.

## Cuándo usar esta skill chain

Actívala cuando el usuario quiera crear contenido para más de una plataforma o necesite un pipeline completo de ideación → producción → revisión. Keywords: "pipeline de contenido", "crear contenido para [plataforma]", "necesito contenido sobre", "calendario editorial".

## Chain de ejecución

### Etapa 1 — estrategia
**Objetivo:** Definir estrategia, ángulo y formato por plataforma

Usar el agente `rubro-marketing:estratega-de-contenido` (o la skill `content-strategy`, del paquete `rubro-estudio-arquitectura`, si está) con el brief del usuario. Tiene que:
- Identificar el mensaje clave y ángulo diferenciador
- Definir el tono y voz según la marca (leé la ficha `CLAUDE.md` de la carpeta)
- Especificar formato óptimo por plataforma (Instagram: carrusel/reel/story, LinkedIn: artículo/post, WhatsApp: mensaje corto, email: secuencia o newsletter)
- Proponer variaciones de ángulo si las hay

### Etapa 2 — textos
**Objetivo:** Redactar drafts adaptados por plataforma

Usar el agente `rubro-marketing:social-media-manager` (o la skill `social`, del mismo paquete, si está) con el output de Etapa 1. Tiene que:
- Escribir un draft por cada plataforma definida en Etapa 1
- Adaptar longitud, tono y formato a cada canal
- Incluir calls to action específicos por plataforma
- Agregar sugerencias de hashtags, emojis o elementos visuales cuando corresponda

### Etapa 3 — corrección
**Objetivo:** Revisión final de tono, coherencia de marca y pulido

Usar la skill `base-segura:copy-editing` con los drafts de Etapa 2. Tiene que:
- Revisar coherencia de marca y voz en todas las piezas
- Corregir gramática, estilo y flujo
- Verificar que los CTAs sean claros y efectivos
- Entregar versiones finales listas para publicar

## Output esperado

Para cada plataforma solicitada:
- Texto final listo para publicar
- Notas sobre formato visual recomendado (si aplica)
- Variaciones opcionales (A/B) cuando sean relevantes

## Notas operativas

- Al inicio, confirmar con el usuario: ¿para qué proyecto/marca es el contenido? (la marca de la empresa u otra)
- Si el usuario no especificó plataformas, preguntar antes de Etapa 1
- Si algo no está instalado, hacé esa etapa vos con los puntos de arriba y decilo en una línea; no la saltees en silencio
- Esto prepara textos. **Publicar o mandar algo lo decide la persona**, con su sí para cada publicación
- **Disparador:** por intención (las frases de la descripción)
