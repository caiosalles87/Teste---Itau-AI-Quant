# Backtest de Momentum — Bolsa Brasileira (long-short, régua = CDI)

Backtest **modular** de uma estratégia de **momentum long-short** no Ibovespa,
rebalanceada todo mês. A régua de sucesso é o **ALPHA**: o retorno **acima do
CDI** (o Ibovespa **não** é usado como comparação).

> ⚠️ **Aviso importante.** Isto é um **estudo histórico, não recomendação de
> investimento**. Resultados passados não garantem resultados futuros. Cuide dos
> **vieses**: look-ahead (usar dado do futuro sem querer), sobrevivência (usar a
> lista de hoje para o passado), dados incompletos e custos. Veja a seção
> "Honestidade e limitações" abaixo.

---

## A estratégia em uma frase

Todo fim de mês, mede-se o **momentum** de cada ação (retorno acumulado dos
últimos 12 meses); **compra-se** (long) as 10 de maior momentum e **vende-se**
(short) as 10 de menor momentum, com peso igual em cada perna. Como a venda
financia a compra, o caixa fica **rendendo CDI**, então:

```
retorno do mês = CDI + (retorno da perna comprada − retorno da perna vendida) − custo
```

No modo "somente comprado" (long-short desligado): `retorno do mês = retorno long − custo`.

---

## Como rodar

A partir da **raiz do repositório** (a `.venv` fica lá):

```bash
# 1) ativar o ambiente virtual
source .venv/bin/activate            # Linux/Mac
# .venv\Scripts\activate             # Windows (PowerShell)

# 2) instalar as dependências (se ainda não instalou)
pip install -r backtest_momentum/requirements.txt

# 3) entrar na pasta do projeto
cd backtest_momentum

# 4) reconstruir a composição histórica do Ibovespa (passo OBRIGATÓRIO)
python construir_composicao.py --ajuda          # leia as opções
python construir_composicao.py --fonte b3-atual # ou --fonte arquivos

# 5a) rodar o backtest padrão pela linha de comando
python main.py 2016-01 2023-12

# 5b) OU abrir o painel interativo no navegador
streamlit run dashboard.py

# 5c) OU comparar VÁRIAS configurações de uma vez (grade de experimentos)
streamlit run dashboard_experimentos.py
```

> 🌐 É preciso **acesso à internet** liberado para o **Yahoo Finance** (preços,
> via `yfinance`) e para a **API do Banco Central** (CDI). Em ambientes com
> rede restrita, esses hosts precisam estar no allowlist; senão a coleta falha
> e o programa **para com erro claro** (de propósito).

Para validar a lógica **sem internet** (dados sintéticos, só para teste):

```bash
python teste_sintetico.py
```

---

## Os arquivos (1 frase cada)

| Arquivo | O que faz |
|---|---|
| `config.py` | Guarda caminhos de pastas e os parâmetros padrão num lugar só. |
| `dados.py` | Baixa e faz cache de preços (yfinance), CDI (Banco Central) e lê a composição mensal do Ibovespa; converte tickers para `.SA` e calcula preços/retornos mensais. |
| `estrategia.py` | Calcula o sinal de momentum e monta a carteira (top N comprados / bottom N vendidos). |
| `backtest.py` | Roda a simulação mês a mês (sem olhar o futuro), aplica custos e calcula as métricas, devolvendo as curvas de capital e do CDI. |
| `graficos.py` | Gera os 5 PNGs em `saidas/` (capital vs CDI, **alpha acumulado**, drawdown, mapa de calor mensal e carteira do último rebalance). |
| `dashboard.py` | Painel Streamlit para ajustar parâmetros e ver métricas e gráficos na hora, com o **alpha acumulado** em destaque. |
| `dashboard_experimentos.py` | Painel Streamlit que roda uma **grade de configurações** (lookbacks × n_ações × long-short × custos × período) e compara tudo lado a lado: tabela ordenável, dispersão Sharpe×drawdown, heatmap de Sharpe, top-3 vs CDI, efeito dos custos, detalhe por config e **alertas automáticos de vieses**; salva `experimentos.csv` e `experimentos.md`. |
| `teste_experimentos.py` | Valida a lógica do dashboard de experimentos sem internet (dados sintéticos). |
| `construir_composicao.py` | Reconstrói a composição histórica **mensal** do Ibovespa e salva em `data/ibov_composicao_mensal.csv`. |
| `main.py` | Roda o backtest padrão pela linha de comando e gera os gráficos. |
| `teste_sintetico.py` | Prova que a lógica roda de ponta a ponta usando dados **falsos** (sem internet). |

---

## Fontes dos dados

- **Preços diários ajustados:** Yahoo Finance via `yfinance`
  (`yf.download(..., auto_adjust=True)`, coluna `Close` já ajustada por
  dividendos e desdobramentos).
- **CDI diário:** Banco Central do Brasil, sistema **SGS, série 12** (CDI ao dia,
  em % ao dia, publicada por dia útil), acumulado por capitalização composta.
  Endpoint público: `https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados`.
- **Composição histórica do Ibovespa:** **B3** — carteira teórica do Ibovespa.
  A B3 publica a carteira **vigente** por **quadrimestre** (jan–abr, mai–ago,
  set–dez). Para o histórico completo, baixe da B3 os arquivos por quadrimestre
  e reconstrua com `construir_composicao.py --fonte arquivos` (cada arquivo é
  expandido nos seus 4 meses). A coluna `fonte` do CSV registra a origem de cada
  linha. **Não** se usa a lista atual do índice para o passado.
- **`^BVSP` (Ibovespa):** pode ser baixado apenas como **contexto de mercado** —
  não entra na régua de comparação.

---

## Honestidade e limitações (leia!)

- **Sem dados, sem chute.** Se a composição mensal ou o CDI faltarem ou a coleta
  falhar, o programa **para com erro claro**. Nunca inventamos números nem caímos
  para a lista atual do índice (isso criaria **viés de sobrevivência**).
- **Look-ahead.** Em cada rebalance usamos apenas informação disponível **até**
  aquela data: o sinal de momentum no mês *t* usa preços só até *t*, e o retorno
  é realizado no mês *t+1*.
- **Simplificações declaradas:**
  - O custo de **aluguel** das ações da perna *short* (% a.a.) **não** está
    modelado.
  - As **garantias/margem** exigidas para operar vendido **não** estão modeladas.
  - O parâmetro de **custo por rebalance** (em pontos-base; 1 bp = 0,01%) começa
    em **0** e é proporcional ao "giro" (mudança de pesos) da carteira.
- **Dados incompletos.** Ações sem histórico suficiente para o lookback são
  descartadas no mês; valores faltantes são tratados, mas reduzem o universo.

---

## Métricas calculadas

Retorno acumulado, retorno anualizado, **alpha anualizado sobre o CDI**,
volatilidade anualizada, **índice de Sharpe** (retorno excedente sobre o CDI ÷
volatilidade), drawdown máximo e percentual de meses positivos.
