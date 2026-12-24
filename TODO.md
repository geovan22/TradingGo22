# TODO: AtalayaCoin

Orden: **base → datos → prueba de operación → análisis → riesgo → backtest → modelo → servidor y demo → dinero real**

Reglas en `CLAUDE.md`. Detalle técnico en `docs/ESPECIFICACION.md`. Análisis en `docs/CATALOGO.md`. No se pasa de fase sin cumplir su "Listo cuando".

**Fase actual: 1**

---

## Fase 0. Base del proyecto

- [x] Elegir nombre: AtalayaCoin
- [x] Repositorio en GitHub: `TradingGo22`, público por ahora
- [x] Rescatar las ideas del diseño de TradeLens
- [x] Crear la estructura de carpetas de `CLAUDE.md`
- [x] Configurar uv, Ruff, mypy, pytest y pre-commit
- [x] Prueba automática que impida que `domain` importe librerías externas
- [x] Base de datos SQLite con SQLAlchemy y Alembic, preparada para cambiar a otra
- [x] Arranque con pydantic-settings y archivo `.env.example`
- [x] Configuración de operación en la base de datos, con ruta `/settings` y registro de cambios
- [x] Agregar `.env` y claves a `.gitignore`, y activar detección de claves en pre-commit
- [x] Bloquear en `.claude/settings.json` la lectura de `.env` y de las claves
- [x] FastAPI con `/health`, token de acceso y logs estructurados sin datos sensibles
- [x] Escuchar solo en `127.0.0.1`
- [x] GitHub Actions: pruebas, Ruff y mypy en cada push

**Listo cuando:** `uv run python -m atalayacoin` responde en `/health` y el CI pasa en verde.

## Fase 1. Datos y selección de criptos

- [x] Modelos de dominio: vela, símbolo, temporalidad y filtros del exchange
- [x] Puerto `MarketData` y adaptador de datos públicos de Binance
- [x] Agregar Binance a `/health`
- [x] Descargar el historial desde los archivos masivos y verificar su integridad (formato en `docs/ESPECIFICACION.md`, sección 1)
- [x] Completar lo reciente con la API y guardar todo en Parquet
- [x] Actualizar solo velas nuevas y cerradas
- [x] Detectar velas faltantes, duplicadas o con valores imposibles
- [ ] Leer los filtros de cada par desde `exchangeInfo` (lectura hecha; falta guardarlos y actualizarlos cada día)
- [ ] Escrituras simultáneas en SQLite: una transacción que lee y luego escribe falla con `database is locked` si otra escribió en medio. `/settings` ya lo evita escribiendo antes de leer; hacer lo mismo al guardar pares y criptos activas
- [ ] Endpoint de criptos disponibles, con volumen, mínimo y capital necesario
- [ ] Activar o desactivar una o varias criptos; al activar una, descargar su historial
- [ ] Lista aparte de unas 20 criptos para entrenar, con 3 años de historial si existe
- [ ] Selección de temporalidad: 15m, 1h, 4h y 1d
- [ ] Crear los estilos, la navegación y los componentes base, desde cero
- [ ] Pantalla de Análisis, versión básica: elegir criptos y temporalidad, y ver el gráfico de velas
- [ ] Pantalla de Ajustes, versión básica: capital, valor máximo por orden, riesgo y autonomía
- [ ] Modo activo y botón de parada, siempre visibles
- [ ] Probar las pantallas en el móvil

**Listo cuando:** eliges 3 criptos y una temporalidad, y ves 2 años de velas sin huecos sin explicar.

## Fase 2. Prueba de operación

Confirma que la app puede operar. No mide si una estrategia gana.

### 2A. Guardián de riesgo mínimo

Va antes de la primera orden, porque ninguna puede salir sin él.

- [ ] Rechazar órdenes sin stop, sobre `max_order_usdt` o sobre el saldo, y todas si falta configurar los montos
- [ ] Ajustar cantidad y precio a los filtros del par
- [ ] Comprobar que la posición se podrá vender al precio del stop, después de comisión y redondeo
- [ ] Bloquear el modo real si falta `TRADING_MODE` o `LIVE_CONFIRMED`
- [ ] Botón de parada
- [ ] Pruebas de cada rechazo

### 2B. Demo

