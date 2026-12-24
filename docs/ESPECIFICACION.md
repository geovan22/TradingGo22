# AtalayaCoin: especificación técnica

Detalle que complementa a `CLAUDE.md` y a `CATALOGO.md`. Lo marcado con **(comprobar)** se confirma en demo antes de darlo por hecho.

## 1. Binance

### Direcciones

| Uso | URL base |
|---|---|
| Datos públicos, sin clave | `https://data-api.binance.vision` |
| Historial masivo en archivos | `https://data.binance.vision` |
| Demo | `https://demo-api.binance.com` |
| Demo, WebSocket API | `wss://demo-ws-api.binance.com/ws-api/v3` |
| Real | `https://api.binance.com` |
| Real, WebSocket API | `wss://ws-api.binance.com/ws-api/v3` |

### Historial masivo

Un archivo por par, temporalidad y mes. Revisado el 24/12/2026 con BTCUSDT en `1d`:

- Ruta: `/data/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2026-11.zip`, con un CSV dentro.
- Al agregar `.CHECKSUM` a la ruta se obtiene su SHA-256. Si no coincide, el archivo se descarta.
- El CSV no trae encabezado. Sus columnas son las mismas, y en el mismo orden, que las de `/api/v3/klines`.
- **Las fechas cambian de unidad:** diciembre de 2024 viene en milisegundos (13 cifras) y noviembre de 2026, en microsegundos (16 cifras). Reconocerla por el número de cifras.
- El mes en curso no está en los archivos mensuales: se completa con la API. El anterior puede tardar unos días en publicarse: el archivo de noviembre de 2026 tiene fecha del 8 de diciembre.

**Sincronizar un par** es buscar qué velas faltan en los últimos 3 años y pedir solo esas:

1. Un mes completo se pide a los archivos. Lo que no esté en ellos, a la API.
2. Cada mes se guarda al llegar. Si se interrumpe, la próxima vez sigue donde quedó.
3. Lo que siga faltando es un hueco que Binance tampoco tiene, y se informa. Ejemplo: el corte del 24/03/2023.
4. Un hueco al final significa que el par no está al día o que dejó de cotizar. Antes de la primera vela no hay hueco: el par aún no cotizaba.

### Clave de API

- Tipo Ed25519, con lectura y trading spot, restringida a la IP del servidor.
- **Retiros siempre desactivados.** La app comprueba los permisos al arrancar y no opera si están activos.
- Claves distintas para demo y para real. La de demo se crea dentro de Demo Trading.
- Desde casa, la IP puede cambiar. Si aparece el error `-2015`, revisar primero la IP autorizada.

### Entrada con stop y objetivo

La entrada, el stop y el objetivo se envían en **una sola lista de órdenes**. Así no queda un momento con la posición comprada y sin stop.

1. Opción preferida: `POST /api/v3/orderList/opoco`, que vende lo obtenido en la compra **(comprobar cómo trata la comisión)**.
2. Alternativa: `POST /api/v3/orderList/otoco`. Exige indicar la cantidad de salida, así que hay que descontar la comisión y redondear hacia abajo.
3. Si ninguna sirve: comprar y enviar OCO enseguida. Si la OCO falla, vender a mercado y avisar.

El stop usa `STOP_LOSS` (sale a mercado) y no `STOP_LOSS_LIMIT`, que en una caída brusca puede quedarse sin ejecutar.

### Filtros por par

Leerlos de `exchangeInfo` al arrancar y una vez al día. Nunca fijarlos en el código. Se guardan en `symbols`; quien los use los recibe con menos de un día, o se vuelven a pedir en ese momento.

| Filtro | Qué controla |
|---|---|
| `PRICE_FILTER` | Paso del precio |
| `LOT_SIZE` | Paso y mínimo de la cantidad |
| `NOTIONAL` | Valor mínimo de la orden |
| `PERCENT_PRICE_BY_SIDE` | Distancia máxima al precio actual |
| `MAX_NUM_ALGO_ORDERS` | Órdenes con stop abiertas por par |

Mínimos vistos el 22/12/2026: BTCUSDT y SOLUSDT, 5 USDT. DOGEUSDT, 1 USDT.

**Antes de comprar**, comprobar que la cantidad que quedará tras comisión y redondeo, valorada al precio del stop, supera el mínimo. Si no, rechazar la compra.

### Comisiones

- Leer la comisión real de la cuenta y de cada ejecución. Usar 0,1% por lado solo como valor inicial.
- La comisión puede cobrarse en la cripto comprada, en USDT o en BNB. Registrar la moneda.
- Los restos que no se pueden vender por ser menores al mínimo se registran aparte y no cuentan como posición abierta.

