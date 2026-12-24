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
uv run python -m atalayacoin   # http://127.0.0.1:8000
```

Descargar 3 años de velas, o solo las nuevas si ya se descargaron. Se guardan en `data/candles`:

```bash
uv run python -m atalayacoin.download BTCUSDT ETHUSDT SOLUSDT --timeframe 4h
```

Temporalidades: `15m`, `1h`, `4h` y `1d`. En `gaps` aparecen los huecos que Binance tampoco tiene.

Entrar en <http://127.0.0.1:8000> con el `API_TOKEN` del archivo `.env`. Para copiarlo sin mostrarlo, desde
PowerShell:

```powershell
(Select-String -Path .env -Pattern '^API_TOKEN=(.+)$').Matches[0].Groups[1].Value | Set-Clipboard
```

- **Ajustes:** capital, valor máximo por orden, riesgo y autonomía. Sin los dos montos no se puede operar.
- **Análisis:** elegir criptos y temporalidad, y ver sus velas. Al activar una se descarga su historial, y al
  arrancar la app se pone al día.

## Lista para entrenar

Todavía no tiene pantalla. Con la app abierta, desde PowerShell:

```powershell
$token = (Select-String -Path .env -Pattern '^API_TOKEN=(.+)$').Matches[0].Groups[1].Value
$headers = @{ Authorization = "Bearer $token" }
$url = 'http://127.0.0.1:8000/watch-configs'

$names = 'BTC ETH SOL BNB AVAX XRP DOGE ADA ARB LINK INJ NEAR WLD SUI PEPE GALA LTC TRX BCH UNI'
$symbols = $names -split ' ' | ForEach-Object { $_ + 'USDT' }
$body = @{ symbols = $symbols; timeframe = '4h'; purpose = 'training' } | ConvertTo-Json
$null = Invoke-RestMethod $url -Headers $headers -Method Post -ContentType 'application/json' -Body $body

# Ver cómo van
(Invoke-RestMethod $url -Headers $headers) | Format-Table id, symbol, timeframe, purpose, active,
  @{ n = 'state'; e = { $_.candles.state } }, @{ n = 'total'; e = { $_.candles.total } }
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