- [ ] Crear clave en Demo Trading de Binance
- [ ] Puerto `Broker` y adaptador `BinanceDemoBroker`
- [ ] Firma Ed25519 y sincronización de hora
- [ ] Consultar saldo, comisión y permisos de la clave
- [ ] Vista previa de la orden antes de enviarla
- [ ] Compra, consulta, cancelación y venta
- [ ] Entrada, stop y objetivo en una sola lista: probar OPOCO y OTOCO
- [ ] Seguimiento por WebSocket API, con consulta periódica de respaldo
- [ ] Manejar ejecuciones parciales y restos que no se pueden vender
- [ ] Restricción de una sola orden por señal
- [ ] Simular timeout y reinicio con una orden abierta
- [ ] Guardar órdenes, ejecuciones y comisiones
- [ ] Bot de Telegram: avisos de órdenes y errores, `/estado` y `/parar`
- [ ] Comprobar que el bot ignora a cualquier otro usuario

### 2C. Una operación real pequeña

- [ ] Crear clave real: lectura y spot, IP restringida y **retiros desactivados**
- [ ] Verificar los permisos desde la app
- [ ] Configurar `max_order_usdt` apenas por encima de la compra de prueba
- [ ] Validar la compra con `POST /api/v3/order/test`, que no la ejecuta
- [ ] Tener al menos 2 USDT en la billetera Spot
- [ ] Comprar unos 2 USDT de DOGE con stop y objetivo, y con confirmación manual
- [ ] Comprobar que las tres órdenes aparecen en la app de Binance
- [ ] Cancelar la salida y vender
- [ ] Comparar cantidad, precio, comisión y saldo con lo que registró la app
- [ ] Volver a `demo`

> **Por qué 2 USDT y no 1:** el mínimo de DOGEUSDT era de 1 USDT el 22/12/2026. Con 1 USDT justo, el redondeo puede impedir la compra, y la comisión o una pequeña caída pueden impedir la venta. Volver a revisar el mínimo antes de la prueba. BTC y SOL pedían 5 USDT.

**Listo cuando:** lo registrado coincide con Binance, incluidos comisión y restos.

## Fase 3. Instrumentos y análisis

Definiciones y parámetros en `docs/CATALOGO.md`.

- [ ] Contrato de instrumento: `score`, `confidence`, `reason` y rol
- [ ] Registro automático y creación por nombre
- [ ] Velas de calentamiento suficientes antes de emitir señales
- [ ] Prueba automática: agregar velas futuras no cambia señales pasadas
- [ ] Instrumentos de la etapa 1: tendencia, impulso, volatilidad y volumen
- [ ] Soportes y resistencias por máximos y mínimos confirmados
- [ ] Filtros: BTC, volumen, diferencia de precios y eventos
- [ ] Pruebas contra valores de referencia
- [ ] Estado de mercado, con sus seis casos
- [ ] Confluencia por categoría, con vetos y razones a favor y en contra
- [ ] Pantalla de Análisis completa: medidor, razones, interruptores y pesos
- [ ] Telegram: `/ver` y `/favoritas`

**Listo cuando:** los valores coinciden con los de Binance o TradingView en 3 criptos, y cada resultado explica su porqué.

## Fase 4. Riesgo completo, diario y estadísticas

- [ ] Calculadora: capital, entrada y stop dan el tamaño de posición
- [ ] Límites por operación, por día y por caída máxima, que sobreviven a un reinicio
- [ ] Límite por correlación entre posiciones
- [ ] Pantalla para cargar los eventos económicos a mano
- [ ] Diario con motivo, captura, resultado en R y comisiones
- [ ] Registrar señales descartadas y órdenes canceladas
- [ ] Panel de estadísticas por estrategia, cripto y temporalidad, con etiqueta de tamaño de muestra
- [ ] MAE y MFE de cada operación
- [ ] Importar a mano las operaciones de Quantfury, separadas de las de Binance
- [ ] Exportar a CSV, también por año
- [ ] Pantallas de Inicio, Operar, Posiciones, Diario y Estadísticas
- [ ] Telegram: `/posiciones`, `/resumen` y aviso de límite alcanzado

**Listo cuando:** el sistema rechaza una orden que supera el riesgo y explica por qué.

## Fase 5. Estrategias y backtest