**Costo en R** = comisión de ida y vuelta / distancia al stop

| Distancia al stop | Costo con 0,2% ida y vuelta |
|---|---|
| 1% | 0,20 R |
| 2% | 0,10 R |
| 4% | 0,05 R |

Por eso las velas cortas, con stops cercanos, son más difíciles de ganar.

### Capital mínimo por par

Capital mínimo = mínimo del par × 1,2 × distancia al stop / riesgo por operación

Con riesgo de 1%:

| Par | Stop 2% | Stop 4% |
|---|---|---|
| Mínimo de 5 USDT (BTC, SOL) | 12 USDT | 24 USDT |
| Mínimo de 1 USDT (DOGE) | 2,4 USDT | 4,8 USDT |

La app muestra este cálculo al elegir una cripto y bloquea las que no alcanzan.

`GET /symbols` lo calcula con un stop del 4% y el riesgo configurado. En `problems` dice por qué no se puede operar un par:

- Binance no lo tiene en `TRADING`.
- Movió menos de 10 millones de USDT en 24 horas.
- El capital no alcanza, o falta configurarlo.
- El valor máximo por orden es menor que la orden mínima (mínimo del par × 1,2), o falta configurarlo.

### Seguimiento de órdenes

- Canal principal: eventos de la cuenta por WebSocket API, con `userDataStream.subscribe` o `userDataStream.subscribe.signature`.
- **No usar `listenKey` ni `/api/v3/userDataStream`:** Binance los retiró de Spot en 2026. Muchos ejemplos y librerías antiguas aún los usan.
- Respaldo: consultar las órdenes abiertas cada minuto y al reconectar.
- La conexión se corta a las 24 horas: reconectar y volver a comparar.

### Estados de una orden

`CREADA → ENVIADA → PARCIAL → EJECUTADA → CERRADA`

Salidas posibles: `RECHAZADA`, `CANCELADA`, `EXPIRADA`, `DESCONOCIDA`.

- `PARCIAL`: el riesgo se calcula sobre lo realmente ejecutado.
- `DESCONOCIDA`: se consulta por `newClientOrderId`. Bloquea nuevas entradas hasta resolverla.

### Errores

| Error | Qué hacer |
|---|---|
| Timeout o HTTP 5xx | Estado desconocido: consultar la orden, no reenviarla |
| HTTP 429 | Esperar lo que indique `Retry-After`, o 60 segundos si no lo dice. Mientras tanto no se envía nada |
| HTTP 418 | IP bloqueada temporalmente: detener todo y avisar |
| HTTP 451 | Ubicación restringida: detenerse. No usar proxy ni VPN |
| `-1013` | No cumple un filtro del par: corregir el cálculo |
| `-1021` | Reloj desajustado: sincronizar la hora |
| `-2010` | Orden rechazada: registrar el motivo |
| `-2015` | Clave, IP o permisos: detenerse y avisar |

## 2. Una sola orden por señal

- Restricción única en la base de datos: `(modo, estrategia, versión, par, temporalidad, cierre_de_vela)`.
- `newClientOrderId` se genera a partir de esos datos.
- El planificador corre en **un solo proceso**, con un bloqueo que funcione en la base de datos en uso. Dos copias de la app no pueden operar a la vez.

### Modo sombra

- Al cerrar cada vela, evalúa las estrategias en las criptos de la lista de entrenamiento.
- Registra la entrada en la apertura siguiente, con comisión y deslizamiento, y la sigue hasta el objetivo, el stop o el tiempo máximo.
- No necesita clave de Binance: solo usa datos públicos.
- Las señales de varias criptos en la misma vela se marcan como un mismo grupo. En las estadísticas se muestran el total de señales y el total de grupos, porque las criptos se mueven juntas.

## 3. Tablas principales

| Tabla | Contenido |
|---|---|
| `symbols` | Pares y filtros del exchange |
| `operating_settings` | Una fila con la configuración de operación (sección 7) |
| `watch_configs` | Par, temporalidad, si está activa y para qué: `trading` (operar) o `training` (entrenar y sombra). La estrategia y el riesgo se agregan en la fase que los use |
| `strategies`, `strategy_versions` | Perfil, copia exacta de la configuración y versión |
| `signals` | Señal, grupo, confluencia, estado de mercado, razones, vetos y versión de estrategia |
| `order_lists`, `orders`, `fills` | Lo enviado y lo ejecutado, con comisión y moneda |
| `positions` | Entrada, salida, resultado en USDT y en R |
| `journal_entries` | Notas, capturas y lecciones |
| `risk_state` | Pérdida del día, máximo de capital y bloqueos |
| `economic_events` | Fecha, hora e importancia |
| `backtest_runs` | Parámetros, periodo y métricas de cada intento |
| `model_versions` | Datos, parámetros, métricas y archivo |
| `audit_log` | Cambios de modo, de límites y uso del botón de parada |

