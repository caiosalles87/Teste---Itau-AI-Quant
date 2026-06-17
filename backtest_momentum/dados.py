"""
dados.py
========
Camada de DADOS do projeto. Tudo que e "buscar e organizar numeros" mora aqui:

  1) Precos diarios AJUSTADOS das acoes (via yfinance);
  2) CDI diario (via API publica do Banco Central - sistema SGS, serie 12);
  3) Composicao historica MENSAL do Ibovespa (lida de um CSV que voce reconstroi
     com o script construir_composicao.py).

Tambem oferece funcoes auxiliares: converter ticker da B3 para o padrao do
yfinance (PETR4 -> PETR4.SA), transformar precos diarios em mensais, calcular
retornos mensais e descobrir quais acoes faziam parte do Ibovespa em cada mes.

REGRA DE OURO (honestidade): se um dado ESSENCIAL faltar (composicao mensal ou
CDI), as funcoes PARAM com um erro claro. Nunca inventamos numeros nem caimos
para "a lista atual do indice", porque isso criaria vies de sobrevivencia.
"""

from __future__ import annotations

import time
from io import StringIO

import pandas as pd
import requests

import config


# ---------------------------------------------------------------------------
# 1) Conversao de tickers: padrao B3  <->  padrao yfinance
# ---------------------------------------------------------------------------
def para_yf(ticker_b3: str) -> str:
    """Converte um ticker da B3 (ex.: 'PETR4') para o padrao do yfinance
    ('PETR4.SA'). Se ja vier com '.SA', devolve como esta."""
    t = ticker_b3.strip().upper()
    return t if t.endswith(".SA") else t + ".SA"


def de_yf(ticker_yf: str) -> str:
    """Caminho inverso: 'PETR4.SA' -> 'PETR4'."""
    return ticker_yf.strip().upper().removesuffix(".SA")


# ---------------------------------------------------------------------------
# 2) Composicao historica mensal do Ibovespa
# ---------------------------------------------------------------------------
def carregar_composicao_mensal() -> pd.DataFrame:
    """Le o arquivo data/ibov_composicao_mensal.csv com a composicao do
    Ibovespa MES A MES.

    Colunas esperadas: mes, ticker, nome, peso (opcional), fonte.
      - 'mes' no formato 'AAAA-MM' (ex.: '2020-01');
      - 'ticker' no padrao da B3 (ex.: 'PETR4').

    Se o arquivo nao existir, PARA com um erro explicando como gera-lo. Isso e
    proposital: rodar o backtest sem a composicao real levaria a vies de
    sobrevivencia (usar a lista de hoje para o passado)."""
    arq = config.ARQ_COMPOSICAO_MENSAL
    if not arq.exists():
        raise FileNotFoundError(
            "Nao encontrei a composicao historica do Ibovespa em:\n"
            f"  {arq}\n\n"
            "Esse arquivo e OBRIGATORIO e precisa ser reconstruido a partir de\n"
            "fonte publica (a B3 so divulga a carteira vigente, por quadrimestre).\n"
            "Gere-o com:\n"
            "  python construir_composicao.py --ajuda\n\n"
            "NAO usamos a lista atual do indice como substituto: isso criaria\n"
            "vies de sobrevivencia e contaminaria todo o backtest."
        )

    comp = pd.read_csv(arq, dtype={"mes": str, "ticker": str})
    obrigatorias = {"mes", "ticker"}
    faltando = obrigatorias - set(comp.columns)
    if faltando:
        raise ValueError(
            f"O arquivo {arq.name} esta sem as colunas obrigatorias: {faltando}. "
            "Esperado pelo menos: mes, ticker, nome, peso (opcional), fonte."
        )

    comp["mes"] = comp["mes"].str.strip()
    comp["ticker"] = comp["ticker"].str.strip().str.upper()
    return comp