- [ ] Estrategias como perfiles: crear, clonar, editar y versionar
- [ ] Stop por ATR o estructura; objetivo por R o niveles; tiempo máximo
- [ ] Veto si la relación objetivo/riesgo es menor a 1,5 después de comisiones
- [ ] Estrategia 1: retroceso a soporte con tendencia a favor
- [ ] Estrategia 2: seguidor de tendencia
- [ ] Estrategias 3 y 4, solo cuando las dos primeras tengan reporte
- [ ] Referencias: comprar y mantener, y cruce simple de medias
- [ ] `BacktestBroker` con comisión, deslizamiento, filtros y mínimos reales
- [ ] Validación por ventanas de tiempo sucesivas
- [ ] Registrar todos los intentos y cuántos se hicieron
- [ ] Incluir criptos que cayeron mucho, no solo las que hoy son grandes
- [ ] Separar resultados en mercado alcista, bajista y lateral
- [ ] Simular distintos órdenes de operaciones para estimar rachas malas
- [ ] Rendimiento de cada instrumento, con número de casos
- [ ] Calibración: acierto real por rango de confluencia
- [ ] Instrumentos de la etapa 2, uno a uno, y solo se quedan si mejoran el resultado
- [ ] Reporte comparativo por cripto y temporalidad
- [ ] `ShadowBroker`: seguir las 20 criptos en vivo sin enviar órdenes
- [ ] Agrupar las señales que ocurren en la misma vela
- [ ] Telegram: señales en sombra, `/senales`, `/silenciar` y resumen diario
- [ ] Dejar el modo sombra funcionando desde ahora, aunque sea en el PC

**Listo cuando:** hay 100 operaciones o más, con comisiones, en un periodo no usado para ajustar.

## Fase 6. Modelo

- [ ] Etiquetar todo el historial de las 20 criptos: objetivo primero, stop primero o tiempo agotado
- [ ] Características a partir de los mismos indicadores del sistema
- [ ] Modelo base: regresión logística
- [ ] LightGBM, solo si hay 500 señales etiquetadas o más
- [ ] Validación temporal con separación, y con el mismo corte de fechas para todas las criptos
- [ ] Revisar que las probabilidades sean realistas
- [ ] Registro de versiones con datos, parámetros y métricas
- [ ] Pantalla para entrenar, comparar, activar y volver a una versión anterior
- [ ] Comparar cada estrategia con y sin el modelo, también en sombra
- [ ] Vigilar si el modelo empeora con el tiempo y avisar

**Listo cuando:** el modelo mejora la estrategia después de comisiones. Si no mejora, se sigue sin él.

## Fase 7. Servidor y demo continuo

- [ ] Elegir servidor: región permitida, IP fija y sin suspensión
- [ ] Probar desde allí el acceso a `api.binance.com` antes de instalar nada
- [ ] Elegir la base de datos del servidor y copiar allí los datos de SQLite
- [ ] HTTPS y acceso restringido, sin exponer la base de datos
- [ ] Despliegue con Docker y copias de seguridad; **probar una restauración**
- [ ] Tareas al cierre de cada vela, en un solo proceso con bloqueo
- [ ] Aviso desde un servicio externo si la app deja de responder
- [ ] Aprobar órdenes con botones de Telegram, que caducan a los 10 minutos
- [ ] Comparar saldos y órdenes al reiniciar
- [ ] Pasar el modo sombra al servidor, sin perder lo ya registrado
- [ ] Operar en demo de forma continua, con el capital real previsto

**Listo cuando:** funciona 30 días en demo, soporta un reinicio con posición abierta y no deja órdenes huérfanas.

## Fase 8. Dinero real

### Requisitos para fondear

- [ ] 50 señales cerradas o más entre sombra y demo, repartidas en 8 semanas o más
- [ ] De ellas, 15 o más ejecutadas en demo con órdenes
- [ ] Ganancia media por operación mayor que 0R en ambos modos, después de comisiones
- [ ] Factor de ganancia de 1,3 o más
- [ ] Caída máxima menor al 10%
- [ ] Resultado demo parecido al del backtest
- [ ] Mejor que comprar y mantener, considerando el riesgo
- [ ] Botón de parada, copia de seguridad y reinicio probados

> **Tiempo realista:** unos 2 o 3 meses con la app terminada, gracias al modo sombra. Solo con demo, en velas de 4h, serían entre 4 meses y un año. No bajar a velas más cortas para acelerarlo.

### Escalones

- [ ] Fondear con una cantidad que se pueda perder completa
- [ ] 20 operaciones reales con aprobación manual
- [ ] Comparar real contra demo
- [ ] Activar modo automático con 1 cripto
- [ ] Agregar criptos de una en una
- [ ] Aumentar capital solo después de 50 operaciones reales con resultado positivo

**Volver a demo si:** la caída llega al 10%, o el resultado real se aleja claramente del demo.

---

## Ideas para después

- Asistente que explique cada señal en lenguaje sencillo, sin decidir ni operar
- Instrumentos de la etapa 3: zonas institucionales, miedo y codicia, funding
- Stop dinámico
- Varias estrategias a la vez, con reparto de capital
- Revisión semanal automática del diario
- Aplicación instalable en el móvil
- Consultar con un contador cómo declarar las ganancias
