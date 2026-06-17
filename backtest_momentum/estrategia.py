"""
estrategia.py
=============
A "inteligencia" da estrategia: como medir o MOMENTUM e como montar a carteira.

Momentum, em uma frase: acoes que subiram nos ultimos meses tendem a continuar
subindo no curto prazo, e as que cairam tendem a continuar fracas. Entao:
  - COMPRAMOS (long) as de MAIOR momentum;
  - VENDEMOS (short) as de MENOR momentum.

Aqui ha apenas CALCULO puro — nada de baixar dados nem simular o tempo. Isso
deixa a estrategia facil de testar e de ajustar. Os parametros ajustaveis sao:
  - lookback  : quantos meses de "memoria" o sinal usa (padrao 12);
  - n_acoes   : quantas acoes em cada perna (padrao 10);
  - long_short: True para comprar E vender; False para somente comprar.
"""

from __future__ import annotations

import pandas as pd


def calcular_momentum(precos_mensais: pd.DataFrame, lookback: int = 12) -> pd.DataFrame:
    """Para cada mes e cada acao, calcula o retorno acumulado dos ultimos
    `lookback` meses: preco_de_hoje / preco_de_ha_lookback_meses - 1.

    O resultado e um DataFrame com o mesmo formato dos precos (linhas = meses,
    colunas = acoes), onde cada celula e o "sinal" de momentum daquele mes.

    Importante: o sinal no mes t usa SO precos ate t. Nada do futuro entra."""
    if lookback < 1:
        raise ValueError("lookback precisa ser >= 1 mes.")
    return precos_mensais / precos_mensais.shift(lookback) - 1.0


def montar_carteira(
    sinal_do_mes: pd.Series,
    universo_valido: list[str],
    n_acoes: int = 10,
    long_short: bool = True,
) -> dict[str, float]:
    """Monta a carteira de UM mes a partir do sinal de momentum daquele mes.

    Passos:
      1) considera apenas as acoes do `universo_valido` (as que estavam no
         Ibovespa naquele mes) e que tenham sinal valido (sem NaN);
      2) ordena pelo momentum;
      3) COMPRA (peso positivo) as `n_acoes` de maior momentum;
      4) se long_short=True, VENDE (peso negativo) as `n_acoes` de menor momentum;
      5) peso igual dentro de cada perna.

    Devolve um dicionario {ticker: peso}. Pesos somam +1 na perna comprada e
    -1 na perna vendida (cada acao long pesa +1/n; cada short pesa -1/n)."""
    # Mantem so o universo valido e descarta sinais ausentes (acao sem historico).
    validos = [t for t in universo_valido if t in sinal_do_mes.index]
    sinal = sinal_do_mes.loc[validos].dropna()

    # Sem acoes suficientes para formar pelo menos a perna comprada -> sem carteira.
    if len(sinal) < n_acoes:
        return {}

    ordenado = sinal.sort_values(ascending=False)
    carteira: dict[str, float] = {}

    # Perna COMPRADA: as n de maior momentum, cada uma com peso +1/n.
    comprados = ordenado.head(n_acoes).index
    for t in comprados:
        carteira[t] = 1.0 / n_acoes

    # Perna VENDIDA: as n de menor momentum, cada uma com peso -1/n.
    if long_short:
        # Garante que long e short nao se sobreponham (precisa de 2*n acoes).
        if len(sinal) < 2 * n_acoes:
            return {}
        vendidos = ordenado.tail(n_acoes).index
        for t in vendidos:
            carteira[t] = -1.0 / n_acoes

    return carteira