def universo_no_mes(composicao: pd.DataFrame, mes: str) -> list[str]:
    """Devolve a lista de tickers (padrao B3) que faziam parte do Ibovespa no
    mes informado (ex.: '2020-01'). Usa SOMENTE a informacao daquele mes —
    nada do futuro."""
    do_mes = composicao.loc[composicao["mes"] == mes, "ticker"]
    return sorted(do_mes.unique().tolist())


# ---------------------------------------------------------------------------
# 3) Precos diarios ajustados (yfinance) com cache local
# ---------------------------------------------------------------------------
def baixar_precos(
    tickers_b3: list[str],
    inicio: str,
    fim: str,
    usar_cache: bool = True,
) -> pd.DataFrame:
    """Baixa os precos diarios AJUSTADOS (coluna Close com auto_adjust=True) das
    acoes informadas, no intervalo [inicio, fim].

    - As colunas do DataFrame de saida usam o ticker da B3 (ex.: 'PETR4').
    - Trata o caso de MultiIndex que o yfinance devolve ao baixar varios tickers.
    - Guarda um cache em data/cache_precos.parquet para nao rebaixar a cada run.

    Datas no formato 'AAAA-MM-DD'."""
    config.garantir_pastas()
    tickers_b3 = sorted({t.strip().upper() for t in tickers_b3})

    # ---- 1) Tenta aproveitar o cache ----
    cache = None
    if usar_cache and config.ARQ_CACHE_PRECOS.exists():
        cache = pd.read_parquet(config.ARQ_CACHE_PRECOS)
        tem_todos = set(tickers_b3).issubset(cache.columns)
        cobre_periodo = (
            cache.index.min() <= pd.Timestamp(inicio)
            and cache.index.max() >= pd.Timestamp(fim)
        )
        if tem_todos and cobre_periodo:
            recorte = cache.loc[inicio:fim, tickers_b3]
            return recorte.dropna(how="all")

    # ---- 2) Baixa do yfinance (import tardio para falhar so se for usar) ----
    import yfinance as yf

    tickers_yf = [para_yf(t) for t in tickers_b3]
    brutos = yf.download(
        tickers_yf,
        start=inicio,
        end=fim,
        auto_adjust=True,   # Close ja vem ajustado por dividendos e desdobramentos
        progress=False,
        group_by="column",
        threads=True,
    )

    if brutos is None or len(brutos) == 0:
        raise RuntimeError(
            "O yfinance nao retornou nenhum dado de precos. Possiveis causas:\n"
            " - sem acesso a internet / host do Yahoo bloqueado;\n"
            " - tickers invalidos;\n"
            " - intervalo de datas vazio.\n"
            "Verifique a conexao e tente de novo (NAO inventamos precos)."
        )

    # O yfinance devolve MultiIndex (campo, ticker) quando ha varios tickers.
    if isinstance(brutos.columns, pd.MultiIndex):
        close = brutos["Close"].copy()
    else:
        # Caso de 1 ticker so: as colunas sao os campos (Open, Close, ...).
        close = brutos[["Close"]].copy()
        close.columns = [tickers_yf[0]]

    # Renomeia as colunas de volta para o padrao da B3 (tira o '.SA').
    close.columns = [de_yf(c) for c in close.columns]
    close = close.reindex(columns=tickers_b3)
    close.index = pd.to_datetime(close.index)
    close = close.sort_index()

    # ---- 3) Atualiza o cache (combina com o que ja existia) ----
    if cache is not None:
        combinado = close.combine_first(cache)
    else:
        combinado = close
    combinado = combinado.sort_index()
    combinado.to_parquet(config.ARQ_CACHE_PRECOS)

    return close.loc[inicio:fim].dropna(how="all")


def precos_mensais(precos_diarios: pd.DataFrame) -> pd.DataFrame:
    """Reduz os precos diarios para um valor por mes: o ULTIMO preco de cada mes
    (fim de mes). E sobre esses precos mensais que medimos o momentum."""
    mensais = precos_diarios.resample("ME").last()
    return mensais


def retornos_mensais(precos_mensais_df: pd.DataFrame) -> pd.DataFrame:
    """Retorno simples de cada acao mes a mes: preco_atual / preco_anterior - 1."""
    return precos_mensais_df.pct_change()


