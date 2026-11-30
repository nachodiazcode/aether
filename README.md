# Aether

Estudio de motion graphics para escritorio. Describes la toma y se arma la composición: capas, tiempos y curvas. Luego la afinas en el visor y la exportas a MP4. Puedes adjuntar un MP3: suena con Play y se mezcla al exportar.

No abre proyectos `.aep`. No hace tracking, 3D ni plugins de After Effects.

## Abrir

Doble clic en `Aether.app`, o en la terminal:

```bash
cd github-repos/aether
./run.sh
```

La primera vez crea un entorno e instala PySide6.

## IA

Sin configuración usa un director local, dentro de la app. Para usar Grok, crea un archivo `.env` junto al programa:

```bash
XAI_API_KEY=tu_clave
```

La clave no se escribe en el proyecto ni se muestra en pantalla.

## Espacio de trabajo

- Busca y organiza las capas en el panel izquierdo.
- Ajusta la capa seleccionada en **Propiedades** o describe cambios en **Asistente IA**.
- Las plantillas rellenan el mensaje para que puedas revisarlo antes de generar.
- Reproduce debajo del visor; usa **Ver todo** para restablecer el zoom de la línea de tiempo.
- Abre, guarda y exporta MP4 desde la barra superior. Adjunta audio debajo del inspector.

Para comprobar edición, render y exportación: `.venv/bin/python -m aether.selftest`.

## GIF animado · Creative Café

Abre `abrir-creative-cafe.command` para cargar la escena con el GIF de escritura y el audio lofi. Pulsa Espacio para reproducir. El proyecto está en `data/creative-cafe.aether.json`; el bucle dura 4 segundos y se repite durante la composición de 12 segundos.

Puedes importar otros GIF desde **Imagen** o soltarlos sobre el visor. Se reproducen según el cabezal, desde la entrada de la capa, y conservan la animación al exportar a MP4. El GIF no contiene audio; la música se guarda en el proyecto y se mezcla en el MP4.

## Proyecto portátil de alta calidad

**Archivo → Guardar** permite crear un `.aether` con la composición, las imágenes animadas y el audio incluidos. Se abre desde **Abrir** o pasando su ruta al iniciar `python -m aether`. Los proyectos JSON anteriores siguen funcionando.

La versión **Lofi Chill for Inspiration HQ** utiliza una animación WebP de 1600×900 a 24 fps, sin la paleta limitada de GIF. El bucle de 8 segundos incluye movimiento localizado de los dedos, parpadeos breves y ambiente suave. La composición dura 360 segundos y conserva las capas de título editables.

Validación adicional del formato portátil: `PYTHONPATH=. .venv/bin/python tools/check_portable_project.py`.

## Entradas de títulos y letras

Selecciona una capa y abre **Animación** en el inspector. Hay desvanecimiento, entrada desde abajo o desde un lado, acercamiento, rebote suave, escritura progresiva y letras en cascada. Ajusta **Duración** y **Retraso** y pulsa **Vista previa de la entrada**; la reproducción se detiene al terminar la muestra.

Las entradas se calculan desde el inicio de cada capa y se guardan dentro del proyecto. No reemplazan las curvas de transformación existentes. **Sin animación** elimina la entrada. Las opciones por letra están disponibles para texto y respetan los acentos y caracteres compuestos.

Validación: `PYTHONPATH=. .venv/bin/python tools/check_title_motion.py`.
