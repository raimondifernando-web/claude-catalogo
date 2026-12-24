# Revisión de seguridad: robot del radar (PR 243) — 2026-12-24

**Quién revisó:** agente `security-reviewer` (Opus), que no escribió el código. Dos vueltas, solo lectura. Las dos dieron FLAG, sin hallazgos altos. Todo lo señalado se corrigió, salvo lo que figura en «Queda abierto». **Los arreglos de la segunda vuelta los comprobó el autor con pruebas; el revisor no los releyó.**

## Qué encontró y cómo quedó
| Gravedad | Hallazgo | Arreglo |
|---|---|---|
| Medio | Un modelo inventado en una sola fuente se publicaba solo, el mismo día, y nunca bajaba | La misma versión tiene que figurar en models.dev y en OpenRouter |
| Medio | El mismo engaño entraba por `MODELOS.json` a lo que Claude lee al abrir | `_vigente_de_alias` exige las dos fuentes |
| Medio | Nombres, ids, tipos y precios ajenos sin filtrar | Forma y largo limitados; lo raro no entra |
| Bajo | Si fallaba desarmar una unión encolada, no avisaba | Se desarma antes de subir y, si falla, el robot se corta |
| Bajo | Comentarios que ya no eran ciertos y pruebas más angostas que su nombre | Corregidos y ampliadas |

**Verde falso:** el revisor no encontró un camino nuevo. Alguien con permiso de escritura en el repositorio ya podía fabricarlo antes de este PR.

## Prueba de punta a punta (repositorio privado `prueba-robot-radar`)
Misma protección que `main` y mismos permisos. Costo: 19 minutos de Linux, US$0,114.
1. Con un control en rojo: el PR quedó abierto y bloqueado.
2. Con todo en verde: se unió solo. El historial de GitHub muestra el orden: desarmó la unión vieja, subió, encoló y unió.

**Diferencias con el catálogo real:** las pruebas de Mac y Windows se reemplazaron por pasos simples en Linux (ya corren en cada PR), sin relojes, y `zona-sensible` con permiso de lectura, porque un repositorio privado no se lee sin credencial.

## Queda abierto
- **No pausar la protección de `main` con un PR del robot encolado:** GitHub lo une en el acto aunque tenga controles en rojo. Pasó en el repositorio de prueba. Antes hay que correr `gh pr merge <número> --disable-auto`.
- Los filtros limitan la forma del texto ajeno, no su sentido: una frase corta sin símbolos puede pasar como «nombre» de un modelo.
- El encabezado de `estable.yml` dice que todo tarda 48 h. Los datos del radar llegan en el día. No se tocó ese archivo.
- No se corrieron escáneres de dependencias ni de historial: el cambio no suma librerías.
