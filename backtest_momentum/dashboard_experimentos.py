"""
dashboard_experimentos.py
=========================
Painel Streamlit para COMPARAR varias configuracoes do backtest de momentum no
Ibovespa de uma vez so (uma "grade de experimentos").

A ideia: em vez de rodar uma configuracao por vez, voce escolhe LISTAS de
parametros (lookbacks, n_acoes, long-short, custos) e um periodo; o painel roda
TODAS as combinacoes e mostra tudo lado a lado, com a regua sendo sempre o CDI
(destaque para o ALPHA sobre o CDI; o Ibovespa NAO e usado como referencia).

Reaproveita a logica ja existente do projeto:
  - backtest.executar(...)  -> baixa dados (com cache) e roda o backtest
  - dados.carregar_composicao_mensal(...) -> composicao historica real

Como rodar (a partir de backtest_momentum/, com a .venv ativada):
    streamlit run dashboard_experimentos.py
"""

from __future__ import annotations

import itertools
from io import StringIO

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

import backtest
import config
import dados


# ===========================================================================
# Funcoes de apoio (sem Streamlit) — faceis de testar e reusar
# ===========================================================================
def label_config(lookback: int, n_acoes: int, long_short: bool, custo_bps: float) -> str:
    """Cria um nome curto e unico para identificar cada configuracao."""
    perna = "LS" if long_short else "L"
    return f"L{lookback}_N{n_acoes}_{perna}_{custo_bps:g}bps"


def verificar_composicao(mes_inicio: str, mes_fim: str) -> dict:
    """Confere se a composicao mensal existe e cobre o periodo pedido.

    Devolve um dicionario com: ok, meses cobertos e meses faltando. NUNCA cai
    para a composicao atual estatica — se faltar, sinaliza para parar."""
    comp = dados.carregar_composicao_mensal()  # levanta erro claro se faltar arquivo
    meses_pedidos = pd.period_range(mes_inicio, mes_fim, freq="M").astype(str).tolist()
    meses_tem = set(comp["mes"].unique())
    faltando = [m for m in meses_pedidos if m not in meses_tem]
    return {
        "ok": len(faltando) == 0,
        "meses_pedidos": len(meses_pedidos),
        "meses_cobertos": len(meses_pedidos) - len(faltando),
        "meses_faltando": faltando,
    }


def linha_tabela(label: str, p: dict, m: dict) -> dict:
    """Monta uma linha da tabela-resumo a partir dos parametros e metricas."""
    return {
        "config": label,
        "lookback": p["lookback"],
        "n_acoes": p["n_acoes"],
        "long_short": "Sim" if p["long_short"] else "Nao",
        "custo_bps": p["custo_bps"],
        "ret_anualizado": m["retorno_anualizado"],
        "alpha_anualizado": m["alpha_anualizado"],
        "ret_acumulado": m["retorno_acumulado"],
        "volatilidade": m["volatilidade_anualizada"],
        "sharpe": m["sharpe"],
        "drawdown_max": m["drawdown_maximo"],
        "meses_positivos": m["pct_meses_positivos"],
        "turnover_medio": m.get("turnover_medio", float("nan")),
        "custo_total": m.get("custo_total_estimado", float("nan")),
        "meses": m["meses"],
    }


def gerar_alertas(p: dict, m: dict, serie: pd.DataFrame) -> list[tuple[str, str]]:
    """Lista de alertas automaticos de vieses/suspeitas. Cada item e
    (nivel, texto), com nivel em {'erro', 'aviso', 'info'}."""
    alertas: list[tuple[str, str]] = []

    if m["sharpe"] > 3:
        alertas.append(("aviso", f"Sharpe muito alto ({m['sharpe']:.2f}). "
                        "Desconfie: pode haver look-ahead, erro de dado ou overfitting."))
    if m["meses"] < 36:
        alertas.append(("aviso", f"Periodo curto ({m['meses']} meses). "
                        "Poucos dados = conclusao fraca; teste janelas maiores."))
    if p["custo_bps"] == 0:
        alertas.append(("info", "Custo ZERO: resultado otimista. "
                        "Compare com versoes com custo (ex.: 10 ou 25 bps)."))
    if m["drawdown_maximo"] > -0.05:
        alertas.append(("aviso", f"Drawdown maximo raso ({m['drawdown_maximo']:.1%}). "
                        "Para long-short de acoes, e suspeito de ser bom demais."))
    if p["n_acoes"] < 5:
        alertas.append(("aviso", f"Poucas acoes por perna ({p['n_acoes']}). "
                        "Carteira concentrada e mais ruidosa/arriscada."))

    # Dependencia de um unico mes: quanto o melhor mes pesa no ganho acima do CDI?
    exc = serie["ret_excedente"]
    soma_pos = exc[exc > 0].sum()
    if soma_pos > 0:
        peso_top = exc.max() / soma_pos
        if peso_top > 0.5:
            alertas.append(("aviso",
                f"Resultado dependente de 1 mes: o melhor mes responde por "
                f"{peso_top:.0%} de todo o ganho acima do CDI."))

    return alertas


