"""Small plotting helpers shared by the notebooks."""

from __future__ import annotations

import os

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from .data import CLASS_COLORS, CLASS_INFO


def init_plotly(offline: bool = False) -> None:
    """Pick a plotly renderer that works in JupyterLab.

    ``offline=True`` embeds plotly.js in the notebook (no internet needed to draw
    figures). Basemap tiles of the interactive maps still need internet; use
    ``map_style="white-bg"`` when the network is not available.
    """
    forced = os.environ.get("CPAZMAL_PLOTLY_RENDERER")
    if forced:
        pio.renderers.default = forced
    elif offline:
        pio.renderers.default = "plotly_mimetype+notebook"
    else:
        pio.renderers.default = "plotly_mimetype+notebook_connected"
    pio.templates.default = "plotly_white"


def map_center(df: pd.DataFrame, lat: str = "lat", lon: str = "lon") -> dict:
    """Centre of the bounding box of the points, for ``px.scatter_map(center=...)``.

    Recent plotly versions leave the map centred on (0, 0) unless ``center`` is given, which shows
    an empty ocean at zoom levels meant for the Alps.
    """
    return {
        "lat": float((df[lat].min() + df[lat].max()) / 2),
        "lon": float((df[lon].min() + df[lon].max()) / 2),
    }


def class_label(acr: str) -> str:
    return f"{acr} - {CLASS_INFO[acr][0]}"


def with_class_names(df: pd.DataFrame, col: str = "class") -> pd.DataFrame:
    out = df.copy()
    out["class_name"] = out[col].map(lambda a: CLASS_INFO[a][0])
    return out


def empty_figure(title: str = "") -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=title, template="plotly_white")
    return fig


__all__ = [
    "CLASS_COLORS",
    "class_label",
    "empty_figure",
    "init_plotly",
    "map_center",
    "with_class_names",
]