`signals`, `orders`, `positions`, `journal_entries` y `risk_state` llevan columna `mode`. Las velas van en Parquet, por par, temporalidad y año: `data/candles/BTCUSDT/4h/2026.parquet`. Sus precios son decimales exactos, con los mismos 38 dígitos que el dinero.

## 4. Endpoints

| Ruta | Uso |
|---|---|
| `GET /health` | Estado de la app, base de datos y Binance. Responde 503 si algo falla |
| `GET, PATCH /settings` | Ver y cambiar la configuración de operación. Solo cambia lo que se envía |
| `GET /symbols` | Criptos para operar, con volumen, orden mínima, capital necesario y problemas. Responde 503 si Binance no contesta |
| `GET, POST /watch-configs`, `PATCH /watch-configs/{id}` | Activar criptos en una temporalidad, desactivarlas y ver cómo va su historial |
| `GET /candles` | Velas con indicadores |
| `GET /analysis` | Confluencia, estado de mercado y razones de una cripto |
| `GET, POST, PATCH /strategies` | Ver, clonar y editar perfiles |
| `GET /signals` | Señales aceptadas y descartadas |
| `POST /risk/position-size` | Calculadora |
| `POST /orders/preview` | Muestra la orden y las comprobaciones, sin enviarla |
| `POST /orders` | Envía una orden aprobada |
| `GET /positions` | Posiciones abiertas y cerradas |
| `GET /stats` | Estadísticas por filtro |
| `POST, GET /backtests` | Lanzar y consultar |
| `GET, POST /models` | Consultar, activar y desactivar |
| `POST /kill-switch` | Botón de parada |

Los trabajos largos devuelven un identificador y se consultan después. Todas las rutas, salvo `/health`, piden la cabecera `Authorization: Bearer <API_TOKEN>`. Lo exige un middleware, así que una ruta nueva nace protegida.

**Las pantallas** usan una sesión, porque el navegador no puede enviar esa cabecera. En `/login` se escribe el `API_TOKEN` una vez y queda una cookie firmada durante 30 días:

- Solo abre las pantallas. La API sigue pidiendo el token.
- Ninguna otra página web puede usarla (`SameSite=Strict`), tampoco por WebSocket.
- No contiene el token. Al cambiar el token, deja de servir.

### Criptos que se siguen

- **Para operar** (`trading`): solo las seis de la lista, y sin `problems` en `/symbols`. Si una no cumple, no se activa ninguna de las pedidas.
- **Para entrenar y sombra** (`training`): cualquier par de Binance contra USDT. No depende del capital.
- La misma cripto puede estar en varias temporalidades y con los dos fines a la vez.
- Al activar, la app responde enseguida y descarga el historial después. `candles.state` dice cómo va: `waiting`, `updating`, `ready` o `failed`, con su motivo. Para reintentar, se vuelve a activar.
- Al arrancar, la app pone al día las velas de todas las activas. Desactivar no borra velas.

Lista de entrenamiento: BTC, ETH, SOL, BNB, AVAX, XRP, DOGE, ADA, ARB, LINK, INJ, NEAR, WLD, SUI, PEPE, GALA, LTC, TRX, BCH y UNI.

## 5. Interfaz

Se construye desde cero con NiceGUI.

- Cada pantalla se conecta a los casos de uso de `application/`.
- Diseño pensado primero para el móvil: tema oscuro y navegación inferior.
- Gráfico de velas con `ui.echart`, con zoom táctil e indicadores superpuestos. La vela que sube va hueca y la que baja, rellena, para no depender del verde y el rojo.
- Los montos se escriben como texto, con punto decimal. Con coma se rechazan: `1,500` podría ser mil quinientos o uno y medio.
- Botón de parada visible en todas las pantallas.
- El modo activo (`demo` o `live`) se ve siempre, con una franja roja en `live`.