def montar_markdown(df: pd.DataFrame, periodo: tuple[str, str]) -> str:
    """Gera o resumo em portugues (experimentos.md) com melhores/piores e
    alertas de vieses gerais."""
    ini, fim = periodo
    melhor = df.loc[df["alpha_anualizado"].idxmax()]
    pior = df.loc[df["alpha_anualizado"].idxmin()]
    out = StringIO()
    out.write("# Resumo dos experimentos de momentum (B3)\n\n")
    out.write(f"- Periodo testado: **{ini} a {fim}**\n")
    out.write(f"- Configuracoes rodadas: **{len(df)}**\n")
    out.write("- Regua de comparacao: **CDI** (o Ibovespa nao e usado).\n\n")

    out.write("## Melhor configuracao (por alpha anualizado)\n")
    out.write(f"- **{melhor['config']}** — alpha anualizado "
              f"{melhor['alpha_anualizado']:+.2%}, Sharpe {melhor['sharpe']:.2f}, "
              f"drawdown {melhor['drawdown_max']:.1%}, {int(melhor['meses'])} meses.\n\n")
    out.write("## Pior configuracao (por alpha anualizado)\n")
    out.write(f"- **{pior['config']}** — alpha anualizado "
              f"{pior['alpha_anualizado']:+.2%}, Sharpe {pior['sharpe']:.2f}.\n\n")

    # Efeito do custo: media de alpha por nivel de custo.
    out.write("## Efeito do custo de transacao\n")
    por_custo = df.groupby("custo_bps")["alpha_anualizado"].mean()
    for custo, val in por_custo.items():
        marca = "  (SEM custo)" if custo == 0 else ""
        out.write(f"- {custo:g} bps: alpha anualizado medio {val:+.2%}{marca}\n")
    out.write("\n")

    out.write("## Alertas de vieses (leia com atencao)\n")
    out.write("- **Look-ahead**: cada experimento usa so dados ate cada rebalance.\n")
    out.write("- **Sobrevivencia**: usamos a composicao mensal REAL do Ibovespa; "
              "se ela faltar, o painel para com erro (nao usa a lista de hoje).\n")
    if (df["custo_bps"] == 0).any():
        out.write("- Ha configuracoes com **custo zero** (otimistas).\n")
    if (df["meses"] < 36).any():
        out.write("- Ha configuracoes com **periodo curto** (< 36 meses).\n")
    if (df["sharpe"] > 3).any():
        out.write("- Ha **Sharpe > 3** (bom demais; investigue antes de acreditar).\n")
    out.write("\n> Estudo historico, nao recomendacao de investimento. Custos de "
              "aluguel do short e garantias de margem NAO estao modelados.\n")
    return out.getvalue()


@st.cache_data(show_spinner=False)
def rodar_um(mes_inicio: str, mes_fim: str, lookback: int, n_acoes: int,
             long_short: bool, custo_bps: float) -> dict:
    """Roda UMA configuracao e devolve um dicionario serializavel (cacheado).

    O cache do Streamlit guarda o resultado por configuracao: na primeira vez e
    mais lento (baixa dados); nas seguintes, fica instantaneo."""
    res = backtest.executar(
        mes_inicio=mes_inicio, mes_fim=mes_fim, lookback=lookback,
        n_acoes=n_acoes, long_short=long_short, custo_bps=custo_bps,
    )
    return {
        "metricas": res.metricas,
        "parametros": res.parametros,
        "serie": res.serie,
        "carteira": res.carteira_ultimo_rebalance,
        "mes_ultimo": res.mes_ultimo_rebalance,
    }


