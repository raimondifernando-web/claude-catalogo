---
name: gif-animado-mail
triggers: gif animado animar animacion animaciones mover imagen newsletter mail email boletin mecha bomba movimiento
---
# Receta: GIF animado para mail

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran cuando se pide una imagen animada para un mail.

**Cuándo:** se quiere que UNA imagen del boletín se mueva. No uses `slack-gif-creator` (es para Slack) ni video: en un mail, lo que anima de forma confiable es el GIF.

**Ayudas para el diseño, si las tenés:** `frontend-design`, `estilo-de-marca`; para generar o retocar imágenes, `generate-image` o `image-enhancer`.

**Programas:** hace falta `ffmpeg` y la librería Pillow de Python. Si falta alguno, pedí el sí antes de instalarlo. Pillow va en una copia aparte (con `uv`: `uv run --with pillow python script.py`).

## Criterios
Son reglas prácticas, no límites oficiales de ningún programa de correo. Decide la prueba de envío (paso 5).

| Qué | Regla |
|---|---|
| **Primer fotograma = pieza completa** | Algunas versiones de Outlook de escritorio muestran SOLO el primero. La oferta, el precio y el botón se tienen que entender ahí |
| **Ancho** | 600 px reales. A 1200 px (con `width="600"` en el HTML) se ve más nítido pero pesa bastante más |
| **Peso** | apuntá a menos de 400 KB; tope 1 MB. Con 8 a 12 cuadros, 64 colores y 6 a 8 cuadros por segundo |
| **Repetición** | bucle infinito solo si el movimiento es suave; si no, 2 o 3 vueltas |
| **Texto** | nunca depende de la animación: precio y fechas van también como texto del HTML, y la imagen lleva texto alternativo |

## Pasos
1. **Separar los elementos:** el fondo completo y, aparte, cada cosa que se mueve como PNG con fondo transparente. Si la herramienta de diseño no los separa, recortalos y confirmá el resultado con la persona antes de animar.
2. **Generar los cuadros con Pillow:** un script que, para cada cuadro, pega el fondo, mueve el elemento (por ejemplo, una oscilación de pocos píxeles) y guarda `f00.png`, `f01.png`… El **cuadro 0 es el que verá quien no vea la animación**.
3. **Armar el GIF con paleta propia** (en Windows, desde Git Bash):
```bash
ffmpeg -y -framerate 8 -i f%02d.png -vf "scale=600:-1:flags=lanczos,palettegen=max_colors=64" pal.png
ffmpeg -y -framerate 8 -i f%02d.png -i pal.png -lavfi "scale=600:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5" -loop 0 salida.gif
```
4. **Medir** peso, tamaño y cantidad de cuadros:
```bash
uv run --with pillow python -c "import os;from PIL import Image;g=Image.open('salida.gif');print(os.path.getsize('salida.gif')//1024,'KB',g.size,g.n_frames)"
```
Si se pasa: bajá a 48 colores, achicá a 560 px o quitá cuadros. `gifsicle -O3 --lossy=80` también ayuda, si está instalado.

5. **Probar de verdad:** mandá una prueba a una casilla propia y miralá en Gmail (web y celular) y, si podés, en Outlook. El primer cuadro tiene que verse bien sin animación.
6. **En el HTML:** `<img src="…/salida.gif" width="600" alt="texto con la oferta">`.

## Lo que NO se afirma
Ningún número de arriba es un límite oficial de tu plataforma de envío, de Gmail ni de Outlook. Si no lo probaste en alguno, decilo.
