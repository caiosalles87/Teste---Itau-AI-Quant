"""
config.py
=========
Configuracoes centrais do projeto (caminhos de pastas e valores padrao).

A ideia de ter um arquivo so para isso e simples: se um dia voce quiser mudar
onde os dados sao salvos ou trocar o valor padrao de algum parametro, voce mexe
em UM lugar so, e o projeto inteiro acompanha.
"""

from pathlib import Path

# Pasta raiz do projeto = pasta onde este arquivo esta.
RAIZ = Path(__file__).resolve().parent

# Pasta onde guardamos dados (cache de precos, CDI e composicao do Ibovespa).
PASTA_DADOS = RAIZ / "data"

# Dentro de data/, uma subpasta para os arquivos-fonte da composicao (1 por
# quadrimestre) que o usuario eventualmente baixe da B3 para reconstruir o
# historico completo sem vies de sobrevivencia.
PASTA_FONTE_COMPOSICAO = PASTA_DADOS / "composicao_fonte"

# Pasta onde salvamos as imagens (graficos) geradas pelo backtest.
PASTA_SAIDAS = RAIZ / "saidas"

# Caminhos de arquivos de cache e da composicao mensal.
ARQ_CACHE_PRECOS = PASTA_DADOS / "cache_precos.parquet"
ARQ_CACHE_CDI = PASTA_DADOS / "cache_cdi.csv"
ARQ_COMPOSICAO_MENSAL = PASTA_DADOS / "ibov_composicao_mensal.csv"

# --- Parametros PADRAO da estrategia (podem ser mudados no dashboard) ---
LOOKBACK_PADRAO = 12      # meses de "memoria" do momentum
N_ACOES_PADRAO = 10       # quantas acoes em cada perna (long e short)
LONG_SHORT_PADRAO = True  # True = long-short; False = somente comprado (long)
CUSTO_BPS_PADRAO = 0.0    # custo por rebalance em pontos-base (1 bp = 0,01%)

# Serie do CDI no sistema SGS do Banco Central (serie 12 = CDI ao dia, % a.d.).
SGS_SERIE_CDI = 12


def garantir_pastas() -> None:
    """Cria as pastas de dados e de saidas caso ainda nao existam."""
    for pasta in (PASTA_DADOS, PASTA_FONTE_COMPOSICAO, PASTA_SAIDAS):
        pasta.mkdir(parents=True, exist_ok=True)