def salvar_arquivos(tabela: pd.DataFrame, periodo: tuple[str, str]) -> None:
    """Salva experimentos.csv (acumulando o historico de rodadas) e
    experimentos.md (resumo automatico)."""
    csv_path = config.RAIZ / "experimentos.csv"
    if csv_path.exists():
        antigo = pd.read_csv(csv_path)
        juntos = pd.concat([antigo, tabela], ignore_index=True)
        juntos = juntos.drop_duplicates(subset=["config", "meses"], keep="last")
    else:
        juntos = tabela
    juntos.to_csv(csv_path, index=False)
    (config.RAIZ / "experimentos.md").write_text(
        montar_markdown(tabela, periodo), encoding="utf-8")


# ===========================================================================
# Interface (Streamlit) — fica dentro de main() para nao executar no import,
# permitindo que os testes importem apenas as funcoes de apoio acima.
# ===========================================================================
def main() -> None:
    st.set_page_config(page_title="Experimentos de Momentum (B3)", layout="wide")
    st.title("Comparador de Experimentos — Momentum na B3")
    st.caption("A regua de TODAS as comparacoes e o CDI (carteira long-short). "
               "Destaque para o ALPHA sobre o CDI. Estudo historico, nao recomendacao.")

    # ----------------------------- Sidebar -----------------------------
    with st.sidebar:
        st.header("Grade de experimentos")
        lookbacks = st.multiselect("Lookbacks (meses)", [3, 6, 9, 12, 18, 24],
                                   default=[3, 6, 9, 12])
        ns = st.multiselect("Acoes por perna (n_acoes)", [3, 5, 10, 15, 20],
                            default=[5, 10, 20])
        ls_opcoes = st.multiselect("Long-short?", ["Sim", "Nao"], default=["Sim"])
        custos = st.multiselect("Custos por rebalance (bps)", [0, 5, 10, 25, 50],
                                default=[0, 10, 25])
        col_a, col_b = st.columns(2)
        mes_inicio = col_a.text_input("Inicio (AAAA-MM)", "2016-01")
        mes_fim = col_b.text_input("Fim (AAAA-MM)", "2023-12")

        total = len(lookbacks) * len(ns) * max(len(ls_opcoes), 1) * len(custos)
        st.metric("Combinacoes a rodar", total)
        rodar = st.button("Rodar grade de experimentos", type="primary",
                          use_container_width=True)
        st.caption("1a execucao baixa os dados (mais lenta). Depois fica em cache "
                   "e as comparacoes ficam rapidas.")

    # Guarda os resultados entre interacoes (detalhe/graficos sem re-rodar).
    if "exp_resultados" not in st.session_state:
        st.session_state.exp_resultados = {}
        st.session_state.exp_tabela = None
        st.session_state.exp_periodo = None

    # ----------------------- Execucao da grade -----------------------
    if rodar:
        # 1) Checagem da composicao real ANTES de tudo (sem cair para lista atual).
        try:
            chk = verificar_composicao(mes_inicio, mes_fim)
        except Exception as e:  # noqa: BLE001
            st.error("Composicao historica do Ibovespa indisponivel. Como combinado, "
                     "PARAMOS com erro claro (nao usamos a lista atual do indice).\n\n"
                     f"Detalhe: {e}")
            st.stop()

        if not chk["ok"]:
            st.error(
                f"A composicao mensal esta INCOMPLETA para {mes_inicio}..{mes_fim}: "
                f"{chk['meses_cobertos']}/{chk['meses_pedidos']} meses cobertos.\n\n"
                f"Meses faltando: {', '.join(chk['meses_faltando'][:12])}"
                f"{' ...' if len(chk['meses_faltando']) > 12 else ''}\n\n"
                "Reconstrua o historico com construir_composicao.py antes de rodar."
            )
            st.stop()

        ls_bools = [v == "Sim" for v in ls_opcoes] or [True]
        combos = list(itertools.product(lookbacks, ns, ls_bools, custos))
        if not combos:
            st.warning("Escolha pelo menos um valor em cada lista da barra lateral.")
            st.stop()

        resultados: dict[str, dict] = {}
        linhas = []
        erros = []
        barra = st.progress(0.0, text="Rodando experimentos...")
        for i, (lb, n, ls, cb) in enumerate(combos, start=1):
            lab = label_config(lb, n, ls, cb)
            barra.progress(i / len(combos), text=f"({i}/{len(combos)}) {lab}")
            try:
                payload = rodar_um(mes_inicio, mes_fim, lb, n, ls, float(cb))
            except Exception as e:  # noqa: BLE001
                erros.append((lab, str(e)))
                continue
            resultados[lab] = payload
            linhas.append(linha_tabela(lab, payload["parametros"], payload["metricas"]))
        barra.empty()

        if erros:
            st.warning(f"{len(erros)} configuracao(oes) falharam (ex.: dados "
                       f"insuficientes). Primeiro: {erros[0][0]} -> {erros[0][1][:160]}")
        if not linhas:
            st.error("Nenhuma configuracao rodou com sucesso. Verifique dados, "
                     "periodo e composicao.")
            st.stop()

        tabela = pd.DataFrame(linhas).sort_values("alpha_anualizado", ascending=False)
        st.session_state.exp_resultados = resultados
        st.session_state.exp_tabela = tabela
        st.session_state.exp_periodo = (mes_inicio, mes_fim)
        salvar_arquivos(tabela, (mes_inicio, mes_fim))
        st.success(f"Pronto! {len(linhas)} experimentos rodados. "
                   "Salvos em experimentos.csv e experimentos.md.")

    # ----------------------- Exibicao dos resultados -----------------------
    tabela = st.session_state.exp_tabela
    if tabela is None:
        st.info("Configure a grade na barra lateral e clique em "
                "**Rodar grade de experimentos**.")
        st.stop()

    resultados = st.session_state.exp_resultados
    periodo = st.session_state.exp_periodo

    # Cards de destaque
    melhor = tabela.iloc[0]
    st.subheader("Destaques (melhor configuracao por ALPHA sobre o CDI)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Melhor config", melhor["config"])
    c2.metric("Alpha anualizado", f"{melhor['alpha_anualizado']:+.2%}")
    c3.metric("Sharpe (vs CDI)", f"{melhor['sharpe']:.2f}")
    c4.metric("Drawdown maximo", f"{melhor['drawdown_max']:.1%}")

    # Tabela ordenavel (as colunas % estao em fracao; o format multiplica visualmente)
    st.subheader("Tabela de experimentos (clique nos cabecalhos para ordenar)")
    vis = tabela.copy()
    for col in ["ret_anualizado", "alpha_anualizado", "ret_acumulado", "volatilidade",
                "drawdown_max", "meses_positivos", "custo_total"]:
        vis[col] = vis[col] * 100
    st.dataframe(
        vis, use_container_width=True, hide_index=True,
        column_config={
            "ret_anualizado": st.column_config.NumberColumn("Ret. anual", format="%.2f%%"),
            "alpha_anualizado": st.column_config.NumberColumn("ALPHA anual", format="%.2f%%"),
            "ret_acumulado": st.column_config.NumberColumn("Ret. acum.", format="%.1f%%"),
            "volatilidade": st.column_config.NumberColumn("Vol. anual", format="%.2f%%"),
            "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f"),
            "drawdown_max": st.column_config.NumberColumn("DD max", format="%.1f%%"),
            "meses_positivos": st.column_config.NumberColumn("Meses +", format="%.0f%%"),
            "turnover_medio": st.column_config.NumberColumn("Turnover", format="%.2f"),
            "custo_total": st.column_config.NumberColumn("Custo total", format="%.2f%%"),
        },
    )
    st.caption("ALPHA anual = retorno anualizado ACIMA do CDI. 'Custo total' e o "
               "arrasto somado dos custos no periodo (0 quando custo = 0 bps).")

    # Graficos comparativos
    st.subheader("Graficos comparativos")
    g1, g2 = st.columns(2)

    # (a) Dispersao Sharpe x drawdown (cor=custo, tamanho=alpha)
    with g1:
        fig, ax = plt.subplots(figsize=(6, 5))
        base = tabela["alpha_anualizado"] - tabela["alpha_anualizado"].min() + 1e-9
        tamanho = 40 + 600 * base
        sc = ax.scatter(tabela["drawdown_max"] * 100, tabela["sharpe"],
                        c=tabela["custo_bps"], s=tamanho, cmap="viridis",
                        alpha=0.8, edgecolors="black", linewidths=0.5)
        ax.set_xlabel("Drawdown maximo (%)")
        ax.set_ylabel("Sharpe (vs CDI)")
        ax.set_title("Sharpe x Drawdown\n(cor = custo bps, tamanho = alpha)")
        ax.axhline(0, color="gray", lw=0.8)
        fig.colorbar(sc, ax=ax, label="Custo (bps)")
        ax.grid(True, alpha=0.3)
        st.pyplot(fig)
        plt.close(fig)

    # (b) Heatmap de Sharpe por lookback x n_acoes (media sobre custo/long-short)
    with g2:
        pivo = tabela.pivot_table(index="lookback", columns="n_acoes",
                                  values="sharpe", aggfunc="mean")
        fig, ax = plt.subplots(figsize=(6, 5))
        im = ax.imshow(pivo.values, cmap="RdYlGn", aspect="auto")
        ax.set_xticks(range(len(pivo.columns)))
        ax.set_xticklabels(pivo.columns)
        ax.set_yticks(range(len(pivo.index)))
        ax.set_yticklabels(pivo.index)
        ax.set_xlabel("n_acoes")
        ax.set_ylabel("lookback")
        ax.set_title("Sharpe medio por lookback x n_acoes")
        for ii in range(pivo.shape[0]):
            for jj in range(pivo.shape[1]):
                v = pivo.values[ii, jj]
                if not np.isnan(v):
                    ax.text(jj, ii, f"{v:.2f}", ha="center", va="center", fontsize=8)
        fig.colorbar(im, ax=ax, label="Sharpe")
        st.pyplot(fig)
        plt.close(fig)

    # (c) Capital E alpha acumulado das 3 melhores vs CDI
    st.markdown("**Top 3 configuracoes: capital e ALPHA acumulado (vs CDI)**")
    top3 = tabela.head(3)["config"].tolist()
    fig, (axc, axa) = plt.subplots(1, 2, figsize=(13, 4.5))
    cdi_plotado = False
    for lab in top3:
        s = resultados[lab]["serie"]
        axc.plot(s.index, s["capital_estrategia"], label=lab, linewidth=1.8)
        axa.plot(s.index, s["alpha_acumulado"] * 100, label=lab, linewidth=1.8)
        if not cdi_plotado:
            axc.plot(s.index, s["capital_cdi"], label="CDI", color="black",
                     linestyle="--", linewidth=1.5)
            cdi_plotado = True
    axc.set_title("Capital (R$ 1,00) vs CDI")
    axc.set_ylabel("Capital")
    axc.legend(fontsize=8)
    axc.grid(True, alpha=0.3)
    axa.axhline(0, color="black", lw=1)
    axa.set_title("ALPHA acumulado sobre o CDI (%)")
    axa.set_ylabel("Alpha (%)")
    axa.legend(fontsize=8)
    axa.grid(True, alpha=0.3)
    st.pyplot(fig)
    plt.close(fig)

    # (d) Comparacao com/sem custos (pares equivalentes)
    st.markdown("**Efeito dos custos (mesmo lookback/n_acoes/long-short, custo diferente)**")
    tabela = tabela.assign(
        base=tabela["lookback"].astype(str) + "|" + tabela["n_acoes"].astype(str)
        + "|" + tabela["long_short"])
    pares = tabela.groupby("base").filter(lambda g: g["custo_bps"].nunique() > 1)
    if pares.empty:
        st.info("Para ver este grafico, selecione 2+ valores de custo (ex.: 0 e 25 bps) "
                "mantendo o resto igual.")
    else:
        fig, ax = plt.subplots(figsize=(11, 4))
        bases = sorted(pares["base"].unique())
        custos_unicos = sorted(pares["custo_bps"].unique())
        largura = 0.8 / len(custos_unicos)
        x = np.arange(len(bases))
        for k, cb in enumerate(custos_unicos):
            vals = [pares[(pares["base"] == b) & (pares["custo_bps"] == cb)]
                    ["alpha_anualizado"].mean() for b in bases]
            ax.bar(x + k * largura, np.array(vals) * 100, width=largura,
                   label=f"{cb:g} bps")
        ax.set_xticks(x + largura * (len(custos_unicos) - 1) / 2)
        ax.set_xticklabels(bases, rotation=30, ha="right", fontsize=8)
        ax.set_ylabel("Alpha anualizado (%)")
        ax.set_title("Alpha com e sem custos (lookback|n_acoes|long_short)")
        ax.axhline(0, color="gray", lw=0.8)
        ax.legend(title="Custo")
        ax.grid(True, axis="y", alpha=0.3)
        st.pyplot(fig)
        plt.close(fig)

    # Detalhe de uma configuracao
    st.subheader("Detalhe de uma configuracao")
    escolha = st.selectbox("Escolha a configuracao", tabela["config"].tolist())
    if escolha:
        pay = resultados[escolha]
        p, m, s = pay["parametros"], pay["metricas"], pay["serie"]

        d1, d2, d3, d4 = st.columns(4)
        d1.metric("Alpha anualizado", f"{m['alpha_anualizado']:+.2%}")
        d2.metric("Ret. anualizado", f"{m['retorno_anualizado']:+.2%}")
        d3.metric("Sharpe", f"{m['sharpe']:.2f}")
        d4.metric("Drawdown max", f"{m['drawdown_maximo']:.1%}")
        d5, d6, d7, d8 = st.columns(4)
        d5.metric("Volatilidade", f"{m['volatilidade_anualizada']:.2%}")
        d6.metric("Meses positivos", f"{m['pct_meses_positivos']:.0%}")
        d7.metric("Turnover medio", f"{m.get('turnover_medio', float('nan')):.2f}")
        custo_txt = "0 (SEM custo)" if p["custo_bps"] == 0 else f"{p['custo_bps']:g} bps"
        d8.metric("Custo aplicado", custo_txt)

        cc1, cc2 = st.columns(2)
        with cc1:
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.plot(s.index, s["capital_estrategia"], label="Estrategia", linewidth=1.8)
            ax.plot(s.index, s["capital_cdi"], label="CDI", linestyle="--", linewidth=1.5)
            ax.set_title("Capital vs CDI")
            ax.legend()
            ax.grid(True, alpha=0.3)
            st.pyplot(fig)
            plt.close(fig)
        with cc2:
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.fill_between(s.index, s["drawdown"] * 100, 0, color="#cf222e", alpha=0.4)
            ax.set_title("Drawdown (%)")
            ax.grid(True, alpha=0.3)
            st.pyplot(fig)
            plt.close(fig)

        # Ultimos ativos comprados/vendidos
        cart = pay["carteira"]
        comprados = sorted([t for t, w in cart.items() if w > 0])
        vendidos = sorted([t for t, w in cart.items() if w < 0])
        e1, e2 = st.columns(2)
        e1.markdown(f"**Comprados (long) — {pay['mes_ultimo']}**\n\n" +
                    (", ".join(comprados) if comprados else "—"))
        e2.markdown(f"**Vendidos (short) — {pay['mes_ultimo']}**\n\n" +
                    (", ".join(vendidos) if vendidos else "—"))

        # Alertas automaticos
        st.markdown("**Alertas automaticos (vieses/suspeitas)**")
        alertas = gerar_alertas(p, m, s)
        if not alertas:
            st.success("Sem alertas obvios — ainda assim, mantenha o ceticismo.")
        for nivel, texto in alertas:
            if nivel == "erro":
                st.error(texto)
            elif nivel == "aviso":
                st.warning(texto)
            else:
                st.info(texto)

    # Exportar / copiar resumo
    st.subheader("Exportar")
    exp1, exp2 = st.columns(2)
    with exp1:
        st.download_button(
            "Baixar experimentos.csv",
            data=tabela.drop(columns=["base"], errors="ignore").to_csv(index=False).encode("utf-8"),
            file_name="experimentos.csv", mime="text/csv",
            use_container_width=True,
        )
    with exp2:
        md = montar_markdown(tabela, periodo)
        st.download_button(
            "Baixar experimentos.md", data=md.encode("utf-8"),
            file_name="experimentos.md", mime="text/markdown",
            use_container_width=True,
        )
    with st.expander("Ver/copiar resumo para o relatorio (experimentos.md)"):
        st.text_area("Resumo", montar_markdown(tabela, periodo), height=300)


if __name__ == "__main__":
    main()
