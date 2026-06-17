"""
dashboard.py
============
Painel interativo no navegador (Streamlit) para brincar com a estrategia.

Voce ajusta os controles na barra lateral (lookback, numero de acoes por perna,
long-short ligado/desligado, custo em pontos-base e o periodo), aperta "Rodar
backtest" e ve na hora as metricas e os graficos — com o ALPHA ACUMULADO sobre
o CDI em destaque.

Como rodar (a partir da pasta backtest_momentum/, com a .venv ativada):
    streamlit run dashboard.py
"""

from __future__ import annotations

import streamlit as st

import backtest
import config
import graficos

st.set_page_config(page_title="Backtest Momentum B3", layout="wide")
st.title("Backtest de Momentum — Bolsa Brasileira (long-short, regua = CDI)")
st.caption(
    "Estudo historico, NAO recomendacao de investimento. A regua de sucesso e o "
    "ALPHA: o retorno ACIMA do CDI. O Ibovespa nao e usado como comparacao."
)

# --------------------------- Controles (barra lateral) ---------------------------
with st.sidebar:
    st.header("Parametros")
    lookback = st.slider("Lookback do momentum (meses)", 1, 24, config.LOOKBACK_PADRAO)
    n_acoes = st.slider("Acoes por perna (long e short)", 1, 25, config.N_ACOES_PADRAO)
    long_short = st.checkbox("Long-short (desmarque p/ so comprado)", config.LONG_SHORT_PADRAO)
    custo_bps = st.number_input(
        "Custo por rebalance (pontos-base, 1 bp = 0,01%)",
        min_value=0.0, max_value=200.0, value=float(config.CUSTO_BPS_PADRAO), step=1.0,
    )
    col_a, col_b = st.columns(2)
    mes_inicio = col_a.text_input("Inicio (AAAA-MM)", "2016-01")
    mes_fim = col_b.text_input("Fim (AAAA-MM)", "2023-12")
    rodar = st.button("Rodar backtest", type="primary", use_container_width=True)

# --------------------------- Execucao ---------------------------
if rodar:
    try:
        with st.spinner("Baixando dados e simulando mes a mes..."):
            res = backtest.executar(
                mes_inicio=mes_inicio,
                mes_fim=mes_fim,
                lookback=lookback,
                n_acoes=n_acoes,
                long_short=long_short,
                custo_bps=custo_bps,
            )
            caminhos = graficos.gerar_todos(res)
    except Exception as e:  # noqa: BLE001 - mostrar o erro de forma clara
        st.error(
            "Nao foi possivel rodar o backtest. Como combinado, paramos com erro "
            "claro em vez de inventar numeros.\n\n"
            f"Detalhe: {e}"
        )
        st.stop()

    m = res.metricas

    # Destaque: ALPHA acumulado sobre o CDI.
    st.subheader("ALPHA sobre o CDI (o que realmente importa)")
    c1, c2, c3 = st.columns(3)
    c1.metric("Alpha acumulado", f"{m['alpha_acumulado']:+.1%}")
    c2.metric("Alpha anualizado", f"{m['alpha_anualizado']:+.2%}")
    c3.metric("Sharpe (vs CDI)", f"{m['sharpe']:.2f}")

    st.image(str(caminhos[1]), caption="Alpha acumulado sobre o CDI")

    # Demais metricas.
    st.subheader("Metricas gerais")
    g1, g2, g3, g4 = st.columns(4)
    g1.metric("Retorno acumulado", f"{m['retorno_acumulado']:+.1%}")
    g2.metric("Retorno anualizado", f"{m['retorno_anualizado']:+.2%}")
    g3.metric("CDI acumulado", f"{m['cdi_acumulado']:+.1%}")
    g4.metric("Meses positivos", f"{m['pct_meses_positivos']:.0%}")
    h1, h2, h3 = st.columns(3)
    h1.metric("Volatilidade anual", f"{m['volatilidade_anualizada']:.2%}")
    h2.metric("Drawdown maximo", f"{m['drawdown_maximo']:.2%}")
    h3.metric("Meses operados", f"{m['meses']}")

    # Demais graficos.
    st.subheader("Graficos")
    col1, col2 = st.columns(2)
    col1.image(str(caminhos[0]), caption="Capital: estrategia vs CDI")
    col2.image(str(caminhos[2]), caption="Drawdown")
    col3, col4 = st.columns(2)
    col3.image(str(caminhos[3]), caption="Retornos mensais (ano x mes)")
    col4.image(str(caminhos[4]), caption="Carteira no ultimo rebalance")
else:
    st.info("Ajuste os parametros na barra lateral e clique em **Rodar backtest**.")
