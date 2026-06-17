"""
backtest.py
===========
O "relogio" da simulacao. Aqui o tempo anda mes a mes, SEMPRE usando apenas a
informacao disponivel ate cada data de rebalance (cuidado com look-ahead: olhar
o futuro sem querer e o erro mais comum em backtests).

A cada fim de mes:
  1) descobrimos quais acoes estavam no Ibovespa naquele mes (composicao real);
  2) calculamos o sinal de momentum com precos ATE aquele mes;
  3) montamos a carteira (top N comprados / bottom N vendidos);
  4) "seguramos" a carteira pelo mes seguinte e medimos o retorno realizado.

Contas de dinheiro (a parte importante):
  - A estrategia long-short e auto-financiada: a venda (short) banca a compra
    (long), entao o CAIXA fica rendendo CDI. Por isso, no long-short:
        retorno_do_mes = CDI + (retorno_long - retorno_short) - custo
  - No modo somente comprado (long_short=False), ficamos investidos nas acoes:
        retorno_do_mes = retorno_long - custo
  - A REGUA de sucesso e sempre o CDI. O que interessa e o ALPHA: quanto
    rendemos ACIMA do CDI. (O Ibovespa NAO e usado como regua.)

Metricas calculadas: retorno acumulado, retorno anualizado, alpha anualizado
sobre o CDI, volatilidade anualizada, indice de Sharpe (excedente sobre o CDI
dividido pela volatilidade), drawdown maximo e % de meses positivos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config
import dados
import estrategia


@dataclass
class Resultado:
    """Pacote com tudo que o backtest produz, para os graficos e o dashboard."""
    metricas: dict
    serie: pd.DataFrame            # curvas mensais (capital, alpha, drawdown...)
    carteira_ultimo_rebalance: dict[str, float]
    mes_ultimo_rebalance: str
    parametros: dict = field(default_factory=dict)


def rodar_backtest(
    precos_diarios: pd.DataFrame,
    composicao: pd.DataFrame,
    fator_cdi_diario: pd.Series,
    lookback: int = config.LOOKBACK_PADRAO,
    n_acoes: int = config.N_ACOES_PADRAO,
    long_short: bool = config.LONG_SHORT_PADRAO,
    custo_bps: float = config.CUSTO_BPS_PADRAO,
    mes_inicio: str | None = None,
    mes_fim: str | None = None,
) -> Resultado:
    """Roda a simulacao mes a mes e devolve um Resultado.

    `mes_inicio`/`mes_fim` (formato 'AAAA-MM') limitam o periodo em que a
    estrategia opera; os meses ANTERIORES a `mes_inicio` ainda sao usados como
    historico para o calculo do momentum (sem isso nao haveria look-back)."""
    # --- Preparo dos dados mensais ---
    pm = dados.precos_mensais(precos_diarios)
    rm = dados.retornos_mensais(pm)
    sinal = estrategia.calcular_momentum(pm, lookback)
    cdi_m = dados.cdi_mensal(fator_cdi_diario, pm.index)

    custo_frac = custo_bps / 10_000.0  # de pontos-base para fracao (100 bps = 1%)

    # Vamos varrer cada mes t e realizar o retorno no mes seguinte (t+1).
    meses = pm.index
    registros = []                  # linhas (data_realizada, ret_estrategia, ret_cdi)
    carteira_anterior: dict[str, float] = {}
    ultima_carteira: dict[str, float] = {}
    ultimo_mes_reb = ""
    giros: list[float] = []         # "giro" (mudanca de pesos) de cada rebalance
    custo_total = 0.0               # soma do custo aplicado (arrasto sobre o retorno)

    for i in range(len(meses) - 1):
        t = meses[i]
        t_prox = meses[i + 1]
        mes_str = t.strftime("%Y-%m")

        # Respeita o periodo pedido para OPERAR (mas nao para o historico).
        if mes_inicio is not None and mes_str < mes_inicio:
            continue
        if mes_fim is not None and mes_str > mes_fim:
            break

        # 1) Universo real daquele mes (so informacao disponivel ate t).
        universo = dados.universo_no_mes(composicao, mes_str)
        if not universo:
            # Sem composicao para o mes: sem operacao, caixa rende CDI.
            registros.append((t_prox, cdi_m.get(t_prox, np.nan), cdi_m.get(t_prox, np.nan)))
            continue

        # 2) e 3) Sinal e carteira do mes.
        carteira = estrategia.montar_carteira(
            sinal.loc[t], universo, n_acoes=n_acoes, long_short=long_short
        )

        if carteira:
            ultima_carteira = carteira
            ultimo_mes_reb = mes_str

        # 4) Retorno realizado no mes seguinte (t -> t+1).
        ret_prox = rm.loc[t_prox]
        ret_ativo = 0.0
        for ticker, peso in carteira.items():
            r = ret_prox.get(ticker, np.nan)
            if pd.notna(r):
                ret_ativo += peso * r  # peso ja vem com sinal (+ long / - short)

        # Custo do rebalance: proporcional ao "giro" (quanto a carteira mudou).
        giro = _giro(carteira_anterior, carteira)
        custo = custo_frac * giro
        carteira_anterior = carteira
        giros.append(giro)
        custo_total += custo

        cdi_prox = cdi_m.get(t_prox, np.nan)
        if pd.isna(cdi_prox):
            raise RuntimeError(
                f"CDI ausente para o mes {t_prox:%Y-%m}. O CDI e essencial "
                "(regua do alpha). Baixe a serie completa antes de rodar."
            )

        if long_short:
            ret_estrategia = cdi_prox + ret_ativo - custo
        else:
            ret_estrategia = ret_ativo - custo

        registros.append((t_prox, ret_estrategia, cdi_prox))

    if len(registros) < 2:
        raise RuntimeError(
            "Dados insuficientes para o backtest (menos de 2 meses operados).\n"
            "Verifique o periodo, o lookback e se ha precos/CDI/composicao no "
            "intervalo pedido."
        )

    serie = _montar_serie(registros)
    metricas = _calcular_metricas(serie)
    # Metricas de rotatividade/custo (uteis para comparar configuracoes).
    metricas["turnover_medio"] = float(np.mean(giros)) if giros else 0.0
    metricas["custo_total_estimado"] = float(custo_total)

    return Resultado(
        metricas=metricas,
        serie=serie,
        carteira_ultimo_rebalance=ultima_carteira,
        mes_ultimo_rebalance=ultimo_mes_reb,
        parametros={
            "lookback": lookback,
            "n_acoes": n_acoes,
            "long_short": long_short,
            "custo_bps": custo_bps,
            "mes_inicio": mes_inicio,
            "mes_fim": mes_fim,
        },
    )


def _giro(antiga: dict[str, float], nova: dict[str, float]) -> float:
    """Mede o quanto a carteira mudou de um mes para o outro (soma das mudancas
    de peso). Serve de base para cobrar o custo de transacao."""
    tickers = set(antiga) | set(nova)
    return float(sum(abs(nova.get(t, 0.0) - antiga.get(t, 0.0)) for t in tickers))


def _montar_serie(registros: list[tuple]) -> pd.DataFrame:
    """Transforma a lista (data, ret_estrategia, ret_cdi) nas curvas que os
    graficos usam: capital da estrategia, capital do CDI, alpha acumulado e
    drawdown."""
    serie = pd.DataFrame(registros, columns=["data", "ret_estrategia", "ret_cdi"])
    serie = serie.set_index("data").sort_index()
    serie["ret_excedente"] = serie["ret_estrategia"] - serie["ret_cdi"]

    # Capital = quanto vira R$ 1,00 investido, capitalizando os retornos mensais.
    serie["capital_estrategia"] = (1.0 + serie["ret_estrategia"]).cumprod()
    serie["capital_cdi"] = (1.0 + serie["ret_cdi"]).cumprod()

    # Alpha acumulado = capitalizacao do retorno EXCEDENTE (estrategia - CDI).
    # E o grafico mais importante: mostra o ganho ACIMA do CDI ao longo do tempo.
    serie["alpha_acumulado"] = (1.0 + serie["ret_excedente"]).cumprod() - 1.0

    # Drawdown = queda em relacao ao topo historico do capital da estrategia.
    pico = serie["capital_estrategia"].cummax()
    serie["drawdown"] = serie["capital_estrategia"] / pico - 1.0
    return serie


def _calcular_metricas(serie: pd.DataFrame) -> dict:
    """Calcula as metricas-resumo a partir das curvas mensais."""
    r = serie["ret_estrategia"]
    c = serie["ret_cdi"]
    excedente = serie["ret_excedente"]
    n = len(r)

    ret_total = serie["capital_estrategia"].iloc[-1] - 1.0
    cdi_total = serie["capital_cdi"].iloc[-1] - 1.0
    alpha_total = serie["alpha_acumulado"].iloc[-1]

    # Anualizacao: elevamos o fator total a (12 / numero_de_meses).
    ret_anual = (1.0 + ret_total) ** (12.0 / n) - 1.0
    cdi_anual = (1.0 + cdi_total) ** (12.0 / n) - 1.0
    alpha_anual = (1.0 + alpha_total) ** (12.0 / n) - 1.0

    vol_anual = r.std(ddof=1) * np.sqrt(12)

    # Sharpe = retorno EXCEDENTE (sobre o CDI) anualizado / volatilidade anual.
    excedente_anual = excedente.mean() * 12
    sharpe = excedente_anual / vol_anual if vol_anual > 0 else float("nan")

    dd_maximo = serie["drawdown"].min()
    pct_meses_positivos = float((r > 0).mean())

    return {
        "meses": int(n),
        "retorno_acumulado": float(ret_total),
        "retorno_anualizado": float(ret_anual),
        "cdi_acumulado": float(cdi_total),
        "cdi_anualizado": float(cdi_anual),
        "alpha_acumulado": float(alpha_total),
        "alpha_anualizado": float(alpha_anual),
        "volatilidade_anualizada": float(vol_anual),
        "sharpe": float(sharpe),
        "drawdown_maximo": float(dd_maximo),
        "pct_meses_positivos": pct_meses_positivos,
    }


# ---------------------------------------------------------------------------
# Conveniencia: baixar os dados e rodar de uma vez (usado pelo dashboard/main)
# ---------------------------------------------------------------------------
def executar(
    mes_inicio: str,
    mes_fim: str,
    lookback: int = config.LOOKBACK_PADRAO,
    n_acoes: int = config.N_ACOES_PADRAO,
    long_short: bool = config.LONG_SHORT_PADRAO,
    custo_bps: float = config.CUSTO_BPS_PADRAO,
) -> Resultado:
    """Funcao de alto nivel: le a composicao, baixa precos e CDI e roda o
    backtest. Datas no formato 'AAAA-MM'.

    Baixa um historico EXTRA antes de `mes_inicio` (lookback + folga) para que o
    momentum do primeiro mes ja tenha memoria suficiente."""
    composicao = dados.carregar_composicao_mensal()

    # Janela de download: comeca alguns meses antes para alimentar o lookback.
    ini_ts = pd.Timestamp(mes_inicio + "-01")
    fim_ts = pd.Timestamp(mes_fim + "-01") + pd.offsets.MonthEnd(1)
    ini_buffer = (ini_ts - pd.DateOffset(months=lookback + 3)).strftime("%Y-%m-%d")
    fim_str = fim_ts.strftime("%Y-%m-%d")

    # Tickers necessarios = todos os que aparecem na composicao na janela usada.
    meses_janela = pd.period_range(ini_buffer, fim_str, freq="M").astype(str)
    na_janela = composicao[composicao["mes"].isin(meses_janela)]
    tickers = sorted(na_janela["ticker"].unique().tolist())
    if not tickers:
        raise RuntimeError(
            "A composicao nao cobre o periodo pedido. Reconstrua o historico "
            "para esse intervalo (veja construir_composicao.py)."
        )

    precos = dados.baixar_precos(tickers, ini_buffer, fim_str)
    cdi = dados.baixar_cdi(ini_buffer, fim_str)

    return rodar_backtest(
        precos_diarios=precos,
        composicao=composicao,
        fator_cdi_diario=cdi,
        lookback=lookback,
        n_acoes=n_acoes,
        long_short=long_short,
        custo_bps=custo_bps,
        mes_inicio=mes_inicio,
        mes_fim=mes_fim,
    )


def imprimir_metricas(res: Resultado) -> None:
    """Mostra as metricas no terminal de um jeito legivel (formato %)."""
    m = res.metricas
    p = res.parametros
    print("=" * 56)
    print("RESULTADO DO BACKTEST DE MOMENTUM")
    print("=" * 56)
    print(f"Parametros: lookback={p['lookback']}  n_acoes={p['n_acoes']}  "
          f"long_short={p['long_short']}  custo={p['custo_bps']} bps")
    print(f"Periodo operado: {res.serie.index.min():%Y-%m} a {res.serie.index.max():%Y-%m} "
          f"({m['meses']} meses)")
    print("-" * 56)
    print(f"Retorno acumulado.............: {m['retorno_acumulado']:+.2%}")
    print(f"Retorno anualizado............: {m['retorno_anualizado']:+.2%}")
    print(f"CDI acumulado (regua).........: {m['cdi_acumulado']:+.2%}")
    print(f"ALPHA acumulado (sobre o CDI).: {m['alpha_acumulado']:+.2%}")
    print(f"ALPHA anualizado..............: {m['alpha_anualizado']:+.2%}")
    print(f"Volatilidade anualizada.......: {m['volatilidade_anualizada']:.2%}")
    print(f"Indice de Sharpe (vs CDI).....: {m['sharpe']:.2f}")
    print(f"Drawdown maximo...............: {m['drawdown_maximo']:.2%}")
    print(f"% de meses positivos..........: {m['pct_meses_positivos']:.1%}")
    print("=" * 56)
