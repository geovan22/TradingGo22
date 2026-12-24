# AtalayaCoin: catálogo de análisis

Instrumentos, estado de mercado, confluencia, estrategias y métricas.
Parte del diseño de TradeLens (octubre de 2026), adaptado a Binance Spot y solo compras.
Los parámetros son valores iniciales y se editan desde la interfaz.

## 1. Qué es un instrumento

Pieza independiente que lee velas cerradas y devuelve una opinión. Se activa o se quita sin tocar las demás.

| Campo | Significado |
|---|---|
| `score` | De -1 (en contra de comprar) a +1 (a favor) |
| `confidence` | De 0 a 1: qué tan clara es la lectura |
| `reason` | Texto corto para la interfaz: "RSI 28, sobreventa" |

| Rol | Qué hace |
|---|---|
| `signal` | Opina sobre la dirección |
| `filter` | Puede vetar la compra o reducir la confianza |
| `context` | Solo informa o alimenta el estado de mercado |

## 2. Instrumentos

**Etapa 1:** se construyen primero. **Etapa 2:** solo si la etapa 1 ya tiene backtest. **Etapa 3:** investigación.

| Categoría | ID | Rol | Parámetros | Regla | Etapa |
|---|---|---|---|---|---|
| Tendencia | `ema_cross` | signal | 9 / 21 | Rápida sobre lenta suma; más confianza si el cruce es reciente | 1 |
| Tendencia | `ema_trend_filter` | filter | EMA 200 | Precio debajo: veta la compra | 1 |
| Tendencia | `adx_dmi` | filter | 14 | ADX menor a 20 baja la confianza de los de tendencia | 1 |
| Tendencia | `supertrend` | signal | 10, 3 | Alcista suma | 2 |
| Impulso | `rsi` | signal | 14 | Menor a 30 suma; en tendencia fuerte usa 40 y 60 | 1 |
| Impulso | `macd` | signal | 12 / 26 / 9 | Histograma positivo y creciente suma | 1 |
| Impulso | `rsi_divergence` | signal | 14, 30 velas | Divergencia alcista suma | 2 |
| Impulso | `stoch_rsi` | signal | 14/14/3/3 | Cruce en zona extrema | 3 |
| Volatilidad | `atr` | context | 14 | Alimenta stop, objetivo y estado de mercado | 1 |
| Volatilidad | `bollinger` | signal | 20, 2 | En rango: banda inferior suma | 1 |
| Volatilidad | `squeeze` | signal | BB dentro de Keltner | Salida de compresión con dirección | 2 |
| Volumen | `rel_volume` | filter | media 20 | Menor a 0,7 baja la confianza; mayor a 1,5 la sube | 1 |
| Volumen | `delta` | signal | 5 velas | Compras agresivas menos ventas; sale de las velas de Binance | 1 |
| Volumen | `pvt` | signal | pendiente 20 | Confirma o contradice al precio | 2 |
| Volumen | `obv`, `vwap` | signal | 20; diario | Confirmación | 2 |
| Estructura | `support_resistance` | signal | pivotes 5 | Cerca de soporte suma; más toques, más confianza | 1 |
| Estructura | `market_structure` | signal | pivotes 5 | Máximos y mínimos crecientes suman | 2 |
| Estructura | `chart_patterns` | signal | pivotes 5 | Doble piso y triángulos | 2 |
| Estructura | `order_blocks`, `fvg`, `liquidity` | signal | 100 velas | Zonas institucionales | 3 |
| Velas | `candle_patterns` | signal | | Solo cuentan cerca de soporte, resistencia o banda | 2 |
| Mercado | `btc_filter` | filter | EMA 50 en 4h | BTC débil veta compras en las demás | 1 |
| Mercado | `spread_filter` | filter | 0,1% | Veta si la diferencia entre compra y venta es alta | 1 |
| Mercado | `event_filter` | filter | calendario | Veta cerca de eventos como el PCE | 1 |
| Mercado | `fear_greed`, `funding_rate` | context | | Advertencia en la interfaz | 3 |

