"""
construir_composicao.py
=======================
Reconstroi a composicao historica MENSAL do Ibovespa e salva em
data/ibov_composicao_mensal.csv (colunas: mes, ticker, nome, peso, fonte).

POR QUE ISSO E NECESSARIO?
A B3 divulga a "carteira teorica" do Ibovespa por QUADRIMESTRE (jan-abr,
mai-ago, set-dez) e publica apenas a carteira VIGENTE. Para um backtest honesto
(sem vies de sobrevivencia), precisamos saber quais acoes faziam parte do indice
em CADA mes do passado — e nao a lista de hoje.

DUAS FORMAS DE GERAR O ARQUIVO:

1) --fonte b3-atual
   Baixa a carteira teorica VIGENTE direto da B3 (fonte oficial) e a expande nos
   meses do quadrimestre atual. Util para validar o pipeline, mas cobre so o
   quadrimestre corrente.

   MODO DE TESTE (com --inicio e --fim): repete a carteira ATUAL em todos os
   meses do intervalo, ex.:
       python construir_composicao.py --fonte b3-atual --inicio 2024-06 --fim 2026-06
   ATENCAO: isso tem VIES DE SOBREVIVENCIA (usa a lista de hoje para o passado).
   Os numeros ficam otimistas e NAO valem como conclusao real — so para testar
   o painel num periodo longo.

2) --fonte arquivos
   Le arquivos que VOCE baixou da B3, um por quadrimestre, da pasta
   data/composicao_fonte/. Cada arquivo deve se chamar no formato:
       IBOV_AAAA_Q.csv     (Q = 1 para jan-abr, 2 para mai-ago, 3 para set-dez)
   e ter colunas reconheciveis (cod/ticker, asset/nome, part/peso). O script
   expande cada quadrimestre nos seus 4 meses e junta tudo. Essa e a forma de
   montar o historico COMPLETO sem vies de sobrevivencia.

HONESTIDADE: se nao houver fonte disponivel (rede bloqueada e sem arquivos),
o script PARA com erro claro. Nunca inventamos a composicao nem usamos a lista
atual para o passado.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

import config

# Quadrimestre -> meses que ele cobre.
MESES_DO_QUADRIMESTRE = {1: [1, 2, 3, 4], 2: [5, 6, 7, 8], 3: [9, 10, 11, 12]}


def _quadrimestre_do_mes(mes: int) -> int:
    """Descobre o quadrimestre (1, 2 ou 3) de um numero de mes (1..12)."""
    return 1 if mes <= 4 else (2 if mes <= 8 else 3)


def _expandir_para_meses(df_quad: pd.DataFrame, ano: int, quad: int, fonte: str) -> pd.DataFrame:
    """Repete a carteira de um quadrimestre em cada um dos seus meses, gerando as
    linhas finais (mes, ticker, nome, peso, fonte)."""
    linhas = []
    for mes in MESES_DO_QUADRIMESTRE[quad]:
        mes_str = f"{ano:04d}-{mes:02d}"
        for _, r in df_quad.iterrows():
            linhas.append({
                "mes": mes_str,
                "ticker": r["ticker"],
                "nome": r.get("nome", ""),
                "peso": r.get("peso", ""),
                "fonte": fonte,
            })
    return pd.DataFrame(linhas)


def _normalizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
    """Aceita arquivos da B3 com nomes de coluna variados e padroniza para
    ticker / nome / peso."""
    mapa = {}
    for c in df.columns:
        cl = c.strip().lower()
        if cl in ("cod", "codigo", "ticker", "papel"):
            mapa[c] = "ticker"
        elif cl in ("asset", "nome", "acao", "empresa"):
            mapa[c] = "nome"
        elif cl in ("part", "part. (%)", "peso", "participacao", "part(%)"):
            mapa[c] = "peso"
    df = df.rename(columns=mapa)
    if "ticker" not in df.columns:
        raise ValueError(
            "Arquivo de composicao sem coluna de ticker reconhecivel "
            "(esperado algo como 'cod', 'ticker' ou 'codigo')."
        )
    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    df = df[df["ticker"].str.match(r"^[A-Z]{4}[0-9]{1,2}$")]  # so tickers validos
    return df


# ---------------------------------------------------------------------------
# Fonte 1: carteira vigente direto da B3 (oficial)
# ---------------------------------------------------------------------------
def baixar_carteira_vigente_b3(tentativas: int = 4) -> pd.DataFrame:
    """Baixa a carteira teorica VIGENTE do Ibovespa no portal de listados da B3.

    A B3 expoe os dados via um endpoint que recebe um JSON codificado em base64
    na URL. Devolve um DataFrame com ticker, nome e peso."""
    payload = {"language": "pt-br", "pageNumber": 1, "pageSize": 200,
               "index": "IBOV", "segment": "1"}
    token = base64.b64encode(json.dumps(payload).encode()).decode()
    url = ("https://sistemaswebb3-listados.b3.com.br/indexProxy/indexCall/"
           f"GetPortfolioDay/{token}")

    erro = None
    espera = 2
    for _ in range(tentativas):
        try:
            resp = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            dados = resp.json()
            itens = dados.get("results", [])
            if not itens:
                raise RuntimeError("A B3 respondeu, mas sem itens na carteira.")
            df = pd.DataFrame(itens)
            df = df.rename(columns={"cod": "ticker", "asset": "nome", "part": "peso"})
            df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
            df["peso"] = (df["peso"].astype(str).str.replace(".", "", regex=False)
                          .str.replace(",", ".", regex=False))
            return df[["ticker", "nome", "peso"]]
        except Exception as e:  # noqa: BLE001
            erro = e
            time.sleep(espera)
            espera *= 2

    raise RuntimeError(
        "Falha ao baixar a carteira vigente da B3.\n"
        f"URL: {url}\n"
        f"Ultimo erro: {erro}\n\n"
        "Sem a composicao real NAO seguimos (evitar vies de sobrevivencia)."
    )


def construir_de_b3_atual() -> pd.DataFrame:
    """Monta a composicao mensal a partir da carteira vigente da B3, expandida
    nos meses do quadrimestre atual."""
    hoje = pd.Timestamp.today()
    quad = _quadrimestre_do_mes(hoje.month)
    carteira = baixar_carteira_vigente_b3()
    fonte = f"B3 - carteira teorica IBOV vigente ({hoje:%Y-%m-%d})"
    return _expandir_para_meses(carteira, hoje.year, quad, fonte)


# ---------------------------------------------------------------------------
# Fonte 2: arquivos por quadrimestre fornecidos pelo usuario
# ---------------------------------------------------------------------------
def construir_de_arquivos() -> pd.DataFrame:
    """Le os arquivos data/composicao_fonte/IBOV_AAAA_Q.csv (um por quadrimestre)
    e monta o historico mensal completo."""
    pasta = config.PASTA_FONTE_COMPOSICAO
    arquivos = sorted(pasta.glob("IBOV_*_*.csv"))
    if not arquivos:
        raise FileNotFoundError(
            f"Nenhum arquivo de fonte encontrado em {pasta}.\n"
            "Baixe da B3 as carteiras teoricas por quadrimestre e salve como\n"
            "IBOV_AAAA_Q.csv (Q=1 jan-abr, 2 mai-ago, 3 set-dez), por exemplo\n"
            "IBOV_2020_1.csv. Depois rode: python construir_composicao.py --fonte arquivos"
        )

    partes = []
    for arq in arquivos:
        try:
            _, ano_str, quad_str = arq.stem.split("_")
            ano, quad = int(ano_str), int(quad_str)
        except ValueError:
            raise ValueError(f"Nome fora do padrao IBOV_AAAA_Q.csv: {arq.name}")
        try:
            df = pd.read_csv(arq, sep=None, engine="python")
        except Exception:
            df = pd.read_csv(arq)
        df = _normalizar_colunas(df)
        fonte = f"B3 - arquivo {arq.name}"
        partes.append(_expandir_para_meses(df, ano, quad, fonte))

    return pd.concat(partes, ignore_index=True)


def construir_de_b3_atual_intervalo(mes_inicio: str, mes_fim: str) -> pd.DataFrame:
    """MODO DE TESTE: pega a carteira VIGENTE da B3 e a repete em TODOS os meses
    do intervalo [mes_inicio, mes_fim]. Serve para experimentar o backtest em um
    periodo longo quando voce ainda nao tem o historico real.

    ATENCAO (vies de sobrevivencia): usar a lista de HOJE para o passado favorece
    as empresas que sobreviveram ate hoje e ignora as que sairam do indice. O
    resultado fica otimista demais e NAO vale como conclusao real — so para teste.
    Por isso a coluna 'fonte' deixa esse aviso explicito em cada linha."""
    carteira = baixar_carteira_vigente_b3()
    fonte = ("TESTE - carteira atual repetida (VIES DE SOBREVIVENCIA; "
             "nao usar para conclusoes reais)")
    meses = pd.period_range(mes_inicio, mes_fim, freq="M").astype(str)
    linhas = []
    for mes_str in meses:
        for _, r in carteira.iterrows():
            linhas.append({"mes": mes_str, "ticker": r["ticker"],
                           "nome": r.get("nome", ""), "peso": r.get("peso", ""),
                           "fonte": fonte})
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def salvar(comp: pd.DataFrame) -> Path:
    """Salva o CSV final, sem duplicatas e ordenado por mes/ticker."""
    config.garantir_pastas()
    comp = comp.drop_duplicates(subset=["mes", "ticker"]).sort_values(["mes", "ticker"])
    destino = config.ARQ_COMPOSICAO_MENSAL
    comp.to_csv(destino, index=False)
    return destino


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconstroi a composicao mensal do Ibovespa.")
    parser.add_argument("--fonte", choices=["b3-atual", "arquivos"],
                        help="de onde vem a composicao.")
    parser.add_argument("--ajuda", action="store_true",
                        help="explica em detalhes como gerar o historico.")
    parser.add_argument("--inicio", help="(modo teste b3-atual) primeiro mes "
                        "AAAA-MM para repetir a carteira atual no periodo.")
    parser.add_argument("--fim", help="(modo teste b3-atual) ultimo mes AAAA-MM.")
    args = parser.parse_args(argv)

    if args.ajuda or not args.fonte:
        print(__doc__)
        return 0

    modo_teste = False
    if args.fonte == "b3-atual":
        if args.inicio and args.fim:
            comp = construir_de_b3_atual_intervalo(args.inicio, args.fim)
            modo_teste = True
        else:
            comp = construir_de_b3_atual()
    else:
        comp = construir_de_arquivos()

    destino = salvar(comp)
    meses = sorted(comp["mes"].unique())
    print(f"OK! Composicao salva em: {destino}")
    print(f"Meses cobertos: {len(meses)} ({meses[0]} a {meses[-1]})")
    print(f"Linhas (acao-mes): {len(comp)}")
    if modo_teste:
        print("\n*** MODO DE TESTE ***")
        print("A carteira ATUAL foi repetida em todos os meses do periodo.")
        print("Isso tem VIES DE SOBREVIVENCIA: os numeros ficam otimistas e NAO")
        print("valem como conclusao real. Use apenas para experimentar o painel.")
    print("\nLembre-se: cite a fonte no README e confira se o periodo cobre o "
          "intervalo do seu backtest.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
