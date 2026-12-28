# Contrato de la API — v0.6

Contrato entre `frontend/` y `backend/`. Lo mantiene el agente de back; los cambios van en su propio PR, con versión nueva y entrada en el [changelog](#changelog). El front pide cambios en [Pendientes](#pendientes).

Los datos de los ejemplos son ficticios.

## Endpoints

| Método | Ruta | Uso |
|---|---|---|
| POST | [`/api/auth/login`](#post-apiauthlogin) | Inicia sesión |
| POST | [`/api/auth/logout`](#post-apiauthlogout) | Cierra la sesión |
| GET | [`/api/me`](#get-apime) | Usuario logueado |
| PUT | [`/api/me/nombre`](#put-apimenombre) | Cambia el nombre que se muestra |
| PUT | [`/api/me/password`](#put-apimepassword) | Cambia su contraseña |
| PUT | [`/api/me/token`](#put-apimetoken) | Carga su token de Firefly |
| GET | [`/api/usuarios`](#get-apiusuarios) | Lista de usuarios (administrador) |
| POST | [`/api/usuarios`](#post-apiusuarios) | Crea un usuario (administrador) |
| PATCH | [`/api/usuarios/{usuario}`](#patch-apiusuariosusuario) | Activa o desactiva (administrador) |
| POST | [`/api/usuarios/{usuario}/password`](#post-apiusuariosusuariopassword) | Contraseña provisoria (administrador) |
| GET | [`/api/configuracion/cuentas`](#get-apiconfiguracioncuentas) | Cuentas configuradas y disponibles |
| POST | [`/api/configuracion/cuentas`](#post-apiconfiguracioncuentas) | Agrega una cuenta |
| PUT | [`/api/configuracion/cuentas/{clave}`](#put-apiconfiguracioncuentasclave) | Cambia una cuenta |
| DELETE | [`/api/configuracion/cuentas/{clave}`](#delete-apiconfiguracioncuentasclave) | Quita una cuenta |
| GET | [`/api/cuentas`](#get-apicuentas) | Cuentas del usuario |
| GET | [`/api/categorias`](#get-apicategorias) | Categorías del usuario |
| POST | [`/api/subidas`](#post-apisubidas) | Sube uno o más archivos |
| GET | [`/api/subidas`](#get-apisubidas) | Historial |
| GET | [`/api/subidas/{id}`](#get-apisubidasid) | Estado de una subida |
| DELETE | [`/api/subidas/{id}`](#delete-apisubidasid) | Descarta una subida no cargada |
| POST | [`/api/subidas/{id}/cuenta`](#post-apisubidasidcuenta) | Asigna o cambia la cuenta |
| GET | [`/api/subidas/{id}/plan`](#get-apisubidasidplan) | Movimientos para revisar |
| PATCH | [`/api/subidas/{id}/movimientos/{mid}`](#patch-apisubidasidmovimientosmid) | Corrige un movimiento |
| POST | [`/api/subidas/{id}/cargar`](#post-apisubidasidcargar) | Carga en Firefly |

---

## Convenciones

- **Formato.** JSON en UTF-8, salvo la subida de archivos (`multipart/form-data`).
- **Importes.** Texto con punto decimal y dos decimales: `"-480984.00"`. Negativo = sale de la cuenta. No convertirlos a `number` para sumar: los totales vienen calculados.
- **Moneda.** `"ARS"` o `"USD"`.
- **Fechas.** `"AAAA-MM-DD"`, sin hora ni zona: no pasarlas por `new Date()`, que puede correrlas un día.
- **Momentos.** ISO 8601 con zona: `"2026-12-20T10:15:00-03:00"`.
- **Ids.** Texto opaco; no interpretar su contenido.
- **Campos sin valor.** Van siempre, con `null`. Las listas vacías van como `[]`.
- **Compatibilidad.** El cliente ignora los campos y `flags` que no conoce.

### Sesión

Cookie `ff3imp_sesion`: `HttpOnly`, `SameSite=Strict` y `Secure` cuando se sirve por HTTPS. Vence a las 12 horas del login. Todos los endpoints la exigen, menos el login; sin sesión válida responden `401 no_autenticado`.

Cada usuario ve solo lo suyo: una subida de otro usuario responde `404`, igual que una que no existe.

### Errores

Todos los errores tienen esta forma. `mensaje` está en español y se puede mostrar tal cual; `detalle` es un objeto, `{}` si no hay nada que agregar.

```json
{
  "error": {
    "codigo": "estado_invalido",
    "mensaje": "La subida ya se cargó y no se puede modificar.",
    "detalle": { "estado": "cargado" }
  }
}
```

| HTTP | `codigo` | Cuándo |
|---|---|---|
| 401 | `no_autenticado` | No hay sesión o venció |
| 401 | `credenciales_invalidas` | Usuario o contraseña incorrectos (solo login) |
| 403 | `cambiar_password` | Entró con una contraseña provisoria y tiene que cambiarla antes de seguir |
| 403 | `no_autorizado` | Es solo para el administrador |
| 404 | `no_encontrado` | Lo pedido no existe o es de otro usuario |
| 409 | `estado_invalido` | El estado actual no permite la operación; `detalle.estado` lo indica |
| 409 | `cuenta_no_coincide` | La cuenta elegida contradice lo que dice el archivo |
| 409 | `falta_token` | El usuario todavía no cargó su token de Firefly |
| 409 | `definido_en_servidor` | La contraseña, el token o el acceso de ese usuario se cambian en el servidor |
| 409 | `token_de_otro_usuario` | El token no es del Firefly de este usuario |
| 409 | `usuario_existente` | Ya hay un usuario con ese nombre |
| 409 | `cuenta_en_uso` | La cuenta tiene subidas, o la usa otra cuenta |
| 413 | `archivo_muy_grande` | Un archivo supera los 20 MB; `detalle.archivo` indica cuál |
| 422 | `validacion` | Datos inválidos; `detalle.campos` es un objeto `campo → mensaje` |
| 429 | `demasiados_intentos` | Demasiados logins fallidos; `detalle.reintentar_en` son segundos |
| 500 | `interno` | Error inesperado |
| 502 | `firefly_error` | Firefly no responde o rechazó el token |

`401`, `403 cambiar_password`, `422` y `500` pueden aparecer en cualquier endpoint, y `409 falta_token` en todos los que indican `502 firefly_error`. Los demás se indican en cada uno.

Que un **archivo** se rechace no es un error HTTP: la subida queda en estado `rechazado`, con su motivo.

---

## Objetos

### Subida

La misma forma en todos los endpoints que devuelven subidas.

| Campo | Tipo | Descripción |
|---|---|---|
| `id` | texto | |
| `archivo` | texto | Nombre original del archivo |
| `creada` | momento | |
| `estado` | texto | Ver abajo |
| `motivo_rechazo` | objeto \| `null` | `{codigo, mensaje}`, solo si `estado` es `rechazado` |
| `formato` | texto \| `null` | Lector detectado; `null` si no se reconoció |
| `cuenta` | texto \| `null` | `clave` de [`/api/cuentas`](#get-apicuentas) |
| `cuenta_asignada_por` | texto \| `null` | Cómo se asignó la cuenta; ver abajo. `null` si no tiene, o si se asignó antes de la v0.4 |
| `cuentas_posibles` | lista de texto | Claves que acepta [`POST /cuenta`](#post-apisubidasidcuenta); `[]` si no hay nada para elegir. Ver abajo |
| `periodo` | objeto \| `null` | `{desde, hasta}`, fechas inclusive |
| `control_saldo` | lista \| `null` | Un control por moneda; `null` si el archivo no se leyó o no trae saldos |
| `resumen` | [Resumen](#resumen) \| `null` | `null` hasta que se pide el plan por primera vez |
| `subida_anterior` | objeto \| `null` | `{id, creada, estado}` de la última subida del usuario con el mismo archivo |
| `resultado` | [Resultado](#resultado) \| `null` | `null` hasta que termina un intento de carga |

**`estado`**

```
detectando → requiere_cuenta → listo_para_revisar ⇄ cargando → cargado
     └──────────────┴──→ rechazado
```

| Estado | Qué significa | Qué se puede hacer |
|---|---|---|
| `detectando` | Se está leyendo el archivo | Esperar |
| `requiere_cuenta` | Hay más de una cuenta posible | Asignar cuenta, descartar |
| `listo_para_revisar` | Leído y con cuenta | Ver plan, corregir, cambiar la cuenta, cargar, descartar |
| `cargando` | Se está cargando en Firefly | Ver plan, esperar |
| `cargado` | Todo cargado | Ver plan |
| `rechazado` | No se puede cargar | Descartar |

Si la cuenta se asigna sola, pasa directo de `detectando` a `listo_para_revisar`. Una carga con errores vuelve de `cargando` a `listo_para_revisar`, y una subida cuyo [lote](#lote) se deshizo, también.

**`cuenta_asignada_por`**

| Valor | Cuándo |
|---|---|
| `identificador` | El archivo nombra una tarjeta o un identificador de la cuenta |
| `formato` | El archivo no dice de qué cuenta es, y es la única compatible del usuario. Conviene mostrarlo: podría ser de otra persona |
| `usuario` | La eligió el usuario |

**`cuentas_posibles`**

- En `requiere_cuenta`, las cuentas para elegir. Puede ser una sola, si el archivo también coincide con una cuenta de otro usuario.
- En `listo_para_revisar`, las cuentas compatibles, incluida la actual, si hay más de una y todavía no se cargó ningún movimiento. Si no, `[]`: la cuenta no se puede cambiar.
- En los demás estados, `[]`.

Una cuenta es compatible si acepta el formato, es de la moneda del archivo y no contradice la tarjeta que nombra.

**`motivo_rechazo.codigo`**

| Código | Cuándo |
|---|---|
| `formato_desconocido` | Ningún lector reconoce el archivo |
| `archivo_ilegible` | Se reconoció el formato, pero no se pudo leer |
| `cuenta_de_otro_usuario` | El archivo es de una cuenta de otro usuario |
| `sin_cuenta_para_formato` | El usuario no tiene ninguna cuenta compatible: que acepte ese formato, en la moneda del archivo y con la tarjeta que nombra |
| `saldo_no_cierra` | El control de saldo no cierra al centavo; `control_saldo` muestra la diferencia |

**`formato`**: `visa_galicia_v1`, `visa_galicia_v2`, `visa_nacion`, `mp_mastercard_pdf`, `galicia_xlsx`, `bna_csv`, `mp_csv`, `payoneer_csv`.

**`control_saldo[]`**: `{moneda, saldo_anterior, movimientos, saldo_actual, diferencia, cierra}`. `movimientos` es la suma de los movimientos con el signo del extracto, y `diferencia = saldo_anterior + movimientos − saldo_actual`. En una tarjeta los saldos son deuda, así que un consumo suma, al revés que en `importe`.

### Resumen

| Campo | Descripción |
|---|---|
| `total` | Movimientos del plan = `nuevos + duplicados + excluidos`. Incluye el [ajuste](#consumos-en-dólares) |
| `nuevos`, `duplicados`, `excluidos` | Cantidad por `estado` |
| `transferencias` | De los nuevos, cuántos son transferencias |
| `sin_categoria` | De los nuevos, cuántos no tienen categoría (las transferencias y el ajuste no cuentan) |
| `totales` | Por moneda, solo de los nuevos y sin el ajuste: `{moneda, entradas, salidas}`. `salidas` es negativo |

### Movimiento

| Campo | Tipo | Descripción |
|---|---|---|
| `id` | texto | Único dentro de la subida |
| `fecha` | fecha | Ya ajustada por la regla de cuotas |
| `descripcion` | texto | |
| `importe`, `moneda` | texto | Como figuran en el extracto: un consumo en dólares va en `USD` aunque la cuenta sea en pesos |
| `cuota` | texto \| `null` | `"05/12"` |
| `tipo` | texto | `gasto`, `ingreso` o `transferencia` |
| `contraparte` | texto \| `null` | `clave` de la otra cuenta; solo en transferencias |
| `categoria` | texto \| `null` | `nombre` de [`/api/categorias`](#get-apicategorias) |
| `categoria_origen` | texto \| `null` | `regla`, `cache`, `haiku` o `manual`; `null` si no tiene categoría |
| `estado` | texto | `nuevo`, `duplicado` (ya estaba en Firefly) o `excluido` (lo sacó el usuario) |
| `flags` | lista de texto | `sin_categoria`, `posible_transferencia`, `ajuste_dolares` |
| `cargado` | booleano | Si esta subida ya lo cargó en Firefly |

### Consumos en dólares

En una tarjeta en pesos, Firefly guarda cada consumo o pago en dólares como $ 0,01, con los dólares como moneda extranjera. La API no expone ese centavo: muestra el importe real en `USD`.

Para que los centavos no muevan el saldo, el plan agrega un movimiento que los compensa, reconocible por el flag `ajuste_dolares`:

- Es uno por subida, el último de la lista, y solo existe si hay centavos que compensar.
- No está en el extracto. Va en `ARS`, con fecha del cierre, y es `ingreso` o `gasto` según el signo.
- No lleva categoría ni el flag `sin_categoria`.
- No se puede modificar. El back lo recalcula cuando se excluye o se vuelve a incluir un movimiento en `USD`: después de ese cambio hay que volver a pedir el plan.

### Resultado

Refleja el total de la subida aunque se haya cargado en varios intentos.

| Campo | Descripción |
|---|---|
| `finalizado` | Momento en que terminó el último intento |
| `cargados` | Movimientos con `cargado: true` |
| `salteados` | Duplicados y excluidos |
| `errores` | Del último intento: lista de `{movimiento_id, mensaje}` |
| `lotes` | Lista de [Lote](#lote), del más viejo al más nuevo |

### Lote

Cada intento de carga que creó algo en Firefly es un lote. Todo lo que creó lleva el tag `ff3imp:<lote_id>`, así que sirve para encontrarlo en Firefly y para deshacerlo.

| Campo | Tipo | Descripción |
|---|---|---|
| `lote_id` | texto | `"2026-12-26T14-05-lote-001"`. Mostrarlo tal cual |
| `creado` | momento | Cuándo empezó el intento |
| `cargados` | número | Transacciones que creó. No cambia si después se revierte |
| `revertido` | momento \| `null` | Cuándo se deshizo, si se deshizo |

Un lote se deshace solo por línea de comandos (`ff3imp rollback`); la API no lo permite. Al deshacerlo, los movimientos borrados de Firefly vuelven a `cargado: false` y la subida, a `listo_para_revisar`: se puede corregir y cargar de nuevo, y eso crea otro lote.

---

## Sesión

### `POST /api/auth/login`

```json
{ "usuario": "usuario1", "password": "una-contraseña" }
```

`200`, con la cookie de sesión:

```json
{
  "usuario": "usuario1", "nombre": "persona", "nombre_personalizado": false,
  "admin": true, "gestion": "servidor", "debe_cambiar_password": false, "tiene_token": true
}
```

Los campos están en [`/api/me`](#get-apime).

Errores: `401 credenciales_invalidas` (no aclara si falló el usuario o la contraseña, ni si está desactivado), `429 demasiados_intentos`.

```json
{
  "error": {
    "codigo": "credenciales_invalidas",
    "mensaje": "Usuario o contraseña incorrectos.",
    "detalle": {}
  }
}
```

### `POST /api/auth/logout`

Sin cuerpo. `204`, sin cuerpo, y borra la cookie.

### `GET /api/me`

La misma forma que devuelve el login.

| Campo | Tipo | Descripción |
|---|---|---|
| `usuario` | texto | El del login. No cambia |
| `nombre` | texto | Solo para mostrar; ver abajo. Nunca viene vacío |
| `nombre_personalizado` | booleano | Si la persona eligió `nombre`. `false`: es el valor por defecto |
| `admin` | booleano | Si puede administrar [usuarios](#usuarios) |
| `gestion` | texto | `servidor`: su contraseña y su token están en el `.env` y no se cambian por la web. `web`: los cambia desde su perfil |
| `debe_cambiar_password` | booleano | Entró con una contraseña provisoria |
| `tiene_token` | booleano | Si hay un token de Firefly cargado. El token nunca se devuelve |

`200`:

```json
{
  "usuario": "usuario1", "nombre": "persona", "nombre_personalizado": false,
  "admin": true, "gestion": "servidor", "debe_cambiar_password": false, "tiene_token": true
}
```

**`nombre`** es, en este orden:

1. El que eligió la persona con [`PUT /api/me/nombre`](#put-apimenombre).
2. Lo que va antes de la @ en el email de su usuario de Firefly, hasta 40 caracteres.
3. `usuario`, si todavía no se conoce el email.

El back guarda el email cuando lo lee: al cargar el token o, si el token está en el servidor, al iniciar sesión. En el login espera a Firefly unos segundos como mucho y solo si todavía no lo conoce; si no responde, entra igual y lo intenta en el próximo. `GET /api/me` nunca consulta Firefly.

**Primer ingreso** de un usuario creado por la web, en este orden:

1. `debe_cambiar_password: true` → solo funcionan `GET /api/me`, `PUT /api/me/password` y el logout. Lo demás responde `403 cambiar_password`.
2. `tiene_token: false` → lo que necesita Firefly responde `409 falta_token`. Se carga con `PUT /api/me/token`.
3. Sin cuentas → se agregan en [Configuración de cuentas](#configuración-de-cuentas).

### `PUT /api/me/nombre`

Sea cual sea la `gestion`.

```json
{ "nombre": "Persona Ejemplo" }
```

De 1 a 40 caracteres, en una sola línea y sin contar los espacios de los extremos, que se quitan. Se puede repetir entre usuarios: no identifica a nadie. `null` vuelve al valor por defecto; el campo es obligatorio.

`200`, con la misma forma que [`/api/me`](#get-apime):

```json
{
  "usuario": "usuario1", "nombre": "Persona Ejemplo", "nombre_personalizado": true,
  "admin": true, "gestion": "servidor", "debe_cambiar_password": false, "tiene_token": true
}
```

Errores: `422 validacion`.

### `PUT /api/me/password`

```json
{ "actual": "provisoria-ficticia", "nueva": "una-frase-larga-propia" }
```

`204`, sin cuerpo. Renueva la cookie de esta sesión y cierra las demás del usuario. `nueva` tiene que tener 12 caracteres o más, hasta 72 bytes, y ser distinta de la actual.

Errores: `409 definido_en_servidor`, `422 validacion` (también si `actual` no es correcta, para no confundirlo con una sesión vencida), `429 demasiados_intentos`.

### `PUT /api/me/token`

```json
{ "token": "token-ficticio" }
```

El back lo prueba contra Firefly, solo con lecturas, y lo guarda cifrado. `usuario_firefly` es el email de la cuenta a la que pertenece: mostrarlo, para que la persona confirme que es la suya. Puede cambiar el `nombre` por defecto: después hay que volver a pedir `/api/me`. `200`:

```json
{ "usuario_firefly": "persona@example.com" }
```

Errores:

- `409 definido_en_servidor`.
- `409 token_de_otro_usuario`: el token es del Firefly de otro usuario de la app, o no es del mismo Firefly con el que ya se configuraron cuentas. No se guarda.
- `422 validacion`: Firefly no lo acepta.
- `502 firefly_error`: Firefly no responde.

El front no guarda el token ni la contraseña, y avisa si la página no está en HTTPS: viajarían sin cifrar.

---

## Usuarios

Solo para el administrador; a los demás les responde `403 no_autorizado`. Quién es administrador se define en el servidor. Administrar usuarios no permite ver sus tokens, sus cuentas ni sus subidas.

### Usuario

| Campo | Tipo | Descripción |
|---|---|---|
| `usuario` | texto | No se puede cambiar |
| `nombre` | texto \| `null` | El que eligió la persona; `null` si no eligió ninguno. No se completa con el de Firefly, para no mostrarle al administrador parte del email de otros. Mostrarlo junto a `usuario`, no en su lugar |
| `admin`, `gestion`, `debe_cambiar_password`, `tiene_token` | | Como en [`/api/me`](#get-apime) |
| `activo` | booleano | Si puede entrar |
| `creado` | momento \| `null` | `null` si está definido en el servidor |

Los usuarios no se borran, para conservar su historial: se desactivan.

### `GET /api/usuarios`

`200`, el administrador primero y después por nombre:

```json
{
  "usuarios": [
    { "usuario": "usuario1", "nombre": "Persona Ejemplo", "admin": true, "gestion": "servidor", "debe_cambiar_password": false, "tiene_token": true, "activo": true, "creado": null },
    { "usuario": "usuario2", "nombre": null, "admin": false, "gestion": "web", "debe_cambiar_password": true, "tiene_token": false, "activo": true, "creado": "2026-12-28T10:15:00-03:00" }
  ]
}
```

### `POST /api/usuarios`

```json
{ "usuario": "usuario2" }
```

`usuario`: de 3 a 30 letras minúsculas sin acento, números o `_`. El back genera la contraseña provisoria y la devuelve **solo en esta respuesta**. `201`:

```json
{
  "usuario": { "usuario": "usuario2", "nombre": null, "admin": false, "gestion": "web", "debe_cambiar_password": true, "tiene_token": false, "activo": true, "creado": "2026-12-28T10:15:00-03:00" },
  "password_provisoria": "provisoria-ficticia"
}
```

Errores: `409 usuario_existente` (también si está desactivado), `422 validacion`.

### `PATCH /api/usuarios/{usuario}`

```json
{ "activo": false }
```

`200`, con el [Usuario](#usuario). Al desactivarlo se cierran sus sesiones; una carga en curso termina. Su token queda guardado, por si se lo reactiva: para anularlo, se elimina en Firefly.

Errores: `404 no_encontrado`, `409 definido_en_servidor`, `422 validacion`.

### `POST /api/usuarios/{usuario}/password`

Sin cuerpo. Reemplaza la contraseña por una provisoria y cierra las sesiones del usuario. `200`, con la misma forma que `POST /api/usuarios`.

Errores: `404 no_encontrado`, `409 definido_en_servidor`.

---

## Configuración de cuentas

Cada usuario configura las suyas, sea cual sea su `gestion`. Los cambios valen desde la próxima subida: las que ya están en revisión no se recalculan.

### Cuenta configurada

| Campo | Tipo | Descripción |
|---|---|---|
| `clave` | texto | La genera el back a partir del nombre. No cambia |
| `ff3_id` | texto \| `null` | Cuenta de Firefly. No cambia. `null` solo si vino así de `cuentas.yaml` |
| `nombre` | texto | El de Firefly |
| `moneda` | texto | La de Firefly. No cambia |
| `formatos` | lista de texto | Archivos que recibe. `[]`: solo contraparte de transferencias |
| `tarjetas` | lista de texto | Últimos 4 dígitos, como texto: `"0123"` |
| `identificadores` | lista de texto | Número de cuenta, CBU, alias o CUIT que figuran en el archivo |
| `pagos_desde` | objeto | En una tarjeta, la `clave` de la cuenta que la paga, por moneda del pago: `{"ARS": "galicia_ca"}`. `{}` si no hay |
| `transferencias` | lista | `{match, cuenta}`: si la descripción coincide con `match`, la otra cuenta es `cuenta`. Gana la primera |

`match` es una expresión regular, sin distinguir mayúsculas, de hasta 200 caracteres. Para no pedírsela a la persona, el front puede ofrecer "empieza con" y armar `^` más el texto escapado.

### `GET /api/configuracion/cuentas`

- `disponibles`: cuentas de activo de Firefly, activas y todavía sin configurar, en una moneda que la app maneja.
- `formatos`: los que existen. `tarjeta` indica si corresponde pedir `tarjetas` y `pagos_desde`.

`200`:

```json
{
  "configuradas": [
    {
      "clave": "galicia_ca", "ff3_id": "101", "nombre": "Caja de ahorro Galicia", "moneda": "ARS",
      "formatos": ["galicia_xlsx"], "tarjetas": [], "identificadores": ["1234567"], "pagos_desde": {},
      "transferencias": [{ "match": "^PAGO TARJETA VISA", "cuenta": "visa_galicia" }]
    },
    {
      "clave": "visa_galicia", "ff3_id": "102", "nombre": "Visa Galicia", "moneda": "ARS",
      "formatos": ["visa_galicia_v1", "visa_galicia_v2"], "tarjetas": ["1234"], "identificadores": [],
      "pagos_desde": { "ARS": "galicia_ca" }, "transferencias": []
    }
  ],
  "disponibles": [
    { "ff3_id": "103", "nombre": "Mercado Pago", "moneda": "ARS" }
  ],
  "formatos": [
    { "formato": "visa_galicia_v1", "nombre": "Visa Galicia, hasta abril de 2026 (PDF)", "tarjeta": true },
    { "formato": "visa_galicia_v2", "nombre": "Visa Galicia, desde mayo de 2026 (PDF)", "tarjeta": true },
    { "formato": "visa_nacion", "nombre": "Visa Nación (PDF)", "tarjeta": true },
    { "formato": "mp_mastercard_pdf", "nombre": "Mastercard de Mercado Pago (PDF)", "tarjeta": true },
    { "formato": "galicia_xlsx", "nombre": "Banco Galicia (Excel)", "tarjeta": false },
    { "formato": "bna_csv", "nombre": "Banco Nación (CSV)", "tarjeta": false },
    { "formato": "mp_csv", "nombre": "Mercado Pago (CSV)", "tarjeta": false },
    { "formato": "payoneer_csv", "nombre": "Payoneer (CSV)", "tarjeta": false }
  ]
}
```

Errores: `409 falta_token`, `502 firefly_error`.

### `POST /api/configuracion/cuentas`

`ff3_id` tiene que ser una de `disponibles`. Los demás campos son opcionales.

```json
{
  "ff3_id": "103", "formatos": ["mp_csv"], "tarjetas": [], "identificadores": [],
  "pagos_desde": {}, "transferencias": []
}
```

`201`:

```json
{
  "clave": "mercado_pago", "ff3_id": "103", "nombre": "Mercado Pago", "moneda": "ARS",
  "formatos": ["mp_csv"], "tarjetas": [], "identificadores": [], "pagos_desde": {}, "transferencias": []
}
```

Errores: `409 falta_token`, `422 validacion`, `502 firefly_error`. `422` incluye que `pagos_desde` o `transferencias` nombren la misma cuenta o una que no existe, y que la cuenta de `pagos_desde` sea de otra moneda.

### `PUT /api/configuracion/cuentas/{clave}`

Reemplaza todos los campos editables: hay que enviarlos completos, también los que no cambian.

```json
{
  "formatos": ["visa_galicia_v2"], "tarjetas": ["1234", "5678"], "identificadores": [],
  "pagos_desde": { "ARS": "galicia_ca" }, "transferencias": []
}
```

`200`, con la [Cuenta configurada](#cuenta-configurada). Errores: los de `POST`, y `404 no_encontrado`.

### `DELETE /api/configuracion/cuentas/{clave}`

La quita de la app; en Firefly no cambia nada. `204`, sin cuerpo.

Errores: `404 no_encontrado`, `409 cuenta_en_uso` si tiene subidas en el historial o la nombra otra cuenta. Para que deje de recibir archivos alcanza con `formatos: []`.

---

## Catálogos

### `GET /api/cuentas`

`nombre` es el que tiene la cuenta en Firefly. Una cuenta con `formatos: []` no recibe archivos: solo sirve como contraparte de transferencias.

`200`:

```json
{
  "cuentas": [
    { "clave": "galicia_ca", "nombre": "Caja de ahorro Galicia", "moneda": "ARS", "formatos": ["galicia_xlsx"] },
    { "clave": "visa_galicia", "nombre": "Visa Galicia", "moneda": "ARS", "formatos": ["visa_galicia_v1", "visa_galicia_v2"] },
    { "clave": "mp_cuenta", "nombre": "Mercado Pago", "moneda": "ARS", "formatos": ["mp_csv"] },
    { "clave": "mp_ahorro", "nombre": "Mercado Pago ahorro", "moneda": "ARS", "formatos": ["mp_csv"] },
    { "clave": "payoneer", "nombre": "Payoneer", "moneda": "USD", "formatos": ["payoneer_csv"] },
    { "clave": "fima", "nombre": "Fondo Fima", "moneda": "ARS", "formatos": [] }
  ]
}
```

Errores: `502 firefly_error`.

### `GET /api/categorias`

Ordenadas por nombre. Se crean solo en Firefly.

`200`:

```json
{
  "categorias": [
    { "id": "4", "nombre": "Banco" },
    { "id": "2", "nombre": "Movilidad" },
    { "id": "1", "nombre": "Salud" },
    { "id": "3", "nombre": "Servicios" },
    { "id": "5", "nombre": "Supermercado" }
  ]
}
```

Errores: `502 firefly_error`.

---

## Subidas

### `POST /api/subidas`

`multipart/form-data` con el campo `archivos` repetido, uno por archivo. Hasta 20 archivos de 20 MB cada uno.

`201`, con una subida por archivo y en el mismo orden. Responde cuando terminó la detección, así que lo normal es no recibir `detectando`; si llega, consultar [`GET /api/subidas/{id}`](#get-apisubidasid).

El ejemplo muestra los cinco casos: cuenta detectada, cuenta por elegir, archivo de otro usuario, saldo que no cierra y cuenta asignada por formato.

```json
{
  "subidas": [
    {
      "id": "s_a1",
      "archivo": "resumen_visa_dic_2026.pdf",
      "creada": "2026-12-20T10:15:00-03:00",
      "estado": "listo_para_revisar",
      "motivo_rechazo": null,
      "formato": "visa_galicia_v2",
      "cuenta": "visa_galicia",
      "cuenta_asignada_por": "identificador",
      "cuentas_posibles": [],
      "periodo": { "desde": "2026-11-20", "hasta": "2026-12-17" },
      "control_saldo": [
        {
          "moneda": "ARS",
          "saldo_anterior": "350000.00",
          "movimientos": "165877.01",
          "saldo_actual": "515877.01",
          "diferencia": "0.00",
          "cierra": true
        },
        {
          "moneda": "USD",
          "saldo_anterior": "0.00",
          "movimientos": "6.77",
          "saldo_actual": "6.77",
          "diferencia": "0.00",
          "cierra": true
        }
      ],
      "resumen": null,
      "subida_anterior": null,
      "resultado": null
    },
    {
      "id": "s_a2",
      "archivo": "movimientos.csv",
      "creada": "2026-12-20T10:15:01-03:00",
      "estado": "requiere_cuenta",
      "motivo_rechazo": null,
      "formato": "mp_csv",
      "cuenta": null,
      "cuenta_asignada_por": null,
      "cuentas_posibles": ["mp_cuenta", "mp_ahorro"],
      "periodo": null,
      "control_saldo": null,
      "resumen": null,
      "subida_anterior": null,
      "resultado": null
    },
    {
      "id": "s_a3",
      "archivo": "resumen_nacion.pdf",
      "creada": "2026-12-20T10:15:02-03:00",
      "estado": "rechazado",
      "motivo_rechazo": {
        "codigo": "cuenta_de_otro_usuario",
        "mensaje": "Este archivo es de la cuenta visa_nacion del otro usuario."
      },
      "formato": "visa_nacion",
      "cuenta": null,
      "cuenta_asignada_por": null,
      "cuentas_posibles": [],
      "periodo": null,
      "control_saldo": null,
      "resumen": null,
      "subida_anterior": null,
      "resultado": null
    },
    {
      "id": "s_a4",
      "archivo": "resumen_visa_nov_2026.pdf",
      "creada": "2026-12-20T10:15:03-03:00",
      "estado": "rechazado",
      "motivo_rechazo": {
        "codigo": "saldo_no_cierra",
        "mensaje": "El control de saldo no cierra: hay una diferencia de 1500.00 ARS."
      },
      "formato": "visa_galicia_v2",
      "cuenta": "visa_galicia",
      "cuenta_asignada_por": "identificador",
      "cuentas_posibles": [],
      "periodo": { "desde": "2026-10-23", "hasta": "2026-11-19" },
      "control_saldo": [
        {
          "moneda": "ARS",
          "saldo_anterior": "280000.00",
          "movimientos": "71500.00",
          "saldo_actual": "350000.00",
          "diferencia": "1500.00",
          "cierra": false
        }
      ],
      "resumen": null,
      "subida_anterior": {
        "id": "s_90",
        "creada": "2026-12-19T18:02:00-03:00",
        "estado": "rechazado"
      },
      "resultado": null
    },
    {
      "id": "s_a5",
      "archivo": "extracto_galicia.xlsx",
      "creada": "2026-12-20T10:15:04-03:00",
      "estado": "listo_para_revisar",
      "motivo_rechazo": null,
      "formato": "galicia_xlsx",
      "cuenta": "galicia_ca",
      "cuenta_asignada_por": "formato",
      "cuentas_posibles": [],
      "periodo": { "desde": "2026-12-01", "hasta": "2026-12-18" },
      "control_saldo": [
        {
          "moneda": "ARS",
          "saldo_anterior": "80000.00",
          "movimientos": "-15500.00",
          "saldo_actual": "64500.00",
          "diferencia": "0.00",
          "cierra": true
        }
      ],
      "resumen": null,
      "subida_anterior": null,
      "resultado": null
    }
  ]
}
```

Si `subida_anterior` no es `null`, el archivo ya se había subido: conviene avisarlo. Se puede seguir igual, porque lo ya cargado sale como `duplicado`.

Errores: `413 archivo_muy_grande` (no se procesa ningún archivo del pedido), `422 validacion` si no hay archivos o son demasiados.

### `GET /api/subidas`

Historial del usuario, de la más nueva a la más vieja, sin paginar. Incluye las rechazadas y las que no se cargaron.

`200`:

```json
{
  "subidas": [
    {
      "id": "s_80",
      "archivo": "resumen_visa_oct_2026.pdf",
      "creada": "2026-10-25T09:30:00-03:00",
      "estado": "cargado",
      "motivo_rechazo": null,
      "formato": "visa_galicia_v2",
      "cuenta": "visa_galicia",
      "cuenta_asignada_por": "identificador",
      "cuentas_posibles": [],
      "periodo": { "desde": "2026-09-25", "hasta": "2026-10-22" },
      "control_saldo": [
        {
          "moneda": "ARS",
          "saldo_anterior": "240000.00",
          "movimientos": "40000.00",
          "saldo_actual": "280000.00",
          "diferencia": "0.00",
          "cierra": true
        }
      ],
      "resumen": {
        "total": 12,
        "nuevos": 11,
        "duplicados": 1,
        "excluidos": 0,
        "transferencias": 1,
        "sin_categoria": 0,
        "totales": [{ "moneda": "ARS", "entradas": "240000.00", "salidas": "-275000.00" }]
      },
      "subida_anterior": null,
      "resultado": {
        "finalizado": "2026-10-25T09:41:12-03:00",
        "cargados": 11,
        "salteados": 1,
        "errores": [],
        "lotes": [
          {
            "lote_id": "2026-10-25T09-33-lote-001",
            "creado": "2026-10-25T09:33:05-03:00",
            "cargados": 11,
            "revertido": "2026-10-25T09:38:20-03:00"
          },
          {
            "lote_id": "2026-10-25T09-41-lote-001",
            "creado": "2026-10-25T09:41:03-03:00",
            "cargados": 11,
            "revertido": null
          }
        ]
      }
    }
  ]
}
```

El ejemplo se cargó, se deshizo y se volvió a cargar.

### `GET /api/subidas/{id}`

`200`: una [Subida](#subida). Sirve para seguir los estados `detectando` y `cargando`, consultando cada 2 segundos.

```json
{
  "id": "s_a1",
  "archivo": "resumen_visa_dic_2026.pdf",
  "creada": "2026-12-20T10:15:00-03:00",
  "estado": "listo_para_revisar",
  "motivo_rechazo": null,
  "formato": "visa_galicia_v2",
  "cuenta": "visa_galicia",
  "cuenta_asignada_por": "identificador",
  "cuentas_posibles": [],
  "periodo": { "desde": "2026-11-20", "hasta": "2026-12-17" },
  "control_saldo": [
    {
      "moneda": "ARS",
      "saldo_anterior": "350000.00",
      "movimientos": "165877.01",
      "saldo_actual": "515877.01",
      "diferencia": "0.00",
      "cierra": true
    },
    {
      "moneda": "USD",
      "saldo_anterior": "0.00",
      "movimientos": "6.77",
      "saldo_actual": "6.77",
      "diferencia": "0.00",
      "cierra": true
    }
  ],
  "resumen": {
    "total": 8,
    "nuevos": 6,
    "duplicados": 1,
    "excluidos": 1,
    "transferencias": 1,
    "sin_categoria": 1,
    "totales": [
      { "moneda": "ARS", "entradas": "350000.00", "salidas": "-513684.02" },
      { "moneda": "USD", "entradas": "0.00", "salidas": "-6.77" }
    ]
  },
  "subida_anterior": null,
  "resultado": {
    "finalizado": "2026-12-20T10:32:40-03:00",
    "cargados": 5,
    "salteados": 2,
    "errores": [
      { "movimiento_id": "m_4", "mensaje": "Firefly no respondió. Volvé a intentar la carga." }
    ],
    "lotes": [
      {
        "lote_id": "2026-12-20T10-32-lote-001",
        "creado": "2026-12-20T10:32:31-03:00",
        "cargados": 5,
        "revertido": null
      }
    ]
  }
}
```

El ejemplo es una carga con un error: volvió a `listo_para_revisar` y se puede reintentar.

Errores: `404 no_encontrado`.

### `DELETE /api/subidas/{id}`

Descarta la subida y su archivo. `204`, sin cuerpo.

Errores: `404 no_encontrado`, `409 estado_invalido` si está en `cargando` o `cargado`, o si ya se cargó alguno de sus movimientos.

### `POST /api/subidas/{id}/cuenta`

Asigna la cuenta en `requiere_cuenta` o la cambia en `listo_para_revisar`. Tiene que ser una de `cuentas_posibles`; `cuenta_asignada_por` pasa a `usuario`.

Cambiarla borra el plan con sus correcciones: `resumen` y `resultado` vuelven a `null` y el plan se arma de nuevo al pedirlo. Conviene avisarlo si `resumen` no es `null`. Elegir la misma cuenta no borra nada.

```json
{ "cuenta": "mp_cuenta" }
```

`200`: la [Subida](#subida) actualizada. El control de saldo se hace con la cuenta elegida, así que puede quedar en `listo_para_revisar` o en `rechazado`.

```json
{
  "id": "s_a2",
  "archivo": "movimientos.csv",
  "creada": "2026-12-20T10:15:01-03:00",
  "estado": "listo_para_revisar",
  "motivo_rechazo": null,
  "formato": "mp_csv",
  "cuenta": "mp_cuenta",
  "cuenta_asignada_por": "usuario",
  "cuentas_posibles": ["mp_cuenta", "mp_ahorro"],
  "periodo": { "desde": "2026-12-01", "hasta": "2026-12-19" },
  "control_saldo": null,
  "resumen": null,
  "subida_anterior": null,
  "resultado": null
}
```

Errores: `404 no_encontrado`, `409 estado_invalido` en cualquier otro estado, o si ya se cargó alguno de sus movimientos, `409 cuenta_no_coincide` (la subida no cambia), `422 validacion` si no está en `cuentas_posibles`.

```json
{
  "error": {
    "codigo": "cuenta_no_coincide",
    "mensaje": "El archivo no corresponde a la cuenta elegida.",
    "detalle": { "cuenta": "mp_cuenta" }
  }
}
```

---

## Revisión y carga

### `GET /api/subidas/{id}/plan`

La primera vez busca duplicados en Firefly y categoriza, así que puede tardar varios segundos. Después devuelve lo guardado, con las correcciones hechas. Los movimientos van en el orden del extracto, con el [ajuste](#consumos-en-dólares) al final.

`200`:

```json
{
  "subida": {
    "id": "s_a1",
    "archivo": "resumen_visa_dic_2026.pdf",
    "creada": "2026-12-20T10:15:00-03:00",
    "estado": "listo_para_revisar",
    "motivo_rechazo": null,
    "formato": "visa_galicia_v2",
    "cuenta": "visa_galicia",
    "cuenta_asignada_por": "identificador",
    "cuentas_posibles": [],
    "periodo": { "desde": "2026-11-20", "hasta": "2026-12-17" },
    "control_saldo": [
      {
        "moneda": "ARS",
        "saldo_anterior": "350000.00",
        "movimientos": "165877.01",
        "saldo_actual": "515877.01",
        "diferencia": "0.00",
        "cierra": true
      },
      {
        "moneda": "USD",
        "saldo_anterior": "0.00",
        "movimientos": "6.77",
        "saldo_actual": "6.77",
        "diferencia": "0.00",
        "cierra": true
      }
    ],
    "resumen": {
      "total": 8,
      "nuevos": 6,
      "duplicados": 1,
      "excluidos": 1,
      "transferencias": 1,
      "sin_categoria": 1,
      "totales": [
        { "moneda": "ARS", "entradas": "350000.00", "salidas": "-513684.02" },
        { "moneda": "USD", "entradas": "0.00", "salidas": "-6.77" }
      ]
    },
    "subida_anterior": null,
    "resultado": null
  },
  "movimientos": [
    {
      "id": "m_1",
      "fecha": "2026-12-05",
      "descripcion": "SU PAGO EN PESOS",
      "importe": "350000.00",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "transferencia",
      "contraparte": "galicia_ca",
      "categoria": null,
      "categoria_origen": null,
      "estado": "nuevo",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_2",
      "fecha": "2026-11-25",
      "descripcion": "OSDE 000000000000000",
      "importe": "-480984.00",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "gasto",
      "contraparte": null,
      "categoria": "Salud",
      "categoria_origen": "regla",
      "estado": "nuevo",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_3",
      "fecha": "2026-12-03",
      "descripcion": "SUPERMERCADO EJEMPLO",
      "importe": "-20200.02",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "gasto",
      "contraparte": null,
      "categoria": "Supermercado",
      "categoria_origen": "haiku",
      "estado": "nuevo",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_4",
      "fecha": "2026-12-14",
      "descripcion": "TIENDA EJEMPLO",
      "importe": "-12500.00",
      "moneda": "ARS",
      "cuota": "05/12",
      "tipo": "gasto",
      "contraparte": null,
      "categoria": null,
      "categoria_origen": null,
      "estado": "nuevo",
      "flags": ["sin_categoria"],
      "cargado": false
    },
    {
      "id": "m_5",
      "fecha": "2026-11-28",
      "descripcion": "MERPAGO*AUSOL",
      "importe": "-1192.99",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "gasto",
      "contraparte": null,
      "categoria": "Movilidad",
      "categoria_origen": "cache",
      "estado": "duplicado",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_6",
      "fecha": "2026-12-10",
      "descripcion": "KIOSCO EJEMPLO",
      "importe": "-1000.00",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "gasto",
      "contraparte": null,
      "categoria": "Supermercado",
      "categoria_origen": "manual",
      "estado": "excluido",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_7",
      "fecha": "2026-12-12",
      "descripcion": "SERVICIO WEB EJEMPLO",
      "importe": "-6.77",
      "moneda": "USD",
      "cuota": null,
      "tipo": "gasto",
      "contraparte": null,
      "categoria": "Servicios",
      "categoria_origen": "regla",
      "estado": "nuevo",
      "flags": [],
      "cargado": false
    },
    {
      "id": "m_8",
      "fecha": "2026-12-17",
      "descripcion": "Ajuste consumos en dólar",
      "importe": "0.01",
      "moneda": "ARS",
      "cuota": null,
      "tipo": "ingreso",
      "contraparte": null,
      "categoria": null,
      "categoria_origen": null,
      "estado": "nuevo",
      "flags": ["ajuste_dolares"],
      "cargado": false
    }
  ]
}
```

Errores: `404 no_encontrado`, `409 estado_invalido` en `detectando`, `requiere_cuenta` o `rechazado`, `502 firefly_error`.

### `PATCH /api/subidas/{id}/movimientos/{mid}`

Solo en `listo_para_revisar`. Cambian únicamente los campos enviados; hace falta al menos uno.

| Campo | Efecto |
|---|---|
| `categoria` | `nombre` de una categoría existente: queda con `categoria_origen: "manual"` y se recuerda como confirmada para ese comercio. Mandar la misma que ya tiene la confirma. `null` la saca, solo de este movimiento |
| `excluido` | `true` lo pasa a `excluido`; `false` lo vuelve a `nuevo` |
| `contraparte` | `clave` de otra cuenta del usuario: pasa a `transferencia` y pierde la categoría. `null` lo vuelve a `gasto` o `ingreso`, según el signo, y sin categoría |

El cambio afecta solo a este movimiento, no a otros del mismo comercio.

Ejemplo, corregir la categoría de `m_4`:

```json
{ "categoria": "Servicios" }
```

`200`, con el movimiento y el resumen recalculado:

```json
{
  "movimiento": {
    "id": "m_4",
    "fecha": "2026-12-14",
    "descripcion": "TIENDA EJEMPLO",
    "importe": "-12500.00",
    "moneda": "ARS",
    "cuota": "05/12",
    "tipo": "gasto",
    "contraparte": null,
    "categoria": "Servicios",
    "categoria_origen": "manual",
    "estado": "nuevo",
    "flags": [],
    "cargado": false
  },
  "resumen": {
    "total": 8,
    "nuevos": 6,
    "duplicados": 1,
    "excluidos": 1,
    "transferencias": 1,
    "sin_categoria": 0,
    "totales": [
      { "moneda": "ARS", "entradas": "350000.00", "salidas": "-513684.02" },
      { "moneda": "USD", "entradas": "0.00", "salidas": "-6.77" }
    ]
  }
}
```

Errores: `404 no_encontrado`, `409 estado_invalido` si la subida no está en `listo_para_revisar` o el movimiento es `duplicado`, ya está cargado o es el ajuste, `422 validacion` si la categoría o la cuenta no existen, si la contraparte es la misma cuenta, o si una transferencia recibe categoría.

```json
{
  "error": {
    "codigo": "validacion",
    "mensaje": "La categoría no existe en Firefly.",
    "detalle": { "campos": { "categoria": "No existe la categoría «Mascotas»." } }
  }
}
```

### `POST /api/subidas/{id}/cargar`

Sin cuerpo. Solo en `listo_para_revisar`. Carga los movimientos `nuevo` que todavía no se cargaron.

`202`: la carga sigue en segundo plano y la respuesta es la [Subida](#subida) en `cargando`. Consultar [`GET /api/subidas/{id}`](#get-apisubidasid) hasta que cambie el estado:

- `cargado`: terminó sin errores.
- `listo_para_revisar`: hubo errores, detallados en `resultado.errores`. Llamar de nuevo a `cargar` reintenta solo lo que falta.

Antes de cada alta se vuelve a controlar que no esté en Firefly; lo que aparezca ahí pasa a `duplicado`.

```json
{
  "id": "s_a1",
  "archivo": "resumen_visa_dic_2026.pdf",
  "creada": "2026-12-20T10:15:00-03:00",
  "estado": "cargando",
  "motivo_rechazo": null,
  "formato": "visa_galicia_v2",
  "cuenta": "visa_galicia",
  "cuenta_asignada_por": "identificador",
  "cuentas_posibles": [],
  "periodo": { "desde": "2026-11-20", "hasta": "2026-12-17" },
  "control_saldo": [
    {
      "moneda": "ARS",
      "saldo_anterior": "350000.00",
      "movimientos": "165877.01",
      "saldo_actual": "515877.01",
      "diferencia": "0.00",
      "cierra": true
    },
    {
      "moneda": "USD",
      "saldo_anterior": "0.00",
      "movimientos": "6.77",
      "saldo_actual": "6.77",
      "diferencia": "0.00",
      "cierra": true
    }
  ],
  "resumen": {
    "total": 8,
    "nuevos": 6,
    "duplicados": 1,
    "excluidos": 1,
    "transferencias": 1,
    "sin_categoria": 0,
    "totales": [
      { "moneda": "ARS", "entradas": "350000.00", "salidas": "-513684.02" },
      { "moneda": "USD", "entradas": "0.00", "salidas": "-6.77" }
    ]
  },
  "subida_anterior": null,
  "resultado": null
}
```

Errores: `404 no_encontrado`, `409 estado_invalido` si la subida no está en `listo_para_revisar`, si ya hay una carga en curso o si todavía no se pidió el plan.

---

## Pendientes

Pedidos del front. Agregar un ítem con la pantalla que lo necesita y un ejemplo del JSON; el back lo resuelve en una versión nueva y lo saca de acá.

Ninguno.

## Changelog

### v0.6 — 2026-12-28

- Nombre para mostrar: `GET /api/me` y el login suman `nombre` y `nombre_personalizado`, y [Usuario](#usuario) suma `nombre`.
- Endpoint nuevo: `PUT /api/me/nombre`.
- Ningún campo cambia de nombre ni de tipo.

### v0.5 — 2026-12-28

- Alta y administración de usuarios por la web: `/api/usuarios`, solo para el administrador.
- Cada usuario cambia su contraseña y carga su token: `/api/me/password` y `/api/me/token`.
- Cada usuario configura sus cuentas: `/api/configuracion/cuentas`. `GET /api/cuentas` no cambia.
- `GET /api/me` y el login suman `admin`, `gestion`, `debe_cambiar_password` y `tiene_token`.
- Errores nuevos: `cambiar_password`, `no_autorizado`, `falta_token`, `definido_en_servidor`, `token_de_otro_usuario`, `usuario_existente` y `cuenta_en_uso`.
- Ningún campo cambia de nombre ni de tipo.

### v0.4 — 2026-12-26

- Si el archivo no dice de qué cuenta es y hay una sola compatible, se asigna sin preguntar. `requiere_cuenta` queda para cuando hay más de una.
- Campo nuevo en la Subida: `cuenta_asignada_por`.
- `POST /api/subidas/{id}/cuenta` también cambia la cuenta en `listo_para_revisar`, mientras no se haya cargado nada. Para eso, `cuentas_posibles` puede venir con datos en ese estado.
- Ningún campo cambia de nombre ni de tipo.

### v0.3 — 2026-12-26

- `resultado` suma `lotes`: el `lote_id` de cada carga, para mostrarlo en el historial, y si se deshizo.
- Una subida `cargado` puede volver a `listo_para_revisar` si se deshace su lote. Ningún campo cambia de nombre ni de tipo.

### v0.2 — 2026-12-26

- `importe` y `moneda` van como figuran en el extracto, también en los consumos en dólares.
- Movimiento nuevo en el plan, con el flag `ajuste_dolares`, que compensa los centavos de los [consumos en dólares](#consumos-en-dólares). Ningún campo cambia de nombre ni de tipo.
- Los ejemplos de `s_a1` suman un consumo en dólares y su ajuste.

### v0.1 — 2026-12-25

Primera versión.
