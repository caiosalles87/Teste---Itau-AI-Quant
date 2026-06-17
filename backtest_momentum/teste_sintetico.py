"""
teste_sintetico.py
==================
Teste de fumaca ("smoke test") que prova que a LOGICA do projeto funciona, SEM
internet. Geramos dados FALSOS (precos, CDI e composicao inventados so para
teste) e rodamos a estrategia + backtest + graficos de ponta a ponta.

ATENCAO: os numeros aqui NAO sao do mercado real. Servem apenas para validar o
codigo (estrategia, contas e graficos). Para resultados reais, use o main.py /
dashboard com os dados de verdade (yfinance + Banco Central + composicao da B3).

Rode com:  python teste_sintetico.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import backtest
import graficos


def gerar_dados_falsos(n_acoes: int = 30, anos: int = 8, semente: int = 42):
    """Cria precos diarios, CDI diario e composicao mensal totalmente sinteticos."""
    rng = np.random.default_rng(semente)

    # Dias uteis ao longo de 'anos' anos.
    dias = pd.bdate_range("2014-01-01", periods=anos * 252)
    tickers = [f"ACAO{i:02d}" for i in range(n_acoes)]

    # Cada acao tem um "drift" (tendencia) proprio que MUDA devagar -> cria
    # momentum persistente, que e o efeito que a estrategia tenta capturar.
    base = rng.normal(0.0003, 0.0012, size=n_acoes)
    retornos = np.zeros((len(dias), n_acoes))
    drift = base.copy()
    for d in range(len(dias)):
        # o drift "passeia" lentamente: tendencias duram alguns meses
        drift = 0.995 * drift + 0.005 * rng.normal(0.0003, 0.0012, size=n_acoes)
        vol = 0.018
        retornos[d] = drift + vol * rng.normal(0, 1, size=n_acoes)
    precos = pd.DataFrame(100 * np.exp(np.cumsum(retornos, axis=0)),
                          index=dias, columns=tickers)

    # CDI diario sintetico: ~6,5% ao ano -> fator diario constante.
    fator_dia = (1.065) ** (1 / 252)
    cdi = pd.Series(fator_dia, index=dias, name="fator")

    # Composicao: todas as acoes presentes em todos os meses do periodo.
    meses = pd.period_range(dias.min(), dias.max(), freq="M").astype(str)
    linhas = [{"mes": m, "ticker": t, "nome": f"Empresa {t}", "peso": "",
               "fonte": "SINTETICO (teste)"} for m in meses for t in tickers]
    composicao = pd.DataFrame(linhas)

    return precos, cdi, composicao


def main() -> int:
    print(">>> Gerando dados SINTETICOS (nao sao do mercado real)...")
    precos, cdi, composicao = gerar_dados_falsos()

    print(">>> Rodando backtest com os dados falsos (lookback=12, n=10, long-short)...")
    res = backtest.rodar_backtest(
        precos_diarios=precos,
        composicao=composicao,
        fator_cdi_diario=cdi,
        lookback=12,
        n_acoes=10,
        long_short=True,
        custo_bps=0.0,
    )

    backtest.imprimir_metricas(res)

    print("\n>>> Gerando graficos de teste em saidas/ ...")
    for caminho in graficos.gerar_todos(res):
        print("   -", caminho)

    print("\nOK: a logica roda de ponta a ponta. (Numeros acima sao SINTETICOS.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
