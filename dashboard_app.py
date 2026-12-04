"""Dashboard local para indicadores Gold agregados."""

from __future__ import annotations

import csv
import os
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import streamlit as st

GOLD_CSV = Path(os.environ.get("FUEL_GOLD_CSV", "data/dashboard/gold_prices"))
MONTHLY_CSV = Path(os.environ.get("FUEL_GOLD_MONTHLY_CSV", str(GOLD_CSV) + "_monthly"))
MINIMUM_OBSERVATIONS = 5


def _read_gold(path: Path) -> list[dict[str, Any]]:
    """Lê o CSV Gold sem depender de pandas ou de conexão com o catálogo Spark."""
    paths = sorted(path.glob("part-*.csv")) if path.is_dir() else [path]
    rows: list[dict[str, Any]] = []
    for csv_path in paths:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for source in csv.DictReader(handle):
                try:
                    source["period_start"] = date.fromisoformat(source["period_start"][:10])
                    source["last_collection_date"] = date.fromisoformat(
                        source["last_collection_date"][:10]
                    )
                    for field in (
                        "mean_price_brl_per_unit",
                        "median_price_brl_per_unit",
                        "min_price_brl_per_unit",
                        "max_price_brl_per_unit",
                        "stddev_price_brl_per_unit",
                    ):
                        source[field] = Decimal(source[field])
                    source["observation_count"] = int(source["observation_count"])
                    rows.append(source)
                except (KeyError, ValueError, InvalidOperation):
                    continue
    return rows


def _format_price(value: Decimal) -> str:
    """Formata preço com vírgula decimal para exibição em português."""
    return f"R$ {value:,.3f}".replace(",", "X").replace(".", ",").replace("X", ".")