| Pantalla | Contenido |
|---|---|
| Inicio | Capital, resultado del día en R, posiciones y criptos seguidas con su confluencia |
| Análisis | Cripto, temporalidad, gráfico, medidor de confluencia, estado de mercado, razones a favor y en contra, e instrumentos con interruptor y peso |
| Señales | Aceptadas y descartadas, con su motivo |
| Operar | Entrada, stop y objetivo editables sobre el gráfico; tamaño, relación, pérdida máxima y aprobación |
| Posiciones | Gráfico en vivo con los tres niveles, resultado y cierre manual |
| Diario | Notas, capturas y lecciones |
| Estadísticas | Por estrategia, cripto, temporalidad y modo |
| Laboratorio | Backtests y modelos |
| Ajustes | Criptos, estrategias, riesgo, autonomía, Telegram y copias de seguridad |

## 6. Telegram

El bot consulta los mensajes a Telegram (`getUpdates`), así que funciona desde el PC sin abrir puertos ni tener dominio.

**Avisos automáticos**

| Aviso | Contenido |
|---|---|
| Señal | Cripto, entrada, stop, objetivo, riesgo en USDT y motivo |
| Orden | Enviada, ejecutada, parcial, cancelada o rechazada |
| Cierre | Resultado en USDT y en R |
| Riesgo | Límite alcanzado o entradas bloqueadas |
| Sistema | Error, reconexión o reinicio |
| Resumen diario | Resultado, posiciones abiertas y señales en sombra |

**Comandos**

| Comando | Qué hace |
|---|---|
| `/estado` | Modo, capital, conexión y último cierre de vela revisado |
| `/posiciones` | Abiertas, con resultado actual y distancia al stop |
| `/senales` | Últimas señales |
| `/ver SOL` | Confluencia y razones de una cripto en este momento |
| `/favoritas` | Criptos seguidas, con precio y confluencia |
| `/resumen` | Estadísticas del día, la semana o el mes |
| `/silenciar` | Pausa los avisos de sombra, no los de órdenes ni errores |
| `/parar` | Botón de parada |

**Seguridad**

- Solo responde al `telegram_chat_id` configurado. Ignora y registra a los demás.
- Desde Telegram se puede **parar**, pero no reanudar, pasar a `live` ni cambiar límites. Eso se hace en la app.
- Aprobar una orden usa botones con un código de un solo uso, que caduca a los 10 minutos. Al aprobar, se vuelven a comprobar precio y riesgo.
- Cada mensaje empieza con el modo: `[SOMBRA]`, `[DEMO]` o `[REAL]`.
- Nunca se envían claves ni datos de acceso.
- Si Telegram falla, la app sigue protegiendo las posiciones: los stops están en Binance.

## 7. Configuración

### En el entorno (`.env`)

Solo lo necesario para arrancar, las claves y el permiso de dinero real.

| Variable | Valor inicial |
|---|---|
| `TRADING_MODE` | `demo` |
| `LIVE_CONFIRMED` | `false` |
| `BINANCE_DEMO_KEY`, `BINANCE_DEMO_PRIVATE_KEY_PATH` | sin valor |
| `BINANCE_LIVE_KEY`, `BINANCE_LIVE_PRIVATE_KEY_PATH` | sin valor |
| `DATABASE_URL` | `sqlite:///data/atalayacoin.db` |
| `TELEGRAM_TOKEN` | sin valor |
| `API_TOKEN` | sin valor; la app no arranca sin él. Mínimo 32 caracteres |
| `BIND_HOST` | `127.0.0.1`; hasta la fase 7 se rechaza cualquier dirección que no sea local |

La clave privada se guarda como archivo fuera del repositorio. Hasta la fase 7 la app solo escucha en el propio equipo.

### En la base de datos (`operating_settings`)

Se cambia con `PATCH /settings` y, desde la fase 1, en la pantalla de Ajustes. Cada cambio queda en `audit_log` con el valor anterior y el nuevo.

| Campo | Valor inicial | Permitido |
|---|---|---|
| `autonomy` | `manual` | `manual`, `semi`, `auto` |
| `shadow_enabled` | sí | sí o no |
| `capital_limit_usdt` | sin valor | mayor que 0 |
| `max_order_usdt` | sin valor | mayor que 0 |
| `risk_per_trade` | `0.01` | mayor que 0, máximo `0.02` |
| `telegram_chat_id` | sin valor | un chat personal, no un grupo |

- Sin `capital_limit_usdt` o `max_order_usdt` no se puede operar; `/settings` lo indica en `missing_to_trade`.
- Los decimales se envían entre comillas (`"0.01"`), para que no pasen por `float`.
- Si se edita la tabla a mano, el cambio no queda en `audit_log`. Con un valor no permitido, la app no arranca y dice cuál es.
- Los demás límites de `CLAUDE.md` (pérdida diaria, caída máxima, posiciones) se agregan aquí en la fase que los use.

## 8. Decisiones

