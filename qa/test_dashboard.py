"""Regressões dos filtros no dashboard Streamlit."""

import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


def test_filters_prices_and_variation_by_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uma série e seus indicadores usam a unidade selecionada."""
    path = tmp_path / "gold.csv"
    measures = {
        f"{name}_price_brl_per_unit": "5"
        for name in ("mean", "median", "min", "max", "stddev")
    }
    default = {
        "product": "Produto Exemplo",
        "state": "SP",
        "municipality": "Cidade Exemplo",
        "observation_count": 5,
    } | measures
    series = [
        default | {
            "period_start": period,
            "last_collection_date": period,
            "unit": unit,
            "mean_price_brl_per_unit": price,
        }
        for period, unit, price in [
            ("2026-06-01", "R$/L", "5"),
            ("2026-06-08", "R$/L", "6"),
            ("2026-06-08", "R$/kg", "50"),
        ]
    ]
    series.append(series[0] | {"municipality": "Outra Cidade", "state": "RJ"})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(series[0]))
        writer.writeheader()
        writer.writerows(series)
    monkeypatch.setenv("FUEL_GOLD_CSV", str(path))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard_app.py")).run()
    next(widget for widget in app.selectbox if widget.label == "UF").select("SP").run()
    unit = next(widget for widget in app.selectbox if widget.label == "Unidade")
    assert unit.options == ["R$/L", "R$/kg"]
    assert not app.exception
    assert app.metric[0].value == "R$ 6,000"
    assert app.metric[3].value == "+20.00%"
    unit.select("R$/kg").run()
    assert not app.exception
    assert app.metric[0].value == "R$ 50,000"
    assert app.metric[3].value == "—"
    next(widget for widget in app.selectbox if widget.label == "Unidade").select("R$/L").run()
    comparison = app.multiselect[0]
    comparison.set_value(["Cidade Exemplo / SP", "Outra Cidade / RJ"]).run()
    assert not app.exception
    assert len(app.dataframe) == 2
    compared = app.dataframe[1].value
    assert set(compared["Localidade"]) == {"Cidade Exemplo / SP", "Outra Cidade / RJ"}
    monthly_path = Path(str(path) + "_monthly")
    with monthly_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(series[0]))
        writer.writeheader()
        writer.writerows([
            series[0] | {"period_start": "2026-06-01", "last_collection_date": "2026-06-30"},
            series[1] | {"period_start": "2026-07-01", "last_collection_date": "2026-07-31"},
        ])
    app.radio[0].set_value("Mensal").run()
    assert not app.exception
    assert app.metric[3].value == "+20.00%"