## 3. Estado de mercado

Se evalúa en este orden; gana el primero que se cumple.

| Estado | Condición |
|---|---|
| Volátil | ATR% por encima del percentil 85 de las últimas 200 velas |
| Dormido | Ancho de Bollinger bajo el percentil 15 y volumen relativo menor a 0,7 |
| Tendencia alcista | ADX mayor a 25 y EMA 20 > EMA 50 > EMA 200 |
| Tendencia bajista | ADX mayor a 25 y EMA 20 < EMA 50 < EMA 200 |
| Rango | ADX menor a 20 |
| Transición | Cualquier otro caso |

Cada estrategia declara en qué estados puede operar. En tendencia bajista no se compra.

## 4. Confluencia

1. Por categoría: `suma(score × peso × confianza) / suma(peso)`
2. Total: promedio de las categorías según su peso.
3. Los filtros pueden vetar el resultado. Se guarda qué filtro vetó.

- **Se divide entre los pesos, no entre peso × confianza.** Con la fórmula de TradeLens, una sola lectura débil podía dar la nota máxima.
- **Se agrupa por categoría** para no contar tres veces lo mismo: cruce de EMA, MACD y Supertrend suelen coincidir.
- Resultado de -100 a 100. En Spot, un valor negativo significa "no comprar" o "revisar la salida", nunca vender en corto.
- **La confluencia no es probabilidad de acierto.** El porcentaje de acierto solo se muestra con 100 operaciones cerradas o más en ese rango de confluencia.
- La interfaz muestra siempre razones a favor, razones en contra y vetos.

## 5. Estrategias

Una estrategia es un perfil guardado: instrumentos y pesos, temporalidades, estados permitidos, confluencia mínima, regla de stop y objetivo, tiempo máximo y criptos. Se puede clonar y editar. Cada señal guarda una copia exacta de la configuración usada.

| Estrategia | Instrumentos principales | Estado | Stop | Objetivo | Orden |
|---|---|---|---|---|---|
| Retroceso a soporte | `support_resistance`, `rsi`, `delta` | Tendencia alcista | Bajo el soporte, más 0,5 ATR | 2R o resistencia | 1 |
| Seguidor de tendencia | `ema_cross`, `macd`, `delta` | Tendencia alcista | 1,5 ATR | 2R | 2 |
| Reversión en rango | `rsi`, `bollinger`, `support_resistance` | Rango | Fuera del rango, más 0,5 ATR | Lado opuesto | 3 |
| Ruptura con volumen | `squeeze`, `rel_volume`, `market_structure` | Salida de Dormido | 1 ATR | 2R | 4 |

- Temporalidades: señal en `4h`, tendencia en `1d`.
- **Relación objetivo/riesgo mínima de 1,5 después de comisiones, como veto.** En el dashboard anterior era solo un aviso, y dejó pasar una señal de 0,31.
- Empezar con pesos iguales. Cambiarlos cuenta como un intento nuevo y se valida igual que una estrategia nueva.

## 6. Métricas

**Rendimiento**, por estrategia, cripto, temporalidad y modo: resultado neto, acierto, ganancia media en R, factor de ganancia (mínimo 1,3; meta 1,5), caída máxima y su duración, racha de pérdidas, duración media y tiempo con posición abierta.

**Ejecución:** deslizamiento real contra esperado; cierres por stop, objetivo, tiempo o manuales; y dos medidas para ajustar niveles:
- **MAE:** cuánto llegó a ir en contra cada operación.
- **MFE:** cuánto llegó a ir a favor.

**Por instrumento:** acierto cuando estaba a favor y aporte en ganadoras y perdedoras. Puede sugerir pesos, nunca cambiarlos solo.

**Calibración:** acierto real por rango de confluencia (60-70, 70-80, 80-90, 90-100) y por probabilidad del modelo.

| Operaciones | Etiqueta |
|---|---|
| Menos de 30 | Muestra insuficiente, en gris |
| 30 a 99 | Preliminar |
| 100 o más | Más fiable |
