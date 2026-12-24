# Desplegar Veta Analytics

El sistema completo (API, interfaz compilada, base y https) se levanta con Docker, en una máquina que quede prendida. Motivos y pruebas en `docs/context/decisiones.md`, "Despliegue en un servidor".

| | Para mostrar el proyecto | Para el club, por internet | Para el club, en su wifi |
|---|---|---|---|
| Qué tiene adentro | un partido simulado | los partidos reales | los partidos reales |
| Cómo se entra | un botón, sin usuario | usuario y contraseña | usuario y contraseña |
| Necesita | servidor y dominio | servidor y dominio | una máquina del club con Docker |
| `VETA_DOMINIO` | el dominio | el dominio | `:80` |
| `VETA_DEMO` | `1` | vacío | vacío |

**La de mostrar y la del club son dos instalaciones distintas.** Si en una hay un partido que no es el simulado, la entrada sin contraseña se cierra sola.

```text
laptop del club                         servidor
video → detección → análisis  ──ssh──▶  Caddy (https) → API + interfaz → data/ (volumen)
        (publicar.py)                                                        ▲
                                        celular, tablet o computadora ───────┘
```

**Los videos se procesan en la laptop**, por consola o desde "Cargar un partido": la detección necesita la placa gráfica, y en el servidor esa pantalla avisa que falta el detector. Al servidor va el resultado, ~65 MB por tiempo.

## 1. El servidor

- **Máquina:** Linux con 2 GB de memoria y 40 GB de disco. La API usa hasta ~350 MB con un partido real abierto.
- **Dominio:** un registro A que apunte a la dirección del servidor. Sin eso no hay https.
- **Puertos abiertos:** 22 (ssh), 80 y 443.
- **Ingreso por ssh con clave**, no con contraseña.

En el servidor, una sola vez:

```bash
curl -fsSL https://get.docker.com | sh          # Docker; después: sudo usermod -aG docker $USER, y volver a entrar
git clone -b fase-2 https://github.com/SLorenzatti12/Asistente_Tactico_FR.git veta
cd veta
cp .env.example .env                            # completar VETA_DOMINIO (y VETA_DEMO=1 si es para mostrar)
docker compose up -d --build --wait
```

Caddy pide el certificado al arrancar por primera vez y lo renueva solo. El sistema vuelve a levantarse si el servidor se reinicia.

## 2. Los datos

**Para mostrar el proyecto:** cargar el partido simulado (tarda un minuto) y compartir la dirección.

```bash
docker compose exec api python backend/scripts/crear_demo.py
```

**Para el club, empezando de cero:** crear el primer administrador. El resto se da de alta desde la vista Usuarios.

```bash
docker compose exec api python backend/scripts/usuarios.py crear <usuario> --nombre "Nombre Apellido" --rol admin
```

**Para el club, llevando lo que ya está en la laptop** (usuarios, plantel, tags, semáforo):

```bash
# En la laptop
python3 backend/scripts/respaldo.py crear --destino /tmp/veta
tar -c -C /tmp/veta . | ssh usuario@servidor 'cd veta && docker compose exec -T api sh -c "mkdir -p data/respaldos && tar -x -C data/respaldos"'
# En el servidor
docker compose stop api
docker compose run --rm api python backend/scripts/respaldo.py restaurar data/respaldos/respaldo_<fecha>
docker compose up -d
```

En Mac, el `tar` avisa "Ignoring unknown extended header keyword": no es un error.

## 3. Publicar un partido

Con el partido ya procesado y registrado (`partidos.py alta`), desde la laptop:

```bash
python3 backend/scripts/publicar.py "<partido>" --servidor usuario@servidor
```

**Desde ahí el partido se trabaja en el servidor:** los tags que se carguen en la laptop no se suben. Volver a publicar reemplaza las posiciones y el video, y conserva lo cargado allá.

## 4. En la red del club, sin internet

Igual que arriba, en una computadora del club y con `VETA_DOMINIO=:80` en el `.env`. Desde una tablet en la misma wifi se entra a `http://<dirección de esa computadora>`. En una Mac, agregar `VETA_PUERTO=8080` y entrar a `http://<dirección>:8080`: ahí Docker no deja usar el puerto 80 desde afuera.

