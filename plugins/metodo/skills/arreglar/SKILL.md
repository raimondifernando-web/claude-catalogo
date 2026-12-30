---
name: arreglar
description: "Arregla un error con pruebas y no acepta un «ya está arreglado» sin verlo funcionar. Usala cuando digan «arreglá esto», «no funciona», «sigue roto», «me dijo que ya está», «verificá que quedó» o cuando un arreglo se intentó varias veces sin éxito. Reproduce la falla, busca la causa, cambia lo mínimo y prueba el mismo caso."
---

# /metodo:arreglar — Arreglar con evidencia

**Un arreglo sin prueba no existe.** Es la regla 1 del método (verificar antes de afirmar) llevada a los errores.

**Disparador:** por intención (las frases de la descripción).

## El ciclo, sin saltear pasos
1. **Reproducir antes de tocar nada.** Conseguí la falla a la vista: la orden que falla, el mensaje, la pantalla, el número errado. Guardá cómo la reprodujiste: es la prueba del paso 4. Si reproducirla manda mensajes, cobra, borra o gasta, usá datos de prueba o pedí el sí. Si no la podés reproducir, investigá hasta lograrlo o hasta demostrar que ya no pasa y por qué pasaba.
2. **Encontrar la causa, no el síntoma.** Completá la frase «falla X porque Y», con evidencia a favor y en contra. Donde el error aparece rara vez es donde nace.
3. **Cambiar lo mínimo** que corrige la causa. Nada de «ya que estoy»: lo que viste de más se anota aparte. Sin claves en el cambio (regla 2).
4. **Probar el mismo caso del paso 1**, y además que lo de al lado siga andando. «Debería funcionar» no vale: o corriste la prueba y mostrás el resultado, o decís «arreglo sin verificar».
5. **Contarlo en tres partes:** causa → cambio → prueba y resultado. A la persona, en palabras simples.

## Cuando otro dice «ya está»
Otra sesión, un ayudante u otra IA cuentan su versión; no es la prueba.
1. Pedí o armá la prueba, no la explicación. Si la respuesta es texto sin nada que correr o mirar, no está verificado.
2. Correla vos, con el caso que falló al principio y no con uno parecido.
3. Si falla, devolvelo con el resultado: «la prueba X da Y, sigue roto».

## Regla de los tres intentos
Si tres arreglos seguidos del mismo error fallaron, **dejá de emparchar**: el diagnóstico está mal. Volvé al paso 2 con otra mirada (un ayudante que no participó, varias causas posibles compitiendo) o preguntate si el error está en esa pieza.

## Antes de decir «no me pasa»
- **Caché:** una skill o un ayudante editado rige en la sesión siguiente; un hook, después de cerrar y abrir la app.
- **Copias de trabajo:** el archivo puede estar bien en tu copia y mal en la que usa el programa que corre solo.
- **Publicaciones:** cambiar una variable del servicio donde está tu página suele pedir publicar de nuevo.
- **Automatizaciones:** un flujo editado no siempre rige hasta activarlo; guardar no es probar.
- **Claves:** se verifica si funcionan, nunca se muestran.
