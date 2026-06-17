"""
main.py
=======
Roda o BACKTEST PADRAO pela linha de comando (lookback=12, 10 acoes por perna,
long-short ligado, custo 0) e gera os graficos.

Precisa de internet liberada para o Yahoo (yfinance) e para a API do Banco
Central, alem do arquivo data/ibov_composicao_mensal.csv ja reconstruido
(veja construir_composicao.py).

Uso:
    python main.py                      # periodo padrao
    python main.py 2016-01 2023-12      # define inicio e fim (AAAA-MM)
"""

from __future__ import annotations

import sys

import backtest
import config
import graficos


def main(argv: list[str]) -> int:
    mes_inicio = argv[1] if len(argv) > 1 else "2016-01"
    mes_fim = argv[2] if len(argv) > 2 else "2023-12"

    print(f">>> Rodando backtest padrao de {mes_inicio} a {mes_fim} ...")
    res = backtest.executar(
        mes_inicio=mes_inicio,
        mes_fim=mes_fim,
        lookback=config.LOOKBACK_PADRAO,
        n_acoes=config.N_ACOES_PADRAO,
        long_short=config.LONG_SHORT_PADRAO,
        custo_bps=config.CUSTO_BPS_PADRAO,
    )

    backtest.imprimir_metricas(res)

    print("\n>>> Gerando graficos em saidas/ ...")
    for caminho in graficos.gerar_todos(res):
        print("   -", caminho)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