**Va sin https:** las contraseñas viajan sin cifrar. Usarlo solo en una wifi con clave del club, nunca en una abierta.

## 5. En una PC con Windows, con Tailscale

Para entrar desde cualquier lugar sin servidor ni dominio: Tailscale une los dispositivos de una misma cuenta en una red privada y cifrada. **No se publica nada en internet**, y quien quiera entrar tiene que estar en esa red. `compose.tailscale.yaml` va sin Caddy y solo escucha en la propia PC (`127.0.0.1:8000`); el https lo pone Tailscale.

Con Git, Docker Desktop y Tailscale instalados, en PowerShell:

```powershell
cd $HOME
git clone -b fase-2 https://github.com/SLorenzatti12/Asistente_Tactico_FR.git veta
cd veta
Set-Content .env "COMPOSE_FILE=compose.tailscale.yaml" -Encoding ascii
docker compose up -d --build --wait
tailscale set --hostname=veta    # el nombre con el que se entra
tailscale set --unattended=true  # sigue conectado sin una sesión de Windows abierta
tailscale serve --bg 8000        # muestra la dirección; `tailscale funnel` no: eso sí lo publica
powercfg /change standby-timeout-ac 0
```

La primera vez, `serve` da un enlace para habilitar el https: aceptarlo y repetir la línea.

**Los datos:** una carpeta (acá, `veta-pc`) con el respaldo (`respaldo.py crear --destino`) y los `*_limpio.mp4` en `videos/`:

```powershell
docker compose run --rm -v "$HOME\veta-pc:/paquete:ro" api sh -c "python backend/scripts/respaldo.py restaurar /paquete/respaldo_* --con-archivos && cp /paquete/videos/*.mp4 data/outputs/"
```

- **Desde dónde se entra:** cualquier celular, tablet o computadora con Tailscale, ingresado con la misma cuenta. En la propia PC, también por `http://localhost:8000`.
- **Para otra persona:** en la consola de Tailscale, Machines > la PC > Share. Entra con su propia cuenta de Tailscale y llega solo a esa máquina; además necesita su usuario de Veta. **No pasarle la cuenta propia:** da acceso a todos los dispositivos.
- **La PC no se tiene que suspender,** y Docker Desktop arranca recién cuando alguien inicia sesión: tildarlo en Settings > General.
- **`publicar.py` no sirve para una PC con Windows:** espera un servidor Linux.

## 6. Mantenerlo

```bash
docker compose exec api python backend/scripts/respaldo.py crear    # antes de actualizar
git pull && docker compose up -d --build --wait                     # actualizar
docker compose logs api --tail 50                                   # si algo falla
docker compose exec api python backend/scripts/usuarios.py registro # quién entró y qué cambió
```

**Respaldos:** se hace uno por día, cuando alguien ingresa, y quedan los últimos 14, pero en el mismo disco. Copiarlos afuera, desde la laptop:

```bash
mkdir -p respaldos-veta && ssh usuario@servidor 'cd veta && docker compose exec -T api tar -c -C data respaldos' | tar -x -C respaldos-veta
```

**Volver atrás:** `git checkout <commit>` y `docker compose up -d --build`. Los datos, con `respaldo.py restaurar`, como en el paso 2.

**No usar `docker compose down -v`:** la `-v` borra la base y los partidos.

## Antes de subir un partido real

- **Autorización del club** para guardar los videos en un servidor. Si hay menores, la de sus familias.
- **Contraseñas propias para cada persona.** El rol "Solo lectura" ve los videos, el plantel y el semáforo.
- **Los usuarios que se van** se desactivan en la vista Usuarios.

## Límites

- **Un solo proceso:** al reiniciar o actualizar, todos tienen que volver a ingresar.
- **Los momentos de un partido real tardan la primera vez** que se abren después de reiniciar: 37 s por tiempo en una MacBook M1, y más en un servidor chico.
- **Pensado para un club por instalación:** quien entra ve todos los partidos.