def main() -> None:
    """Renderiza filtros, indicadores, séries semanais e limites da amostra."""
    st.set_page_config(page_title="Fuel Intelligence", page_icon="⛽", layout="wide")
    st.title("Fuel Intelligence")
    st.caption(
        "Pesquisa histórica de preços da ANP · valores observados, sem previsão ou tempo real"
    )
    if not GOLD_CSV.exists():
        st.info("Ainda não há resultado Gold para o dashboard. Gere-o com o job PySpark local.")
        st.code("make export-gold")
        st.stop()

    frequency = st.sidebar.radio("Agregação", ["Semanal", "Mensal"])
    gold_path = MONTHLY_CSV if frequency == "Mensal" else GOLD_CSV
    if not gold_path.exists():
        st.info("Gere a saída mensal com make export-gold para consultar este período.")
        st.stop()
    rows = _read_gold(gold_path)
    if not rows:
        st.warning("O arquivo Gold está vazio ou não corresponde ao contrato esperado.")
        st.stop()
    with st.sidebar:
        st.header("Filtros")
        products = sorted({str(row["product"]) for row in rows})
        selected_product = st.selectbox("Produto", products)
        product_rows = [row for row in rows if row["product"] == selected_product]
        states = sorted({row["state"] for row in product_rows})
        selected_state = st.selectbox("UF", states)
        state_rows = [row for row in product_rows if row["state"] == selected_state]
        municipalities = sorted({row["municipality"] for row in state_rows})
        selected_municipality = st.selectbox("Município", municipalities)
        local_rows = [row for row in state_rows if row["municipality"] == selected_municipality]
        selected_unit = st.selectbox("Unidade", sorted({row["unit"] for row in local_rows}))
        series = [row for row in local_rows if row["unit"] == selected_unit]
        include_small = st.checkbox("Incluir amostras com menos de 5 observações", value=False)
        periods = sorted({row["period_start"] for row in series})
        date_range = st.date_input(
            "Período",
            value=(periods[0], periods[-1]),
            min_value=periods[0],
            max_value=periods[-1],
        )
        if include_small:
            st.warning("Linhas com pouca amostra são instáveis; interprete com cautela.")

    if not isinstance(date_range, tuple) or len(date_range) != 2:
        st.info("Selecione o início e o fim do período.")
        st.stop()
    start_date, end_date = date_range

    selected = [
        row
        for row in series
        if start_date <= row["period_start"] <= end_date
        and (include_small or row["observation_count"] >= MINIMUM_OBSERVATIONS)
    ]
    if not selected:
        st.warning("Não há período com amostra suficiente para os filtros escolhidos.")
        st.caption("Critério padrão: pelo menos 5 observações por localidade, produto e semana.")
        st.stop()
    selected.sort(key=lambda row: row["period_start"])
    latest = selected[-1]
    previous = selected[-2] if len(selected) > 1 else None
    delta = None
    consecutive = bool(previous) and (
        latest["period_start"] - previous["period_start"] == timedelta(days=7)
        if frequency == "Semanal"
        else (latest["period_start"].year * 12 + latest["period_start"].month)
        - (previous["period_start"].year * 12 + previous["period_start"].month) == 1
    )
    if (
        previous
        and consecutive
        and previous["mean_price_brl_per_unit"] > 0
    ):
        delta = (
            (latest["mean_price_brl_per_unit"] / previous["mean_price_brl_per_unit"] - 1)
            * Decimal("100")
        )
    first, second, third, fourth = st.columns(4)
    first.metric("Média da amostra mais recente", _format_price(latest["mean_price_brl_per_unit"]))
    second.metric("Mediana da amostra", _format_price(latest["median_price_brl_per_unit"]))
    third.metric("Observações", f"{latest['observation_count']:,}".replace(",", "."))
    fourth.metric(
        "Variação vs. período anterior",
        f"{delta:+.2f}%" if delta is not None else "—",
        help="Compara períodos consecutivos com a mesma unidade e amostra elegível.",
    )
    st.caption(
        f"Última data de coleta: {latest['last_collection_date'].strftime('%d/%m/%Y')} · "
        f"unidade: {latest['unit']} · fonte: CSV da pesquisa ANP"
    )
    st.subheader("Preço médio por período")
    price_label = f"Preço médio ({selected_unit})"
    chart_data = {
        "Período": [row["period_start"].isoformat() for row in selected],
        price_label: [float(row["mean_price_brl_per_unit"]) for row in selected],
    }
    st.line_chart(chart_data, x="Período", y=price_label)
    st.subheader("Resumo da amostra")
    st.dataframe(
        [
            {
                "Início do período": row["period_start"].isoformat(),
                "Média (R$/unidade)": _format_price(row["mean_price_brl_per_unit"]),
                "Mediana (R$/unidade)": _format_price(row["median_price_brl_per_unit"]),
                "Mínimo": _format_price(row["min_price_brl_per_unit"]),
                "Máximo": _format_price(row["max_price_brl_per_unit"]),
                "N observado": row["observation_count"],
                "Última coleta": row["last_collection_date"].isoformat(),
            }
            for row in selected
        ],
        width="stretch",
        hide_index=True,
    )
    st.subheader("Comparar localidades")
    comparable = [
        row for row in rows
        if row["product"] == selected_product and row["unit"] == selected_unit
        and start_date <= row["period_start"] <= end_date
        and (include_small or row["observation_count"] >= MINIMUM_OBSERVATIONS)
    ]
    options = sorted({f"{row['municipality']} / {row['state']}" for row in comparable})
    chosen = st.multiselect("Localidades", options, max_selections=6, key="comparison_places")
    comparison = [
        {
            "Período": row["period_start"].isoformat(),
            "Localidade": f"{row['municipality']} / {row['state']}",
            price_label: float(row["mean_price_brl_per_unit"]),
            "Observações": row["observation_count"],
        }
        for row in comparable
        if f"{row['municipality']} / {row['state']}" in chosen
    ]
    if comparison:
        st.line_chart(comparison, x="Período", y=price_label, color="Localidade")
        st.dataframe(comparison, hide_index=True, width="stretch")
    st.caption(
        "A pesquisa representa os estabelecimentos e períodos efetivamente amostrados pela ANP. "
        "A média não estima preço atual nem garante cobertura de todos os postos."
    )


if __name__ == "__main__":
    main()
