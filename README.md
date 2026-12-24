# AtalayaCoin

Suite personal para analizar criptomonedas, probar estrategias y operar en Binance Spot.
Arranca en modo `demo`, salvo que `.env` tenga a la vez `TRADING_MODE=live` y `LIVE_CONFIRMED=true`.

## Instalar

Necesita [uv](https://docs.astral.sh/uv/), que instala también Python 3.13.

```bash
uv sync
uv run pre-commit install
```

Copiar `.env.example` a `.env` y completar `API_TOKEN`. El archivo `.env` nunca se sube.

## Usar

```bash
uv run alembic upgrade head    # crea o actualiza la base de datos
uv run python -m atalayacoin   # http://127.0.0.1:8000/health
```

Descargar 3 años de velas, o solo las nuevas si ya se descargaron. Se guardan en `data/candles`:

```bash
uv run python -m atalayacoin.download BTCUSDT ETHUSDT SOLUSDT --timeframe 4h
```

Temporalidades: `15m`, `1h`, `4h` y `1d`. En `gaps` aparecen los huecos que Binance tampoco tiene.

## Configurar

El capital, el riesgo y lo demás se guardan en la base de datos. Sin capital ni valor máximo por
orden no se puede operar. Hasta que exista la pantalla de Ajustes, desde PowerShell y con la app
abierta en otra ventana:

```powershell
$token = (Select-String -Path .env -Pattern '^API_TOKEN=(.+)$').Matches[0].Groups[1].Value
$headers = @{ Authorization = "Bearer $token" }

# Ver
Invoke-RestMethod http://127.0.0.1:8000/settings -Headers $headers

# Cambiar: solo lo que se envía
Invoke-RestMethod http://127.0.0.1:8000/settings -Headers $headers -Method Patch `
  -ContentType 'application/json' -Body '{"risk_per_trade": "0.01"}'
```

## Ver las criptos disponibles

Con `$headers` como arriba. Una cripto con `problems` vacío se puede operar:

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/symbols -Headers $headers) |
  Format-Table name, daily_volume_usdt, min_order_usdt, capital_needed_usdt, problems
```

## Elegir criptos

Al activarlas se descarga su historial, y al arrancar la app se pone al día:

```powershell
$url = 'http://127.0.0.1:8000/watch-configs'

# Para operar: elegir criptos y temporalidad (15m, 1h, 4h o 1d)
$body = @{ symbols = 'BTCUSDT', 'ETHUSDT', 'SOLUSDT'; timeframe = '4h' } | ConvertTo-Json
$null = Invoke-RestMethod $url -Headers $headers -Method Post -ContentType 'application/json' -Body $body

# Para entrenar: la lista de 20
$names = 'BTC ETH SOL BNB AVAX XRP DOGE ADA ARB LINK INJ NEAR WLD SUI PEPE GALA LTC TRX BCH UNI'
$symbols = $names -split ' ' | ForEach-Object { $_ + 'USDT' }
$body = @{ symbols = $symbols; timeframe = '4h'; purpose = 'training' } | ConvertTo-Json
$null = Invoke-RestMethod $url -Headers $headers -Method Post -ContentType 'application/json' -Body $body

# Ver cómo van
(Invoke-RestMethod $url -Headers $headers) | Format-Table id, symbol, timeframe, purpose, active,
  @{ n = 'state'; e = { $_.candles.state } }, @{ n = 'total'; e = { $_.candles.total } },
  @{ n = 'gaps'; e = { $_.candles.gaps.Count } }

# Desactivar una, con su id
$null = Invoke-RestMethod "$url/1" -Headers $headers -Method Patch -ContentType 'application/json' -Body '{"active": false}'
```

## Comprobar

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Documentación

- [TODO.md](TODO.md): avance y tareas
- [CLAUDE.md](CLAUDE.md): reglas y arquitectura
- [docs/ESPECIFICACION.md](docs/ESPECIFICACION.md): Binance, tablas, rutas y variables
- [docs/CATALOGO.md](docs/CATALOGO.md): instrumentos, estrategias y métricas
