# Backtest de Momentum — Bolsa Brasileira (long-short, régua = CDI)

Backtest **modular** de uma estratégia de **momentum long-short** no Ibovespa,
rebalanceada todo mês. A régua de sucesso é o **ALPHA**: o retorno **acima do
CDI** (o Ibovespa **não** é usado como comparação).

> ⚠️ **Aviso.** Isto é um **estudo histórico, não recomendação de investimento**.
> Resultados passados não garantem resultados futuros. Cuide dos **vieses**:
> look-ahead, sobrevivência, dados incompletos e custos (veja abaixo).

---

## A estratégia em uma frase

Todo fim de mês, mede-se o **momentum** de cada ação (retorno acumulado dos
últimos 12 meses); **compra-se** (long) as 10 de maior momentum e **vende-se**
(short) as 10 de menor momentum, com peso igual em cada perna. Como a venda
financia a compra, o caixa fica **rendendo CDI**:

```
retorno do mês = CDI + (retorno da perna comprada − retorno da perna vendida) − custo
```

---

## Como rodar (Windows / PowerShell)

```powershell
# 1) criar e ativar o ambiente virtual
py -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1

# 2) instalar as dependências
pip install -r requirements.txt

# 3) reconstruir a composição do Ibovespa (passo OBRIGATÓRIO)
python construir_composicao.py --ajuda            # leia as opções
python construir_composicao.py --fonte b3-atual   # quadrimestre vigente

# 4a) backtest padrão pela linha de comando
python main.py 2024-06 2026-06

# 4b) OU painel de UM backtest
streamlit run dashboard.py

# 4c) OU comparar VÁRIAS configurações (grade de experimentos)
streamlit run dashboard_experimentos.py
```

No Linux/Mac troque `py` por `python3` e a ativação por `source .venv/bin/activate`.

> 🌐 É preciso **internet** liberada para o **Yahoo Finance** (preços, via
> `yfinance`) e para a **API do Banco Central** (CDI). Se a coleta falhar, o
> programa **para com erro claro** — de propósito, para não inventar dados.

### Modo de teste (período longo sem o histórico real)

A B3 só publica a carteira **vigente**. Para experimentar o painel em vários
anos antes de ter o histórico real, dá para **repetir a carteira atual** no
período:

```powershell
python construir_composicao.py --fonte b3-atual --inicio 2024-06 --fim 2026-06
```

⚠️ Isso tem **viés de sobrevivência** (usa a lista de hoje para o passado): os
números ficam otimistas e **não valem como conclusão real**. Para um estudo de
verdade, use `--fonte arquivos` com as carteiras quadrimestrais da B3.

---

## Os arquivos (1 frase cada)

| Arquivo | O que faz |
|---|---|
| `config.py` | Caminhos de pastas e parâmetros padrão num lugar só. |
| `dados.py` | Baixa/cacheia preços (yfinance) e CDI (Banco Central), lê a composição mensal, converte tickers para `.SA` e calcula preços/retornos mensais. |
| `estrategia.py` | Calcula o sinal de momentum e monta a carteira (top N comprados / bottom N vendidos). |
| `backtest.py` | Roda a simulação mês a mês (sem look-ahead), aplica custos e calcula as métricas, devolvendo as curvas da estratégia e do CDI. |
| `graficos.py` | Gera 5 PNGs: capital vs CDI, **alpha acumulado**, drawdown, mapa de calor mensal e carteira do último rebalance. |
| `dashboard.py` | Painel Streamlit de um backtest, com o **alpha acumulado** em destaque. |
| `dashboard_experimentos.py` | Painel Streamlit que roda uma **grade de configurações** e compara tudo: tabela ordenável, gráficos e **alertas automáticos de vieses**. |
| `construir_composicao.py` | Reconstrói a composição **mensal** do Ibovespa (B3 vigente, arquivos por quadrimestre, ou modo de teste). |
| `main.py` | Roda o backtest padrão pela linha de comando. |
| `teste_sintetico.py` / `teste_experimentos.py` | Validam a lógica sem internet (dados sintéticos). |

---

## Fontes dos dados

- **Preços diários ajustados:** Yahoo Finance via `yfinance`
  (`auto_adjust=True`, coluna `Close`).
- **CDI diário:** Banco Central, **SGS série 12** (CDI ao dia), acumulado por
  capitalização composta. Endpoint: `https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados`.
- **Composição do Ibovespa:** **B3** — carteira teórica (publicada por
  quadrimestre). A coluna `fonte` do CSV registra a origem de cada linha.

---

## Métricas

Retorno acumulado, retorno anualizado, **alpha anualizado sobre o CDI**,
volatilidade anualizada, **Sharpe** (excedente sobre o CDI ÷ volatilidade),
drawdown máximo e percentual de meses positivos.

---

## Honestidade e limitações

- **Sem dados, sem chute:** se a composição ou o CDI faltarem, o programa para
  com erro claro — nunca usamos a lista atual do índice para o passado.
- **Look-ahead:** o sinal no mês *t* usa preços só até *t*; o retorno é
  realizado em *t+1*.
- **Simplificações:** o custo de **aluguel** das ações vendidas (short) e as
  **garantias/margem** **não** estão modelados. O custo por rebalance (em
  pontos-base) começa em 0.
