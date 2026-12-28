# FF3-SmartImporter

Importador de extractos bancarios y resúmenes de tarjeta a [Firefly III](https://www.firefly-iii.org/). Lee los archivos de cada banco, los normaliza, detecta duplicados y transferencias entre cuentas propias, los categoriza con las categorías que ya existen en Firefly y los carga por API, después de una revisión en la web.

- **Una sola entrada** para PDF, xlsx y CSV de distintos bancos.
- **Sin duplicados**: volver a subir un archivo no crea nada nuevo.
- **Transferencias una sola vez**: el pago de la tarjeta desde la caja de ahorro no se carga dos veces.
- **Categorías**: reglas propias → caché → Claude Haiku (opcional) → revisión manual.
- **Control de saldo**: un resumen que no cierra al centavo contra su total no se carga.
- **Deshacer**: cada carga queda etiquetada en Firefly (`ff3imp:<lote_id>`) y se puede revertir.
- **Multiusuario**: cada usuario carga en su propio usuario de Firefly, con su token. El alta y las cuentas se manejan desde la web.

> El diseño completo está en [`PLAN.md`](PLAN.md) y el contrato de la API en [`docs/api.md`](docs/api.md).

---

## Contenido

1. [Formatos soportados](#formatos-soportados)
2. [Requisitos](#requisitos)
3. [Instalación en un servidor con Docker](#instalación-en-un-servidor-con-docker)
4. [Configuración](#configuración)
5. [Agregar un usuario](#agregar-un-usuario)
6. [Uso](#uso)
7. [Actualizar, volver atrás y respaldar](#actualizar-volver-atrás-y-respaldar)
8. [Publicar una versión de la imagen](#publicar-una-versión-de-la-imagen)
9. [Desarrollo local](#desarrollo-local)
10. [Seguridad y privacidad](#seguridad-y-privacidad)
11. [Solución de problemas](#solución-de-problemas)

---

## Formatos soportados

| Formato | Archivo | Fuente |
|---|---|---|
| `visa_galicia_v1` | PDF | Resumen Visa Banco Galicia, formato hasta abril 2026 |
| `visa_galicia_v2` | PDF | Resumen Visa Banco Galicia, formato desde mayo 2026 ("CONSOLIDADO / DETALLE DEL CONSUMO") |
| `visa_nacion` | PDF | Resumen Visa Banco Nación |
| `mp_mastercard_pdf` | PDF | Resumen Mastercard de Mercado Pago |
| `galicia_xlsx` | xlsx | Extracto de caja de ahorro Banco Galicia (pesos o dólares) |
| `bna_csv` | CSV | Extracto de cuenta Banco Nación |
| `mp_csv` | CSV | Movimientos de la cuenta de Mercado Pago |
| `payoneer_csv` | CSV | Movimientos de Payoneer |

El formato se reconoce solo por el contenido del archivo.

---

## Requisitos

- **Firefly III** funcionando, con un **Personal Access Token** por usuario (*Options → Profile → OAuth → Personal Access Tokens → Create new token*; Firefly lo muestra una sola vez).
- **Docker** con Compose (o Portainer) en el servidor donde va a correr.
- Opcional: una **API key de Anthropic** para categorizar con Claude Haiku lo que no resuelven las reglas.

---

## Instalación en un servidor con Docker

La imagen incluye la API y la web en un solo contenedor. La configuración y los datos **no** van dentro de la imagen: se montan desde una carpeta del servidor.

### 1. Preparar la carpeta

```bash
mkdir -p ~/ff3imp/config ~/ff3imp/data
cd ~/ff3imp
curl -fsSLO https://raw.githubusercontent.com/sector7gp/FFIII-smart-importer/main/compose.yaml
curl -fsSL https://raw.githubusercontent.com/sector7gp/FFIII-smart-importer/main/.env.example -o .env
printf 'usuarios:\n  usuario1:\n    token_env: FF3_TOKEN_USUARIO1\n' > config/cuentas.yaml
echo 'usuario1: []' > config/reglas.yaml
chmod 600 .env config/cuentas.yaml
```

> `.env`, `config/cuentas.yaml` y `config/reglas.yaml` **tienen que existir antes de arrancar**. Si falta `.env`, Docker crea una carpeta con ese nombre y el contenedor no levanta.

`usuario1` es el **administrador**: se define en estos archivos y da de alta a los demás desde la web. Si querés otro nombre, cambialo ahora en los dos archivos de `config/` y en `WEB_PASSWORD_<NOMBRE>`. No lo cambies después: el historial queda asociado a él.

Queda así:

```
ff3imp/
├── compose.yaml
├── .env
├── config/
│   ├── cuentas.yaml
│   └── reglas.yaml
└── data/            # usuarios, cuentas, historial, archivos subidos, caché y registro de lotes
```

### 2. Completar el `.env`

| Variable | Qué poner |
|---|---|
| `FF3_URL` | URL de Firefly, con `https://` y sin `/` al final |
| `FF3_TOKEN_USUARIO1` | Tu token personal de Firefly |
| `WEB_SESSION_SECRET` | 32+ caracteres al azar: `openssl rand -hex 32`. También cifra los tokens cargados en la web: si lo cambiás, cada persona tiene que volver a cargar el suyo |
| `WEB_PASSWORD_USUARIO1` | **Hash** bcrypt de tu contraseña web (ver abajo), entre comillas simples |
| `WEB_ADMIN` | Opcional: quién es el administrador. Por defecto, el primer usuario de `cuentas.yaml` |
| `ANTHROPIC_API_KEY` | Opcional. Sin clave, lo no resuelto queda sin categoría |
| `CATEGORIZER_MODEL` | Modelo para categorizar (por defecto `claude-haiku-5-5`) |
| `TZ` | `America/Argentina/Buenos_Aires` |
| `PUID` / `PGID` | Dueño de la carpeta en el servidor (`id -u` / `id -g`), si no es 1000 |
| `PUERTO` | Puerto del host, si no es 8000 |
| `FF3IMP_IMAGEN` | Opcional: imagen a usar (por defecto `ghcr.io/sector7gp/ffiii-smart-importer:latest`) |

**Tu contraseña web.** Generá el hash con la misma imagen (te pide la contraseña dos veces, sin mostrarla):

```bash
docker run --rm -it ghcr.io/sector7gp/ffiii-smart-importer:latest ff3imp hash-password
```

Pegá el resultado tal cual, **con** sus comillas simples:

```
WEB_PASSWORD_USUARIO1='$2b$12$....'
```

Sin el hash no podés entrar a la web.

Las variables `..._USUARIO2` del ejemplo se pueden dejar vacías: los demás usuarios cargan su contraseña y su token en la web.

### 3. Levantar

```bash
docker compose up -d
docker compose ps          # el estado tiene que llegar a "healthy"
docker compose logs -f     # si algo falla, el motivo aparece acá
```

Abrí `http://<ip-del-servidor>:8000` y entrá con `usuario1` y tu contraseña.

### 4. Configurar tus cuentas

En la web, entrá a **Mis cuentas** y agregá las que reciben archivos. Los campos están explicados en [Configuración](#mis-cuentas).

> **No expongas el puerto a internet.** Usalo en la red local, por VPN, o detrás de un proxy con HTTPS. Si va detrás de un proxy, la cookie de sesión se marca como segura según `X-Forwarded-Proto`.

### Con Portainer

1. *Stacks → Add stack*, pegá el contenido de `compose.yaml`.
2. Cambiá los volúmenes relativos por **rutas absolutas** del host, por ejemplo:
   ```yaml
   volumes:
     - /opt/ff3imp/.env:/app/.env:ro
     - /opt/ff3imp/config:/app/config:ro
     - /opt/ff3imp/data:/app/data
   ```
3. Creá antes esos archivos y carpetas en el host (paso 1), con dueño `PUID:PGID`.
4. *Deploy the stack*.

> El `.env` se **monta** como archivo (no se usa `env_file`) para que los hashes con `$` lleguen intactos. No cargues las variables en la sección *Environment variables* de Portainer.

### Si la imagen todavía no está publicada

La imagen se publica en GHCR solo al crear un tag de versión (ver [Publicar una versión](#publicar-una-versión-de-la-imagen)). Si todavía no hay ninguna, o el paquete de GHCR es privado, podés construirla en el servidor:

```bash
git clone https://github.com/sector7gp/FFIII-smart-importer.git
cd FFIII-smart-importer
docker build -t ff3imp:local .
```

y en el `.env` de la instalación: `FF3IMP_IMAGEN=ff3imp:local`.

---

## Configuración

### Mis cuentas

Cada persona configura las suyas en la web. Los cambios valen para los próximos archivos, sin reiniciar. Lo que ya está para revisar no se recalcula: para eso, descartá la subida y volvé a subir el archivo.

1. En **Agregar una cuenta de Firefly**, elegí una y tocá **Configurar**. La lista trae tus cuentas de activo en ARS o USD, activas y todavía sin configurar.
2. Completá los campos y tocá **Agregar cuenta**.

| Campo | Para qué sirve |
|---|---|
| Archivos que recibe | Los formatos que acepta la cuenta. Sin ninguno, solo sirve como la otra cuenta de una transferencia |
| Tarjetas | Últimos 4 dígitos de las tarjetas del resumen (titular y adicionales). Aparece al elegir un formato de tarjeta |
| Con qué cuenta se paga | Desde qué cuenta se paga el resumen, por moneda. Aparece al elegir un formato de tarjeta |
| Identificadores | Número de cuenta, CBU, alias o CUIT que figuran en el archivo |
| Transferencias a otras cuentas tuyas | Cuál es la otra cuenta de una transferencia propia, según cómo empieza la descripción. Vale la primera regla que coincide |

Agregá primero las cuentas desde las que pagás y después las tarjetas: solo se puede elegir una cuenta que ya esté en la lista.

**Si te renuevan una tarjeta**, sumá los últimos 4 nuevos sin borrar los anteriores. Hasta entonces, sus resúmenes se rechazan.

**Una cuenta con subidas, o que usa otra cuenta, no se puede quitar.** Dejala sin formatos: sigue en la lista, pero no recibe archivos.

**Cómo se asigna la cuenta de un archivo subido:**
1. Por los últimos 4 de la tarjeta.
2. Por algún identificador que figure en el archivo.
3. Si no hay coincidencias pero solo una cuenta del usuario acepta ese formato y esa moneda, se asigna por formato. La web lo indica: si no corresponde, descartá la subida.
4. Si quedan varias, la web pide elegir. Si el archivo es de una cuenta de otro usuario, se rechaza.

### `config/cuentas.yaml`

Define a los usuarios que se administran en el servidor, como `usuario1`, y de qué variable del `.env` sale su token. También puede traer sus cuentas, con los campos comentados en [`config/cuentas.example.yaml`](config/cuentas.example.yaml).

**Las cuentas del archivo se copian a la base una sola vez**, la primera vez que arranca la web. Desde ahí se cambian en **Mis cuentas**, y lo que edites en el archivo no se usa: el log lo avisa al arrancar. Para descartar lo configurado en la web y volver a copiarlas:

```bash
docker compose exec ff3imp ff3imp importar-cuentas --user usuario1
```

### `config/reglas.yaml`

Comercio → categoría, por usuario. Gana la primera regla que coincide. Las categorías **tienen que existir en Firefly**: el importador nunca crea categorías.

Solo sirve para los usuarios de `cuentas.yaml`: si nombra a uno creado en la web, la app no arranca. Para ellos, las categorías que confirman al revisar quedan recordadas.

```yaml
usuario1:
  - match: 'MERPAGO\*AU(SOL|SA|OESTE|BASA)'   # regex, entre comillas simples
    categoria: Movilidad
  - match: '^OSDE'
    categoria: Salud
```

Para armar la primera versión a partir de lo que ya categorizaste en Firefly:

```bash
docker compose exec ff3imp ff3imp bootstrap-rules --user usuario1 --desde 2026-01-01
```

Hace dos cosas, sin escribir en Firefly:

- Guarda las categorías del historial en `data/`, y las usa en las próximas importaciones. No hace falta copiar nada.
- Deja una propuesta en `data/reglas-propuestas.yaml`, para copiar a `config/reglas.yaml` las reglas que quieras dejar fijas. Si el archivo ya existe, no lo cambia: usá `--salida` para elegir otro.

Después de cambiar `.env` o `config/`, reiniciá: `docker compose restart`.

---

## Agregar un usuario

Cada persona tiene su usuario de Firefly y su usuario de la web, y ve solo sus subidas y sus cuentas. Ser administrador no permite ver las de los demás.

### 1. Crear su usuario en Firefly

Si todavía no tiene uno, con tu usuario administrador de Firefly:

1. Entrá a *Administration → User administration* (`https://<tu-firefly>/settings/users`).
2. En *Invite new user*, poné su email.
3. Pasale el enlace que aparece en la lista de invitados. Con él elige su contraseña.

Después, esa persona crea en Firefly sus **cuentas** (bancos, tarjetas, billeteras) y sus **categorías**: el importador no las crea.

### 2. Crear su usuario en la web

Con tu usuario administrador, en **Usuarios**:

1. En **Usuario nuevo**, elegí el nombre: de 3 a 30 letras minúsculas sin acento, números o `_`. No se puede cambiar después.
2. Tocá **Crear usuario** y copiá la **contraseña provisoria**: se muestra una sola vez.
3. Pasásela a esa persona por un medio seguro.

### 3. Primer ingreso

Lo hace esa persona. La web la guía:

1. Entra con la contraseña provisoria y elige la suya, de 12 caracteres o más.
2. Crea su token **en Firefly, con su propia sesión** (*Options → Profile → OAuth → Personal Access Tokens → Create new token*) y lo pega en la web.
3. Confirma que el email que aparece es el suyo.

> El token define en qué Firefly se carga. Si es de otra persona, los movimientos van a parar a las cuentas de ella. Además da acceso completo a sus datos: no se manda por mail ni por chat.

### 4. Configurar sus cuentas

En **Mis cuentas**, como se explica en [Configuración](#mis-cuentas).

> Completen **Tarjetas** e **Identificadores** los dos: así, si alguien sube por error un archivo del otro, se rechaza. Algunos archivos, como los CSV de Nación y de Mercado Pago, no dicen de quién son y se asignan a la cuenta de quien los sube.

### 5. Aprovechar su historial (opcional)

Si ya tiene movimientos con categoría en Firefly, quien administra el servidor puede hacer que se usen en sus importaciones. Solo lee de Firefly:

```bash
docker compose exec ff3imp ff3imp bootstrap-rules --user <usuario> --desde 2026-01-01 --salida data/reglas-<usuario>.yaml
```

El archivo que genera se puede ignorar: `reglas.yaml` no acepta usuarios creados en la web.

### 6. Probar

Que suba un archivo y revise los movimientos, sin cargar. La cuenta tiene que ser la suya, y lo que ya esté en su Firefly tiene que figurar como duplicado. Antes de la primera carga, hacé un backup de Firefly.

### Administrar usuarios

En **Usuarios**, el administrador puede:

- **Resetear contraseña**, si alguien la olvidó. Genera otra provisoria y cierra sus sesiones.
- **Desactivar** a alguien: no puede entrar y se cierran sus sesiones, pero su historial se conserva. Su token queda guardado: para anularlo, hay que eliminarlo en Firefly.

Cada persona cambia su contraseña y su token en **Mi perfil**. Los usuarios de `cuentas.yaml` son la excepción: su contraseña y su token se cambian en el `.env`, y hay que reiniciar.

---

## Uso

### Web

1. **Entrar** con tu usuario y contraseña.
2. **Subir** uno o varios archivos. Para cada uno se muestra el formato, la cuenta y el período detectados, y si el control de saldo cierra.
3. **Revisar**: movimientos nuevos, duplicados que se saltean, transferencias detectadas y sin categoría. Se puede corregir la categoría (queda guardada para la próxima vez), excluir filas o, si hay más de una cuenta posible, cambiar la cuenta.
4. **Cargar en Firefly**. Cada carga crea un lote con su ID, visible en el historial.
5. **Historial**: subidas, estado y lotes de cada una.

### Línea de comandos

Dentro del contenedor: `docker compose exec ff3imp ff3imp <comando>`.

| Comando | Qué hace | ¿Escribe en Firefly? |
|---|---|---|
| `accounts --user U` | Lista las cuentas de Firefly con su ID | No |
| `categories --user U` | Lista las categorías de Firefly | No |
| `plan ARCHIVO --user U [--cuenta C] [--anio AAAA] [--todos]` | Muestra qué se cargaría de un archivo | No |
| `push ARCHIVO --user U [--cuenta C] [--yes]` | Muestra el plan y, con confirmación, carga | **Sí** |
| `rollback --lote ID --user U [--yes]` | Borra de Firefly las transacciones de un lote | **Sí** |
| `bootstrap-rules --user U --desde AAAA-MM-DD` | Recuerda las categorías del historial y propone reglas | No |
| `importar-cuentas --user U [--yes]` | Reemplaza las cuentas configuradas en la web por las de `cuentas.yaml` | No |
| `hash-password` | Genera el hash de una contraseña web del `.env` | No |

`--anio` sirve para los resúmenes de Mercado Pago, que no traen el año (por defecto, el actual).

### Deshacer una carga

Cada transacción creada lleva los tags `ff3imp` y `ff3imp:<lote_id>`. Para revertir un lote completo:

```bash
docker compose exec ff3imp ff3imp rollback --lote 2026-12-26T14-05-lote-001 --user usuario1
```

Borra solo las transacciones registradas de ese lote que tengan su tag. Después la subida vuelve a quedar lista para revisar y cargar de nuevo.

> **Antes de la primera carga real, hacé un backup de la base de Firefly.**

---

## Actualizar, volver atrás y respaldar

```bash
# Actualizar a la última versión publicada
docker compose pull && docker compose up -d

# Volver a una versión anterior: en el .env
FF3IMP_IMAGEN=ghcr.io/sector7gp/ffiii-smart-importer:0.4.0     # o :sha-<commit>
docker compose up -d
```

**Respaldar** la carpeta `data/` (usuarios, cuentas, historial, archivos subidos, caché de categorías y registro de lotes que usa `rollback`), además de `.env` y `config/`. Quien tenga `data/` y `.env` puede descifrar los tokens de Firefly: guardá esa copia en un lugar protegido.

**Pasar la instalación a otro equipo**, por ejemplo de tu computadora a un servidor: [`docs/migracion.md`](docs/migracion.md).

---

## Publicar una versión de la imagen

Los merges a `main` no publican imagen. Para publicar en `ghcr.io/sector7gp/ffiii-smart-importer`:

- **Con un tag** (publica `X.Y.Z`, `X.Y`, `latest` y `sha-<commit>`):
  ```bash
  git checkout main && git pull
  git tag v0.4.0 && git push origin v0.4.0
  ```
- **A mano**: GitHub → *Actions → publicar-imagen → Run workflow* (publica `latest` y `sha-<commit>`). Por defecto solo `linux/amd64`; tildando *arm64* también construye para ARM (más lento).

La primera vez, en GitHub → *Packages → ffiii-smart-importer → Package settings*, cambiá la visibilidad a **Public** para poder bajarla sin `docker login`.

---

## Desarrollo local

### Requisitos

- **Python 3.12+**. En macOS no uses el Python del sistema (3.9): instalá uno aparte, por ejemplo `brew install python@3.12` (queda como `python3.12`, sin tocar el del sistema) o con [uv](https://docs.astral.sh/uv/).
- **poppler** (`pdftotext`): `brew install poppler` / `apt install poppler-utils`.
- **Node 24** y npm.

### Configuración

En la raíz del repo, `.env` (copiado de `.env.example`), `config/cuentas.yaml` y `config/reglas.yaml` (como en [Preparar la carpeta](#1-preparar-la-carpeta)). Están en `.gitignore`: **nunca se suben**.

### Backend

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"

pytest                     # tests
ruff format . && ruff check .

ff3imp --help              # CLI
uvicorn --factory ff3imp.api:crear_app --port 8000   # API en http://localhost:8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev        # con datos de prueba (MSW), sin backend. Login: usuario1 / prueba1
npm run dev:api    # contra la API local en :8000 (levantar antes el backend)
npm run lint && npm run typecheck && npm test && npm run build
```

Abrí `http://localhost:5173`.

### Imagen local

```bash
docker build -t ff3imp:local .
bash .github/probar-imagen.sh ff3imp:local   # la levanta con datos inventados y la prueba
```

### Cómo se trabaja en el repo

- Nunca commit directo a `main`: cada cambio en su rama y PR.
- Contrato front ↔ back en `docs/api.md`; los cambios de contrato van en un PR propio, antes de implementarlos.
- Reglas para los agentes de desarrollo en [`CLAUDE.md`](CLAUDE.md) y [`docs/agents/`](docs/agents/).

---

## Seguridad y privacidad

- **El repo es público.** Nunca se commitean datos personales: tokens, contraseñas, números de cuenta o tarjeta, CUIT, nombres ni extractos reales. Todo eso vive en `.env`, `config/*.yaml` y `data/`, ignorados por git. Los fixtures de tests están anonimizados.
- La API nunca devuelve los tokens de Firefly ni la API key de Anthropic: el navegador solo guarda una cookie de sesión `HttpOnly`.
- Los tokens cargados en la web se guardan cifrados, con una clave que sale de `WEB_SESSION_SECRET`. Quien administra el servidor tiene esa clave.
- Sin HTTPS, las contraseñas y los tokens viajan sin cifrar por la red.
- Las contraseñas web se guardan solo como hash bcrypt.
- A Claude Haiku solo se le envían el nombre normalizado de cada comercio sin resolver y un importe, junto con la lista de categorías y ejemplos de comercio → categoría del mismo usuario; nunca números de cuenta, tarjeta ni CUIT. Ese nombre puede ser el de una **persona**, si el extracto lo trae en una transferencia. Para no enviar nada, dejá `ANTHROPIC_API_KEY` vacía.
- El contenedor corre sin privilegios, con sistema de archivos de solo lectura salvo `data/`.

---

## Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| El contenedor no arranca y `.env` es una carpeta | Se levantó sin crear antes el archivo. `docker compose down`, borrá la carpeta `.env`, creá el archivo y volvé a levantar |
| `Falta WEB_SESSION_SECRET en el .env` / `tiene que tener al menos 32 caracteres` | Generalo con `openssl rand -hex 32` |
| No puedo entrar con mi contraseña | Usuario creado en la web: pedile al administrador que la resetee, o que revise si está desactivado. Usuario del servidor: falta el hash en `WEB_PASSWORD_<USUARIO>`, o se pegó sin comillas simples; generalo de nuevo y reiniciá |
| La web vuelve a pedir el token de Firefly | Cambió `WEB_SESSION_SECRET` y ya no se puede descifrar. Creá otro en Firefly y cargalo |
| Edité `cuentas.yaml` y no cambia nada | Las cuentas ya se administran en la web. Cambialas en **Mis cuentas**, o corré `ff3imp importar-cuentas` |
| `reglas.yaml` nombra usuarios desconocidos | Solo acepta usuarios de `cuentas.yaml`. Quitá los creados en la web |
| En la web entro con `prueba1` | El front está en modo prueba (`npm run dev`). Usá `npm run dev:api` con el backend levantado, o la imagen Docker |
| "Este archivo es de otro usuario" en modo prueba | Es un caso simulado de los mocks (nombre de archivo con `nacion`). En modo real se decide por el contenido |
| Siempre pide elegir la cuenta | Hay más de una cuenta posible para ese formato y moneda. En **Mis cuentas**, agregá un identificador que figure en el archivo |
| `pip install -e` falla con "setup.py not found" (macOS) | Estás usando el Python 3.9 del sistema. Creá el venv con Python 3.12 |
| `No such command` en `ff3imp` | El código instalado es de otra rama: `git checkout main && git pull && pip install -e ".[dev]"` |
| El resumen no cierra contra su total | El lote se rechaza entero a propósito. Revisá si el PDF está completo o si cambió el formato del banco |
| `FF3_URL` no responde desde el contenedor | El contenedor tiene que llegar a Firefly por red: probá `docker compose exec ff3imp ff3imp accounts --user usuario1` |

---

## Licencia

[GNU AGPL v3](LICENSE).
