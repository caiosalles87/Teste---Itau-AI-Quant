"""
teste_experimentos.py
=====================
Valida a LOGICA do dashboard de experimentos SEM internet: gera dados falsos,
roda algumas configuracoes pela funcao real do backtest e exercita as funcoes de
apoio do painel (linha_tabela, gerar_alertas, montar_markdown, salvar_arquivos).

ATENCAO: numeros sinteticos, so para testar o codigo. Rode com:
    python teste_experimentos.py
"""

from __future__ import annotations

import pandas as pd

import backtest
import dashboard_experimentos as dx
from teste_sintetico import gerar_dados_falsos


def main() -> int:
    print(">>> Gerando dados SINTETICOS e rodando uma mini-grade...")
    precos, cdi, comp = gerar_dados_falsos()

    grade = [
        (3, 5, True, 0.0),
        (6, 10, True, 25.0),
        (12, 10, True, 0.0),
        (12, 20, False, 10.0),
    ]
    linhas = []
    resultados = {}
    for lb, n, ls, cb in grade:
        res = backtest.rodar_backtest(precos, comp, cdi, lookback=lb, n_acoes=n,
                                      long_short=ls, custo_bps=cb)
        lab = dx.label_config(lb, n, ls, cb)
        linhas.append(dx.linha_tabela(lab, res.parametros, res.metricas))
        resultados[lab] = {"parametros": res.parametros, "metricas": res.metricas,
                           "serie": res.serie}

    tabela = pd.DataFrame(linhas).sort_values("alpha_anualizado", ascending=False)
    print("\nTabela de experimentos (sintetica):")
    print(tabela[["config", "alpha_anualizado", "sharpe", "drawdown_max",
                  "turnover_medio", "meses"]].to_string(index=False))

    # Verifica colunas exigidas pela tabela do dashboard.
    obrig = {"config", "ret_anualizado", "alpha_anualizado", "ret_acumulado",
             "volatilidade", "sharpe", "drawdown_max", "meses_positivos",
             "turnover_medio", "custo_total", "meses"}
    assert obrig.issubset(tabela.columns), "Faltam colunas na tabela!"

    # Alertas da melhor config.
    melhor = tabela.iloc[0]["config"]
    pay = resultados[melhor]
    alertas = dx.gerar_alertas(pay["parametros"], pay["metricas"], pay["serie"])
    print(f"\nAlertas para {melhor}: {len(alertas)}")
    for nivel, txt in alertas:
        print(f"  [{nivel}] {txt}")

    # Resumo em markdown + salvar arquivos (exercita o caminho real).
    md = dx.montar_markdown(tabela, ("2014-01", "2021-12"))
    assert "Resumo dos experimentos" in md
    dx.salvar_arquivos(tabela, ("2014-01", "2021-12"))
    print("\nArquivos gerados: experimentos.csv e experimentos.md (sinteticos).")
    print("OK: logica do dashboard de experimentos validada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
