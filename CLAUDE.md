# AtalayaCoin

Suite propia, en forma de API, para analizar criptomonedas, probar estrategias, entrenar un modelo y operar en Binance Spot.
Uso personal, un solo usuario.

- Avance y tareas: `TODO.md`
- Binance, tablas, endpoints, variables y errores: `docs/ESPECIFICACION.md`. **Leerlo antes de tocar órdenes, base de datos o rutas.**
- Instrumentos, estado de mercado, confluencia, estrategias y métricas: `docs/CATALOGO.md`. **Leerlo antes de tocar el análisis.**

## Reglas que nunca se rompen

1. **El modo por defecto es `demo`.** Operar con dinero real exige `TRADING_MODE=live` y `LIVE_CONFIRMED=true`. Si falta uno, la app arranca en `demo` y lo avisa en el log.
2. **Ninguna orden sale sin pasar por el guardián de riesgo.** No hay atajos, ni para pruebas.
3. **Toda compra lleva stop en Binance**, enviado junto con la entrada, para que siga activo si el servidor se cae.
4. **Un solo código de indicadores.** Backtest, demo, real y entrenamiento usan las mismas funciones.
5. **Solo velas cerradas.** Una señal nunca usa la vela en formación ni datos posteriores a su momento.
6. **Las claves nunca se escriben** en el código, el repositorio, los logs ni un chat. No leer ni mostrar `.env`.
7. **El dinero se calcula con `Decimal`**, nunca con `float`.
8. **Una señal produce como máximo una orden.** La base de datos lo impide con una restricción única.
9. **Ante la duda, no operar.** Si faltan datos, no cuadra un saldo o no se conoce el estado de una orden, se bloquean las entradas y se avisa.

## Alcance

- **Sí:** Binance Spot, solo compras (largos), sin apalancamiento.
- **No:** futuros, margen, ventas en corto ni retiros.

## Arquitectura

Monolito modular con arquitectura hexagonal. Las dependencias apuntan hacia adentro:

`api`, `ui` e `infrastructure` → `application` → `domain`

`domain` no importa FastAPI, SQLAlchemy, TA-Lib ni el cliente de Binance.

```
src/atalayacoin/
  domain/
    market/        vela, símbolo, temporalidad, filtros del exchange
    analysis/      instrumento, estado de mercado, confluencia, estrategia, señal
    risk/          guardián, tamaño de posición, límites, R
    trading/       orden, posición, estados
    ports/         MarketData, Broker, Indicators, Repository, Notifier, Clock
  application/     casos de uso: sincronizar, escanear, backtest, operar, medir
  infrastructure/
    binance/       datos públicos y broker (demo y real)
    indicators/    adaptador de TA-Lib
    persistence/   SQLAlchemy, Alembic, Parquet
    telegram/      avisos, consultas y aprobaciones
  api/             rutas FastAPI y esquemas Pydantic
  ui/              NiceGUI, montado sobre la misma app de FastAPI
ml/                características, entrenamiento, validación, registro de modelos
tests/             unit, integration, fixtures
docs/              especificación y catálogo
```

### Patrones de diseño

- **Puertos y adaptadores:** `Broker` tiene cuatro implementaciones: `BacktestBroker`, `ShadowBroker`, `BinanceDemoBroker` y `BinanceLiveBroker`. Las estrategias no saben cuál usan.
- **Instrumentos:** cada indicador, patrón o filtro devuelve `score`, `confidence` y `reason`, y tiene un rol: `signal`, `filter` o `context`.
- **Estrategias como datos:** son perfiles guardados que combinan instrumentos. Crear una no requiere código nuevo.
- **Registro y factory:** los instrumentos se crean por nombre y parámetros, por ejemplo `rsi(period=14)`. Agregar uno no modifica los existentes.
- **Reloj inyectado:** el código pide la hora al puerto `Clock`, nunca al sistema. Así el backtest es reproducible.
- **Una sola puerta:** la interfaz y Telegram llaman a los mismos casos de uso que la API. No contienen reglas de trading ni hablan con Binance.
- **Configuración en la base de datos:** capital, límites, riesgo, autonomía y todo lo que el usuario pueda cambiar, en `operating_settings`. Del entorno (`.env`) viene solo lo necesario para arrancar: `DATABASE_URL`, claves, `BIND_HOST` y el permiso de dinero real (`TRADING_MODE`, `LIVE_CONFIRMED`).
- **Montos sin valor inicial:** no se escriben en el código ni en los documentos, porque el repositorio es público. Sin ellos no se puede operar.
- **Base de datos intercambiable:** se elige con `DATABASE_URL`. Los modelos heredan de `Base` y usan `Decimal` y `datetime`; nada de SQL propio de un motor. El dinero se ordena, compara y suma en Python: SQLite lo guarda como texto.
- No crear abstracciones con una sola implementación, salvo los puertos.

## Tecnologías

| Área | Elección |
|---|---|
| Lenguaje | Python 3.13, con tipos en todo el código |
| API e interfaz | FastAPI, Pydantic v2, pydantic-settings, NiceGUI |
| Datos | SQLite por ahora, SQLAlchemy 2, Alembic; velas en Parquet |
| Indicadores | TA-Lib, detrás de un adaptador |
| Análisis y modelo | pandas, scikit-learn, LightGBM |
| Tareas periódicas | APScheduler, en un solo proceso |
| Calidad | pytest, Ruff, mypy, pre-commit |
| Entrega | uv, GitHub Actions. Todo local; sin Docker hasta elegir servidor |

