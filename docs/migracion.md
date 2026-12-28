# Migrar la instalación a otro equipo

Cómo pasar una instalación, por ejemplo la de pruebas en una computadora, a un servidor con Docker. Se conserva todo: usuarios, cuentas, subidas, categorías recordadas y el registro que usa `rollback`.

En los ejemplos, la instalación de origen está en `FFIII-smart-importer/` y la nueva en `~/ff3imp/`. Reemplazá `usuario@servidor` por los datos de tu servidor.

## Qué se copia

| Qué | Contiene |
|---|---|
| `data/` | La base (`ff3imp.sqlite`) y los archivos subidos |
| `config/` | `cuentas.yaml` y `reglas.yaml` |
| `.env` | Tokens, contraseñas, clave de Anthropic y `WEB_SESSION_SECRET` |

El código no se copia: viene en la imagen de Docker.

> Estos archivos dan acceso completo a tu Firefly. Copialos por SSH, no por mail ni por chat, y nunca los subas a git.

## Antes de empezar

- **El servidor tiene que tener** Docker con Compose, y llegar por red a la URL de Firefly del `.env`. Si ahí dice `localhost`, cambiala: dentro del contenedor, `localhost` es el propio contenedor.
- **La imagen tiene que ser igual o más nueva** que el código que usabas. Ver [Publicar una versión](../README.md#publicar-una-versión-de-la-imagen). Si el servidor es ARM, hay que publicarla con *arm64*.
- **La carpeta del servidor tiene que ser nueva.** Si ya hay una instalación con historial, no la pises: dos bases no se pueden unir.
- **Deshacé las cargas de prueba** que no quieras conservar. Lo cargado queda en Firefly, también después de migrar. También se puede hacer más tarde, desde el servidor.

## Paso a paso

### 1. Parar la instalación de origen

Esperá a que no haya ninguna carga en curso y pará el backend: `Ctrl+C` en su terminal o, si usa Docker, `docker compose stop`. Así la base se copia completa.

### 2. Preparar la carpeta en el servidor

```bash
mkdir -p ~/ff3imp && cd ~/ff3imp
curl -fsSLO https://raw.githubusercontent.com/sector7gp/FFIII-smart-importer/main/compose.yaml
```

### 3. Copiar los datos

En el equipo de origen, desde la carpeta de la instalación:

```bash
scp -pr .env config data usuario@servidor:ff3imp/
```

### 4. Ajustar el `.env` del servidor

El contenedor tiene que correr con el dueño de esos archivos. En el servidor:

```bash
id -u
id -g
```

Si no dan 1000, agregá los valores al `.env`:

```
PUID=<resultado de id -u>
PGID=<resultado de id -g>
```

Para usar otro puerto, agregá también `PUERTO=`.

**No cambies `WEB_SESSION_SECRET`.** Con él se cifran los tokens cargados en la web: si cambia, cada persona tiene que volver a cargar el suyo.

### 5. Arrancar

```bash
cd ~/ff3imp
docker compose up -d --wait
```

El comando termina cuando la app responde. Si falla, el motivo está en `docker compose logs`.

### 6. Comprobar

Que llegue a Firefly. Solo lee:

```bash
docker compose exec ff3imp ff3imp accounts --user usuario1
```

En `http://<ip-del-servidor>:8000`, con tu usuario y contraseña de siempre:

- [ ] En **Historial** están las subidas anteriores.
- [ ] En **Mis cuentas** están todas las cuentas, con sus reglas.
- [ ] En **Usuarios** están todos los usuarios.
- [ ] Al volver a subir un archivo ya cargado, da 0 movimientos nuevos. Después descartá esa subida.

## Después de migrar

- **No cargues más desde el equipo de origen.** Cada instalación tiene su historial, y una carga solo se puede deshacer desde la que la hizo o desde una copia posterior de su `data/`.
- **Conservá la copia de origen** hasta confirmar que todo funciona. Después borrá de ahí `.env` y `data/`, que siguen dando acceso a tu Firefly.
- **Poné HTTPS** antes de que otras personas carguen su contraseña y su token, y no expongas el puerto a internet.
- **Respaldá** `data/`, `config/` y `.env` del servidor. Ver [Actualizar, volver atrás y respaldar](../README.md#actualizar-volver-atrás-y-respaldar).

## Volver atrás

Si algo no funciona y **todavía no cargaste nada desde el servidor**, pará el contenedor con `docker compose down` y volvé a arrancar la instalación de origen: quedó como estaba.

Si ya cargaste algo desde el servidor, primero traé su `data/` al equipo de origen, con las dos instalaciones paradas. Si no, esas cargas no se van a poder deshacer desde ahí.

## Problemas

| Síntoma | Causa y solución |
|---|---|
| El contenedor no arranca y `.env` es una carpeta | Se arrancó antes de copiar el archivo. `docker compose down`, borrá esa carpeta, copiá el `.env` y volvé a arrancar |
| Error de permisos, o no se puede usar el registro | `PUID` y `PGID` no son los del dueño de `data/`. Revisá el paso 4 |
| No aparecen las subidas ni las cuentas | `data/` no se copió en la carpeta del `compose.yaml`. Tiene que existir `~/ff3imp/data/ff3imp.sqlite` |
| La web vuelve a pedir el token de Firefly | Cambió `WEB_SESSION_SECRET`. Poné el del `.env` de origen y reiniciá |
| `accounts` no llega a Firefly | El servidor no resuelve o no alcanza la `FF3_URL`. Probá abrirla con `curl` desde el servidor |
