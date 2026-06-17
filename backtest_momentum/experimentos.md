# Resumo dos experimentos de momentum (B3)

- Periodo testado: **2024-06 a 2026-06**
- Configuracoes rodadas: **36**
- Regua de comparacao: **CDI** (o Ibovespa nao e usado).

## Melhor configuracao (por alpha anualizado)
- **L3_N20_LS_0bps** — alpha anualizado +12.30%, Sharpe 0.87, drawdown -7.2%, 24 meses.

## Pior configuracao (por alpha anualizado)
- **L3_N5_LS_25bps** — alpha anualizado -11.69%, Sharpe -0.36.

## Efeito do custo de transacao
- 0 bps: alpha anualizado medio +7.87%  (SEM custo)
- 10 bps: alpha anualizado medio +6.13%
- 25 bps: alpha anualizado medio +3.58%

## Alertas de vieses (leia com atencao)
- **Look-ahead**: cada experimento usa so dados ate cada rebalance.
- **Sobrevivencia**: usamos a composicao mensal REAL do Ibovespa; se ela faltar, o painel para com erro (nao usa a lista de hoje).
- Ha configuracoes com **custo zero** (otimistas).
- Ha configuracoes com **periodo curto** (< 36 meses).

> Estudo historico, nao recomendacao de investimento. Custos de aluguel do short e garantias de margem NAO estao modelados.