| Fecha | Decisión |
|---|---|
| 2026-12-22 | Monolito modular hexagonal con Python y FastAPI |
| 2026-12-22 | Repositorio nuevo, con la lógica escrita desde cero |
| 2026-12-22 | Operar directo en Binance Spot, sin futuros ni margen |
| 2026-12-22 | Criptos y temporalidad seleccionables por el usuario |
| 2026-12-22 | Entrada, stop y objetivo en una sola lista de órdenes |
| 2026-12-22 | Nombre: AtalayaCoin; paquete y repositorio `atalayacoin` |
| 2026-12-22 | Entrenar con el historial de unas 20 criptos y agregar modo sombra |
| 2026-12-23 | Reutilizar la interfaz de TradeLens, con mejoras |
| 2026-12-23 | Adoptar de TradeLens los instrumentos con rol, el estado de mercado, la confluencia y las estrategias como perfiles |
| 2026-12-23 | No adoptar SQLite, contraseña maestra al arrancar ni varias cuentas: no encajan con un servidor sin supervisión |
| 2026-12-23 | Seguimiento por Telegram: avisos, consultas y botón de parada |
| 2026-12-23 | El repositorio es `TradingGo22`; el paquete de Python sigue siendo `atalayacoin` |
| 2026-12-23 | Todo el código es nuevo, también la interfaz. Reemplaza la decisión de reutilizar la de TradeLens; de allí solo quedan las ideas del catálogo |
| 2026-12-23 | El repositorio es público por ahora: nada de claves, saldos ni datos personales en él |
| 2026-12-23 | La configuración de operación vive en la base de datos, no en `.env`. Quedan fuera las claves y el permiso de dinero real, para que un cambio desde la app no pueda activarlo |
| 2026-12-23 | Los montos no tienen valor inicial ni se escriben en el repositorio |
| 2026-12-23 | Todo local y sin Docker hasta elegir dónde publicarlo |
| 2026-12-23 | SQLite en lugar de PostgreSQL por ahora. Reemplaza la decisión anterior de no usarlo. Se cambia de base con `DATABASE_URL` |
| 2026-12-23 | Dinero con 38 dígitos y 18 decimales, igual en todas las bases. SQLite lo guarda como texto, porque sus decimales son `float` |
| 2026-12-23 | Fechas siempre en UTC; se rechazan las que no traen zona horaria |
| 2026-12-23 | SQLAlchemy síncrono: basta para un solo usuario y es más simple de probar |
| 2026-12-24 | Una vela se da por cerrada 2 segundos después de su cierre, según la hora más atrasada entre el equipo y Binance. Así un reloj adelantado no cuela la vela en formación |
| 2026-12-24 | Una respuesta de Binance con velas repetidas, desordenadas o con valores imposibles se rechaza entera |
| 2026-12-24 | Los filtros se piden solo para los pares elegidos: la lista completa pesa 18 MB |
| 2026-12-24 | Un archivo masivo que no coincide con su SHA-256, o con velas imposibles, se descarta y ese mes se pide a la API. Ocurre: el de AVAX en `4h` de mayo de 2026 trae una vela repetida |
| 2026-12-24 | Los huecos no se guardan: se calculan con las velas guardadas y se vuelven a pedir en cada sincronización |
| 2026-12-24 | Los meses se descargan de 8 en 8: un par pasa de 47 a 5 segundos |
| 2026-12-24 | Volumen suficiente para operar: 10 millones de USDT en 24 horas. Ese día, la menor de las seis criptos (DOGE) movió 36 millones |
| 2026-12-24 | Los filtros se renuevan al usarlos si tienen un día o más, sin tarea programada. Si Binance no responde, no se usan los viejos |
| 2026-12-24 | La lista de entrenamiento son las 20 criptos con más volumen en diciembre de 2023, cuando empieza el historial, que hoy mueven 5 millones de USDT diarios o más. Sin monedas estables. Elegir por el volumen de hoy favorecería a las que subieron; aun así faltan las que desaparecieron, que se agregan en la fase 5 |
| 2026-12-24 | Se entra a las pantallas con el mismo `API_TOKEN`, sin usuarios ni otra contraseña |
| 2026-12-24 | Las velas se descargan en un hilo de la app, un par a la vez. El estado vive en memoria: al arrancar se vuelve a comprobar todo |

**Pendiente:** servidor (región permitida por Binance, IP fija y sin suspensión por inactividad) y su base de datos. Al cambiar de base hay que instalar su controlador (`uv add "psycopg[binary]"` para PostgreSQL). Alembic crea las tablas; los datos ya guardados hay que copiarlos.
