# Landing de Veta

La página para mostrar el proyecto y su video de 30 segundos. Es aparte del sistema: no usa la API ni los datos del club. Motivos y verificaciones, en `docs/context/decisiones.md` ("Landing y video de presentación").

```bash
cd landing
npm ci
npm run dev                  # para trabajar, en http://localhost:5173
npm run build                # la página lista, en dist/: se puede servir desde cualquier carpeta
npm run preview -- --host    # verla desde otro dispositivo de la red
```

**Los videos no están en Git** (`fondo.mp4`, `veta.mp4`). Sin ellos la página anda igual: el inicio lo dibuja la escena 3D y el diálogo avisa que el video no se pudo cargar. Para rehacerlos hacen falta ffmpeg, SciPy y Playwright:

```bash
npm run dev -- --port 5190                     # en otra terminal
python3 herramientas/interfaz.py <copia>       # las imágenes de la interfaz real (ver el archivo)
python3 herramientas/filmar.py fondo           # public/fondo.mp4, 16 s
python3 herramientas/filmar.py veta            # el video sin sonido, 80 s
python3 herramientas/sonido.py                 # le pone el sonido: public/veta.mp4
```

| Archivo | Qué es |
|---|---|
| `index.html` | los textos |
| `src/escena.js` | la escena 3D: cancha, veta, testigo y cierre. `CAMINO` dice dónde está la cámara en cada sección |
| `src/main.js` | une la escena con el desplazamiento de la página |
| `src/pelicula.js` | el guion del video, segundo por segundo |
| `src/datos.json` | el partido simulado; se rehace con `herramientas/exportar.py`, que se niega a exportar otro |
| `public/informe.html` | un informe del sistema ("Bajar para compartir"), del partido simulado |

**Antes de publicarla:** poner la dirección completa en `og:image` (`index.html`), subir los videos junto con `dist/`, y revisar que el repositorio que enlaza no tenga datos de personas.
