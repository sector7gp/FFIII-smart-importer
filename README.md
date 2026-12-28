# FF3-SmartImporter

Importador de extractos bancarios y resúmenes de tarjeta a [Firefly III](https://www.firefly-iii.org/). Lee los archivos de cada banco, los normaliza, detecta duplicados y transferencias entre cuentas propias, los categoriza con las categorías que ya existen en Firefly y los carga por API, después de una revisión en la web.

- **Una sola entrada** para PDF, xlsx y CSV de distintos bancos.
- **Sin duplicados**: volver a subir un archivo no crea nada nuevo.
- **Transferencias una sola vez**: el pago de la tarjeta desde la caja de ahorro no se carga dos veces.
- **Categorías**: reglas propias → caché → Claude Haiku (opcional) → revisión manual.
- **Control de saldo**: un resumen que no cierra al centavo contra su total no se carga.
- **Deshacer**: cada carga queda etiquetada en Firefly (`ff3imp:<lote_id>`) y se puede revertir.
- **Multiusuario**: cada usuario carga en su propio usuario de Firefly, con su token.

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

| Formato (`formato` en `cuentas.yaml`) | Archivo | Fuente |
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
curl -fsSL https://raw.githubusercontent.com/sector7gp/FFIII-smart-importer/main/config/cuentas.example.yaml -o config/cuentas.yaml
curl -fsSL https://raw.githubusercontent.com/sector7gp/FFIII-smart-importer/main/config/reglas.example.yaml -o config/reglas.yaml
chmod 600 .env config/cuentas.yaml
```

> `.env`, `config/cuentas.yaml` y `config/reglas.yaml` **tienen que existir antes de arrancar**. Si falta `.env`, Docker crea una carpeta con ese nombre y el contenedor no levanta.

Queda así:

```
ff3imp/
├── compose.yaml
├── .env
├── config/
│   ├── cuentas.yaml
│   └── reglas.yaml
└── data/            # historial, archivos subidos, caché y registro de lotes
```

### 2. Completar el `.env`

| Variable | Qué poner |
|---|---|
| `FF3_URL` | URL de Firefly, con `https://` y sin `/` al final |
| `FF3_TOKEN_USUARIO1` / `FF3_TOKEN_USUARIO2` | Token personal de cada usuario de Firefly |
| `WEB_SESSION_SECRET` | 32+ caracteres al azar: `openssl rand -hex 32` |
| `WEB_PASSWORD_USUARIO1` / `WEB_PASSWORD_USUARIO2` | **Hash** bcrypt de la contraseña web (ver abajo), entre comillas simples |
| `ANTHROPIC_API_KEY` | Opcional. Sin clave, lo no resuelto queda sin categoría |
| `CATEGORIZER_MODEL` | Modelo para categorizar (por defecto `claude-haiku-5-5`) |
| `TZ` | `America/Argentina/Buenos_Aires` |
| `PUID` / `PGID` | Dueño de la carpeta en el servidor (`id -u` / `id -g`), si no es 1000 |
| `PUERTO` | Puerto del host, si no es 8000 |
| `FF3IMP_IMAGEN` | Opcional: imagen a usar (por defecto `ghcr.io/sector7gp/ffiii-smart-importer:latest`) |

**Contraseña web de cada usuario.** Generá el hash con la misma imagen (te pide la contraseña dos veces, sin mostrarla):

```bash
docker run --rm -it ghcr.io/sector7gp/ffiii-smart-importer:latest ff3imp hash-password
```

Pegá el resultado tal cual, **con** sus comillas simples:

```
WEB_PASSWORD_USUARIO1='$2b$12$....'
```

Un usuario sin hash no puede entrar a la web.

### 3. Completar `config/cuentas.yaml`

Ver [Configuración](#configuración). Para conocer los IDs de las cuentas de Firefly, levantá el contenedor (paso 4) y corré:

```bash
docker compose exec ff3imp ff3imp accounts --user usuario1
```

### 4. Levantar

```bash
docker compose up -d
docker compose ps          # el estado tiene que llegar a "healthy"
docker compose logs -f     # si algo falla, el motivo aparece acá
```

Abrí `http://<ip-del-servidor>:8000` y entrá con `usuario1` y tu contraseña.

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

### `config/cuentas.yaml`

Define, por usuario, qué cuentas de Firefly recibe cada fuente. Ejemplo comentado en [`config/cuentas.example.yaml`](config/cuentas.example.yaml).

```yaml
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1      # variable del .env con su token
    cuentas:
      galicia_ca:
        ff3_id: 6                      # ID de la cuenta en Firefly
        moneda: ARS                    # ARS | USD
        formato: galicia_xlsx          # lector (o lista de lectores) que acepta
        identificadores: ["1234567"]   # datos del archivo que indican que es de esta cuenta
        transferencias:                # cómo reconocer transferencias propias por descripción
          - { match: "^PAGO TARJETA VISA", cuenta: visa_galicia }
      visa_galicia:
        ff3_id: 16
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["1234"]             # últimos 4 dígitos, entre comillas
        identificadores: ["<nro-cuenta>"]
        pagos_desde: { ARS: galicia_ca, USD: galicia_ca_usd }  # desde dónde se paga el resumen
      fima:
        { ff3_id: 80, moneda: ARS, formato: null }  # solo como contraparte de transferencias
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
    cuentas: {}
```

| Campo | Para qué sirve |
|---|---|
| `ff3_id` | Cuenta de Firefly donde se cargan los movimientos (`ff3imp accounts` lista los IDs) |
| `moneda` | Moneda de la cuenta. Separa, por ejemplo, la caja en pesos de la de dólares |
| `formato` | Lectores que acepta la cuenta. `null` = solo contraparte de transferencias |
| `tarjetas` | Últimos 4 dígitos de las tarjetas del resumen (titular y adicionales) |
| `identificadores` | Número de cuenta, CBU, alias o CUIT que figuran en el archivo |
| `pagos_desde` | En tarjetas: cuenta desde la que se paga el resumen, por moneda |
| `transferencias` | Reglas (regex sobre la descripción) para saber cuál es la otra cuenta de una transferencia propia |

**Cómo se asigna la cuenta de un archivo subido:**
1. Por los últimos 4 de la tarjeta.
2. Por algún identificador que figure en el archivo.
3. Si no hay coincidencias pero solo una cuenta del usuario acepta ese formato y esa moneda, se asigna por formato. La web lo indica: si no corresponde, descartá la subida.
4. Si quedan varias, la web pide elegir. Si el archivo es de una cuenta de otro usuario, se rechaza.

### `config/reglas.yaml`

Comercio → categoría, por usuario. Gana la primera regla que coincide. Las categorías **tienen que existir en Firefly**: el importador nunca crea categorías.

```yaml
usuario1:
  - match: 'MERPAGO\*AU(SOL|SA|OESTE|BASA)'   # regex, entre comillas simples
    categoria: Movilidad
  - match: '^OSDE'
    categoria: Salud
usuario2: []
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

Cada persona tiene su usuario de Firefly y su usuario de la web, y ve solo sus subidas y sus cuentas. El alta la hace quien administra el servidor, a mano. En los ejemplos el usuario nuevo es `usuario2`.

El nombre se puede elegir: letras sin acento, números y `_`. Es el mismo en `cuentas.yaml`, en `reglas.yaml`, en `--user` y en la web, y en mayúsculas en `WEB_PASSWORD_<NOMBRE>`. No lo cambies después: el historial queda asociado a él.

### 1. Crear su usuario en Firefly

Si todavía no tiene uno, con tu usuario administrador de Firefly:

1. Entrá a *Administration → User administration* (`https://<tu-firefly>/settings/users`).
2. En *Invite new user*, poné su email.
3. Pasale el enlace que aparece en la lista de invitados. Con él elige su contraseña.

Después, esa persona crea en Firefly sus **cuentas** (bancos, tarjetas, billeteras) y sus **categorías**: el importador no las crea.

### 2. Obtener su token

**Con la sesión de esa persona**, no con la tuya: *Options → Profile → OAuth → Personal Access Tokens → Create new token*. Firefly lo muestra una sola vez.

> El token define en qué Firefly se carga. Si lo creás con tu sesión, sus movimientos van a parar a tus cuentas. Además da acceso completo a sus datos: no lo mandes por mail ni por chat.

### 3. Completar el `.env`

Generá el hash de su contraseña web. Conviene que la escriba esa persona:

```bash
docker compose exec ff3imp ff3imp hash-password
```

```
FF3_TOKEN_USUARIO2=<su token>
WEB_PASSWORD_USUARIO2='$2b$12$....'
```

### 4. Darlo de alta en `config/cuentas.yaml`

Al principio, sin cuentas:

```yaml
usuarios:
  usuario1:
    # ... lo que ya tenías
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
    cuentas: {}
```

Reiniciá y listá sus cuentas de Firefly:

```bash
docker compose restart
docker compose exec ff3imp ff3imp accounts --user usuario2
```

**Tienen que aparecer las cuentas de esa persona.** Si ves las tuyas, el token es el equivocado: volvé al paso 2.

Con esos IDs, completá sus cuentas. Los campos son los de [Configuración](#configuración):

```yaml
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
    cuentas:
      nacion_ca:
        ff3_id: 101
        moneda: ARS
        formato: bna_csv
      visa_nacion:
        ff3_id: 102
        moneda: ARS
        formato: visa_nacion
        tarjetas: ["1234"]
        pagos_desde: { ARS: nacion_ca }
```

> Completá `tarjetas` e `identificadores` en los dos usuarios: así, si alguien sube por error un archivo del otro, se rechaza. Algunos archivos, como los CSV de Nación y de Mercado Pago, no dicen de quién son y se asignan a la cuenta de quien los sube.

### 5. Reglas y categorías (opcional)

En `config/reglas.yaml`, sus reglas van debajo de `usuario2:`. Reiniciá para que tome los cambios. Si ya tiene movimientos con categoría en Firefly, aprovechalos:

```bash
docker compose restart
docker compose exec ff3imp ff3imp bootstrap-rules --user usuario2 --desde 2026-01-01 --salida data/reglas-usuario2.yaml
```

### 6. Probar

Que entre a la web con su usuario, suba un archivo y revise los movimientos, sin cargar. La cuenta tiene que ser la suya, y lo que ya esté en su Firefly tiene que figurar como duplicado. Antes de la primera carga, hacé un backup de Firefly.

**Para quitarle el acceso**, borrá su `WEB_PASSWORD_...` del `.env`, reiniciá y eliminá el token desde su perfil de Firefly.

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
| `hash-password` | Genera el hash de una contraseña web | No |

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

**Respaldar** la carpeta `data/` (historial, archivos subidos, caché de categorías y registro de lotes que usa `rollback`), además de `.env` y `config/`.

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

En la raíz del repo, `.env`, `config/cuentas.yaml` y `config/reglas.yaml` (copiados de los `.example`). Están en `.gitignore`: **nunca se suben**.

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
- Los tokens de Firefly y la API key de Anthropic nunca salen del backend: la web solo tiene una cookie de sesión `HttpOnly`.
- Las contraseñas web se guardan solo como hash bcrypt.
- A Claude Haiku solo se le envían el nombre normalizado de cada comercio sin resolver y un importe, junto con la lista de categorías y ejemplos de comercio → categoría del mismo usuario; nunca números de cuenta, tarjeta ni CUIT. Ese nombre puede ser el de una **persona**, si el extracto lo trae en una transferencia. Para no enviar nada, dejá `ANTHROPIC_API_KEY` vacía.
- El contenedor corre sin privilegios, con sistema de archivos de solo lectura salvo `data/`.

---

## Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| El contenedor no arranca y `.env` es una carpeta | Se levantó sin crear antes el archivo. `docker compose down`, borrá la carpeta `.env`, creá el archivo y volvé a levantar |
| `Falta WEB_SESSION_SECRET en el .env` / `tiene que tener al menos 32 caracteres` | Generalo con `openssl rand -hex 32` |
| No puedo entrar con mi contraseña | Falta el hash en `WEB_PASSWORD_<USUARIO>`, o se pegó sin comillas simples. Generalo de nuevo y reiniciá |
| En la web entro con `prueba1` | El front está en modo prueba (`npm run dev`). Usá `npm run dev:api` con el backend levantado, o la imagen Docker |
| "Este archivo es de otro usuario" en modo prueba | Es un caso simulado de los mocks (nombre de archivo con `nacion`). En modo real se decide por el contenido |
| Siempre pide elegir la cuenta | Hay más de una cuenta posible para ese formato y moneda. Agregá un `identificador` que figure en el archivo |
| `pip install -e` falla con "setup.py not found" (macOS) | Estás usando el Python 3.9 del sistema. Creá el venv con Python 3.12 |
| `No such command` en `ff3imp` | El código instalado es de otra rama: `git checkout main && git pull && pip install -e ".[dev]"` |
| El resumen no cierra contra su total | El lote se rechaza entero a propósito. Revisá si el PDF está completo o si cambió el formato del banco |
| `FF3_URL` no responde desde el contenedor | El contenedor tiene que llegar a Firefly por red: probá `docker compose exec ff3imp ff3imp accounts --user usuario1` |

---

## Licencia

[GNU AGPL v3](LICENSE).