# ---------------------------------------------------------------------------
# 4) CDI diario (Banco Central, SGS serie 12) com cache local
# ---------------------------------------------------------------------------
def _baixar_cdi_bruto(inicio: str, fim: str, tentativas: int = 4) -> pd.DataFrame:
    """Baixa o CDI diario cru da API do Banco Central (serie 12 = CDI ao dia,
    em % AO DIA, publicada em dias uteis). Faz algumas tentativas com espera
    crescente caso a rede falhe."""
    di = pd.Timestamp(inicio).strftime("%d/%m/%Y")
    df_ = pd.Timestamp(fim).strftime("%d/%m/%Y")
    url = (
        f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{config.SGS_SERIE_CDI}/dados"
        f"?formato=json&dataInicial={di}&dataFinal={df_}"
    )

    erro = None
    espera = 2
    for _ in range(tentativas):
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            dados = pd.read_json(StringIO(resp.text))
            return dados
        except Exception as e:  # noqa: BLE001 - queremos relatar qualquer falha
            erro = e
            time.sleep(espera)
            espera *= 2  # backoff exponencial: 2s, 4s, 8s, 16s

    raise RuntimeError(
        "Falha ao baixar o CDI da API do Banco Central (serie 12).\n"
        f"URL: {url}\n"
        f"Ultimo erro: {erro}\n\n"
        "O CDI e ESSENCIAL (e a regua de sucesso, o 'alpha' e medido sobre ele).\n"
        "Sem ele, PARAMOS — nao inventamos a taxa livre de risco."
    )


def baixar_cdi(inicio: str, fim: str, usar_cache: bool = True) -> pd.Series:
    """Devolve o FATOR diario do CDI (1 + taxa_do_dia) indexado por data, com
    cache local em data/cache_cdi.csv. A capitalizacao composta desses fatores
    reproduz o rendimento de quem deixa o caixa aplicado no CDI."""
    config.garantir_pastas()

    if usar_cache and config.ARQ_CACHE_CDI.exists():
        cache = pd.read_csv(config.ARQ_CACHE_CDI, parse_dates=["data"]).set_index("data")
        if cache.index.min() <= pd.Timestamp(inicio) and cache.index.max() >= pd.Timestamp(fim):
            return cache.loc[inicio:fim, "fator"]

    bruto = _baixar_cdi_bruto(inicio, fim)
    bruto["data"] = pd.to_datetime(bruto["data"], dayfirst=True)
    bruto = bruto.sort_values("data").set_index("data")
    # 'valor' vem em % AO DIA (ex.: 0.0419 -> 0,0419%). Fator = 1 + valor/100.
    fator = 1.0 + bruto["valor"].astype(float) / 100.0
    fator.name = "fator"

    salvar = fator.rename("fator").to_frame()
    salvar.index.name = "data"
    salvar.to_csv(config.ARQ_CACHE_CDI)

    return fator.loc[inicio:fim]


def cdi_mensal(fator_diario: pd.Series, datas_mes: pd.DatetimeIndex) -> pd.Series:
    """Transforma os fatores diarios do CDI em RETORNO mensal, capitalizando
    (multiplicando) os fatores de cada mes. Depois alinha o resultado as datas
    de fim de mes usadas pelos precos das acoes.

    datas_mes: o indice de fim de mes vindo de precos_mensais()."""
    por_mes = fator_diario.groupby(fator_diario.index.to_period("M")).prod() - 1.0
    por_mes.index = por_mes.index.to_timestamp("M")  # vira fim de mes (Timestamp)

    # Alinha pelo "ano-mes" para casar exatamente com as datas dos precos.
    alvo = pd.Series(index=datas_mes, dtype=float)
    mapa = {d.to_period("M"): v for d, v in por_mes.items()}
    for d in datas_mes:
        alvo.loc[d] = mapa.get(d.to_period("M"), float("nan"))
    alvo.name = "cdi"
    return alvo
