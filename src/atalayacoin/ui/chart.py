"""Gráfico de velas para ECharts. Solo dibuja: los `float` de aquí no se usan para calcular."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.ui.layout import LINE, MUTED, SURFACE, TEXT

LOCAL = ZoneInfo("America/Guatemala")
UP = "#1baf7a"
DOWN = "#e34948"
VISIBLE_AT_FIRST = 120

# Verde y rojo se confunden con daltonismo: la que sube va hueca y la que baja, rellena.
_CANDLE = {"color": SURFACE, "borderColor": UP, "color0": DOWN, "borderColor0": DOWN}

_TOOLTIP = """(points) => {
  const candle = points.find((p) => p.seriesType === 'candlestick');
  const volume = points.find((p) => p.seriesType === 'bar');
  const number = (value) => Number(value).toLocaleString('es-GT', { maximumFractionDigits: 8 });
  const lines = [points[0].axisValue];
  if (candle) {
    const [, open, close, low, high] = candle.data;
    const change = ((close - open) / open) * 100;
    lines.push(`Apertura ${number(open)}`, `Máximo ${number(high)}`, `Mínimo ${number(low)}`,
      `Cierre ${number(close)} (${change >= 0 ? '+' : ''}${change.toFixed(2)}%)`);
  }
  if (volume) lines.push(`Volumen ${Math.round(volume.data).toLocaleString('es-GT')} USDT`);
  return lines.join('<br>');
}"""


def moment(at: datetime, timeframe: Timeframe) -> str:
    """Apertura en hora de Guatemala. Las velas de un día se nombran por su día UTC."""
    if timeframe is Timeframe.D1:
        return f"{at:%d/%m/%Y}"
    return f"{at.astimezone(LOCAL):%d/%m/%Y %H:%M}"


def candle_chart(candles: Sequence[Candle], timeframe: Timeframe) -> dict[str, Any]:
    labels = [moment(candle.open_time, timeframe) for candle in candles]
    start = max(0.0, 100 - 100 * VISIBLE_AT_FIRST / max(len(candles), 1))
    axis = {
        "type": "category",
        "data": labels,
        "axisLine": {"lineStyle": {"color": LINE}},
        "axisTick": {"show": False},
    }
    # Sin `outerBounds`, que encoge un gráfico y no el otro cuando sus etiquetas no caben.
    grid = {"left": 8, "right": 64, "outerBoundsMode": "none"}
    scale = {"scale": True, "position": "right", "axisLabel": {"color": MUTED}}
    return {
        "animation": False,
        "axisPointer": {"link": [{"xAxisIndex": "all"}]},
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "cross", "label": {"backgroundColor": LINE}},
            "backgroundColor": SURFACE,
            "borderColor": LINE,
            "textStyle": {"color": TEXT},
            "confine": True,
            ":formatter": _TOOLTIP,
        },
        "grid": [
            grid | {"top": 12, "height": "64%"},
            grid | {"top": "72%", "height": "12%"},
        ],
        "xAxis": [
            axis | {"axisLabel": {"show": False}, "axisPointer": {"label": {"show": False}}},
            axis
            | {
                "gridIndex": 1,
                "axisLabel": {"color": MUTED, "hideOverlap": True, "alignMinLabel": "left"},
            },
        ],
        "yAxis": [
            scale | {"splitLine": {"lineStyle": {"color": LINE}}},
            {"gridIndex": 1, "axisLabel": {"show": False}, "splitLine": {"show": False}},
        ],
        "dataZoom": [
            {"type": "inside", "xAxisIndex": [0, 1], "start": start, "end": 100},
            {
                "type": "slider",
                "xAxisIndex": [0, 1],
                "start": start,
                "end": 100,
                "bottom": 4,
                "height": 24,
                "borderColor": LINE,
                "textStyle": {"color": MUTED},
                "showDetail": False,
            },
        ],
        "series": [
            {
                "type": "candlestick",
                "name": "Precio",
                "data": [
                    [float(c.open), float(c.close), float(c.low), float(c.high)] for c in candles
                ],
                "itemStyle": _CANDLE,
            },
            {
                "type": "bar",
                "name": "Volumen",
                "xAxisIndex": 1,
                "yAxisIndex": 1,
                "data": [float(round(c.quote_volume)) for c in candles],
                "itemStyle": {"color": MUTED},
                "large": True,
            },
        ],
    }