## Modos

| Modo | Qué hace | Para qué sirve |
|---|---|---|
| `backtest` | Repite el historial | Probar reglas en minutos |
| `shadow` | Sigue unas 20 criptos en vivo y anota qué habría pasado | Juntar señales nuevas más rápido |
| `demo` | Envía órdenes con dinero ficticio | Comprobar ejecución y fallas |
| `live` | Envía órdenes con dinero real | Operar |

- Autonomía en `demo` y `live`: `manual` (solo avisa), `semi` (pide aprobación) o `auto`. Empieza en `manual`.
- `shadow` nunca envía órdenes, ni a demo. Funciona a la vez que `demo` o `live`.
- Usa la misma comisión y deslizamiento que el backtest. Cada señal se mide por separado, en R, así que no aplican los límites de posiciones ni de pérdida diaria.

## Criptos y velas

- El usuario elige una o varias criptos y su temporalidad. La configuración se guarda por par: cripto, temporalidad, estrategia y riesgo.
- Lista para operar: BTC, ETH, SOL, BNB, XRP y DOGE, contra USDT.
- Lista para entrenar y para `shadow`: unas 20 criptos con historial y volumen suficientes. Es independiente de la anterior.
- Temporalidades: `15m`, `1h`, `4h` y `1d`. Por defecto, señal en `4h` y tendencia en `1d`.
- Un par solo se activa si está en estado `TRADING`, tiene volumen suficiente y el capital alcanza su mínimo.
- Calcular indicadores con velas previas de sobra, al menos 3 veces el periodo más largo. No emitir señales durante ese calentamiento.
- Horas en UTC dentro del sistema; en pantalla, `America/Guatemala`.

## Riesgo (valores iniciales, configurables)

| Límite | Valor |
|---|---|
| Riesgo por operación | 1% del capital, máximo 2% |
| Pérdida diaria | 3%: se detiene hasta el día siguiente (UTC) |
| Caída desde el máximo | 10%: se detiene hasta revisión manual |
| Posiciones abiertas | 1 en real; hasta 3 en demo; sin límite en sombra |
| Relación objetivo/riesgo | 1,5 o más, después de comisiones |
| Valor máximo por orden | `max_order_usdt`, sin valor inicial |

- El tamaño nunca supera el saldo disponible.
- **Demo usa el capital real previsto** (`capital_limit_usdt`), no el saldo ficticio de la cuenta. Si no, los mínimos y los resultados no se parecen a los reales.
- Filtros: tendencia de BTC, correlación entre criptos y eventos económicos.
- **Botón de parada:** cancela las entradas pendientes y bloquea las nuevas. No quita los stops de posiciones abiertas.

## Estadísticas

- Unidad base: **R**, lo arriesgado en cada operación.
- Medir: acierto, ganancia media en R, factor de ganancia, caída máxima, racha de pérdidas y comisiones.
- Separar por estrategia, cripto, temporalidad y modo. Nunca mezclar los modos.
- Comparar siempre contra comprar y mantener.
- Registrar también las señales descartadas y las órdenes canceladas, con su motivo.
- Con menos de 30 operaciones, mostrar "muestra insuficiente"; de 30 a 99, "preliminar".
- **La confluencia nunca se presenta como probabilidad de acierto.**

## Backtest y modelo

- Incluir siempre comisión y deslizamiento.
- La señal se calcula al cierre de una vela y se ejecuta en la apertura de la siguiente. Si una vela toca stop y objetivo, contar el stop.
- Reservar un periodo final que no se usa para ajustar. Se consulta una sola vez por versión.
- **Registrar cada intento**, incluidos los malos. Probar cientos de combinaciones hasta que una gane no es una estrategia.
- El modelo predice la **probabilidad de tocar el objetivo antes que el stop**, no el precio. Solo filtra señales; no abre operaciones.
- Validar con ventanas de tiempo sucesivas y separación entre entrenamiento y prueba. Nunca mezclar fechas al azar.
- El corte de fechas es **el mismo para todas las criptos**. Como se mueven juntas, entrenar con una y probar con otra en la misma fecha filtra información.
- Escalado y selección de variables se ajustan solo con datos de entrenamiento.
- Si el modelo no supera a una regla simple después de comisiones, no se usa.

## Código

- Código e identificadores en inglés. Documentación e interfaz en español.
- El dominio se prueba sin red ni base de datos.
- Las pruebas nunca llaman al Binance real. Usan respuestas grabadas o demo.
- Todo cambio en riesgo, órdenes o indicadores lleva prueba.

Comandos:

```bash
uv sync                      # instalar
uv run pytest                # pruebas
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run alembic upgrade head  # migraciones
uv run python -m atalayacoin # app en http://127.0.0.1:8000
uv run python -m atalayacoin.download BTCUSDT --timeframe 4h # descargar velas
```

## Cómo trabajar en este repositorio

1. Leer `TODO.md` y tomar la primera tarea pendiente de la fase actual. No adelantar fases.
2. Escribir la prueba junto con el código.
3. Ejecutar pruebas, Ruff y mypy antes de dar una tarea por terminada.
4. Marcar la tarea en `TODO.md` y anotar las decisiones nuevas en `docs/ESPECIFICACION.md`.
5. **Preguntar antes de** cambiar límites de riesgo, tocar el modo real, enviar una orden real, agregar dependencias grandes o borrar datos.
