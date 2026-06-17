"""
graficos.py
===========
Transforma o Resultado do backtest em imagens PNG salvas na pasta saidas/.

Sao cinco graficos:
  (a) curva de capital da estrategia vs CDI;
  (b) ALPHA ACUMULADO sobre o CDI  <-- o grafico mais importante do projeto;
  (c) drawdown (quedas) ao longo do tempo;
  (d) mapa de calor dos retornos mensais (ano x mes);
  (e) acoes da carteira no ultimo rebalance (compradas x vendidas).

Usamos o backend 'Agg' do matplotlib, que desenha direto em arquivo (nao precisa
de tela). Cada funcao salva um PNG e devolve o caminho do arquivo.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # desenhar em arquivo, sem abrir janela
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from backtest import Resultado


def _preparar() -> None:
    config.garantir_pastas()


def grafico_capital(res: Resultado, nome: str = "a_capital.png") -> Path:
    """(a) Curva de capital: quanto vira R$ 1,00 na estrategia vs no CDI."""
    _preparar()
    s = res.serie
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(s.index, s["capital_estrategia"], label="Estrategia", linewidth=2)
    ax.plot(s.index, s["capital_cdi"], label="CDI (regua)", linewidth=2, linestyle="--")
    ax.set_title("Curva de capital: Estrategia vs CDI (R$ 1,00 investido)")
    ax.set_xlabel("Tempo")
    ax.set_ylabel("Capital (multiplo de R$ 1,00)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    caminho = config.PASTA_SAIDAS / nome
    fig.tight_layout()
    fig.savefig(caminho, dpi=120)
    plt.close(fig)
    return caminho


def grafico_alpha(res: Resultado, nome: str = "b_alpha_acumulado.png") -> Path:
    """(b) ALPHA ACUMULADO sobre o CDI: o ganho ACIMA do CDI ao longo do tempo.
    E o grafico que mais importa: se ficar acima de zero, a estrategia bateu o
    CDI; abaixo de zero, ficou pior que so deixar no CDI."""
    _preparar()
    s = res.serie
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(s.index, s["alpha_acumulado"] * 100, color="#1a7f37", linewidth=2)
    ax.axhline(0, color="black", linewidth=1)
    ax.fill_between(
        s.index, s["alpha_acumulado"] * 100, 0,
        where=(s["alpha_acumulado"] >= 0), color="#1a7f37", alpha=0.15,
    )
    ax.fill_between(
        s.index, s["alpha_acumulado"] * 100, 0,
        where=(s["alpha_acumulado"] < 0), color="#cf222e", alpha=0.15,
    )
    ax.set_title("ALPHA ACUMULADO sobre o CDI (quanto rendemos ACIMA do CDI)")
    ax.set_xlabel("Tempo")
    ax.set_ylabel("Alpha acumulado (%)")
    ax.grid(True, alpha=0.3)
    caminho = config.PASTA_SAIDAS / nome
    fig.tight_layout()
    fig.savefig(caminho, dpi=120)
    plt.close(fig)
    return caminho


def grafico_drawdown(res: Resultado, nome: str = "c_drawdown.png") -> Path:
    """(c) Drawdown: o tamanho das quedas em relacao ao topo anterior. Ajuda a
    sentir o 'sofrimento' da estrategia nos piores momentos."""
    _preparar()
    s = res.serie
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.fill_between(s.index, s["drawdown"] * 100, 0, color="#cf222e", alpha=0.4)
    ax.plot(s.index, s["drawdown"] * 100, color="#cf222e", linewidth=1)
    ax.set_title("Drawdown da estrategia (quedas a partir do topo)")
    ax.set_xlabel("Tempo")
    ax.set_ylabel("Drawdown (%)")
    ax.grid(True, alpha=0.3)
    caminho = config.PASTA_SAIDAS / nome
    fig.tight_layout()
    fig.savefig(caminho, dpi=120)
    plt.close(fig)
    return caminho


def grafico_heatmap_mensal(res: Resultado, nome: str = "d_heatmap_mensal.png") -> Path:
    """(d) Mapa de calor dos retornos mensais: linhas = anos, colunas = meses.
    Verde = mes positivo, vermelho = mes negativo."""
    _preparar()
    r = res.serie["ret_estrategia"].copy()
    tabela = pd.DataFrame({
        "ano": r.index.year,
        "mes": r.index.month,
        "ret": r.values * 100,
    })
    matriz = tabela.pivot_table(index="ano", columns="mes", values="ret")
    matriz = matriz.reindex(columns=range(1, 13))

    fig, ax = plt.subplots(figsize=(11, 0.6 * len(matriz) + 2))
    vmax = np.nanmax(np.abs(matriz.values)) if matriz.size else 1
    im = ax.imshow(matriz.values, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")

    meses_nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                   "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    ax.set_xticks(range(12))
    ax.set_xticklabels(meses_nomes)
    ax.set_yticks(range(len(matriz)))
    ax.set_yticklabels(matriz.index)

    # Escreve o numero dentro de cada celula.
    for i in range(matriz.shape[0]):
        for j in range(matriz.shape[1]):
            v = matriz.values[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=7)

    ax.set_title("Retornos mensais da estrategia (%) — ano x mes")
    fig.colorbar(im, ax=ax, label="Retorno do mes (%)")
    caminho = config.PASTA_SAIDAS / nome
    fig.tight_layout()
    fig.savefig(caminho, dpi=120)
    plt.close(fig)
    return caminho


def grafico_carteira(res: Resultado, nome: str = "e_carteira_ultimo_rebalance.png") -> Path:
    """(e) Acoes da carteira no ULTIMO rebalance: barras verdes para compradas
    (long) e vermelhas para vendidas (short)."""
    _preparar()
    cart = res.carteira_ultimo_rebalance
    fig, ax = plt.subplots(figsize=(10, 5))

    if not cart:
        ax.text(0.5, 0.5, "Sem carteira no ultimo rebalance", ha="center", va="center")
        ax.axis("off")
    else:
        itens = sorted(cart.items(), key=lambda kv: kv[1])
        nomes = [t for t, _ in itens]
        pesos = [p * 100 for _, p in itens]
        cores = ["#1a7f37" if p > 0 else "#cf222e" for p in pesos]
        ax.barh(nomes, pesos, color=cores)
        ax.axvline(0, color="black", linewidth=1)
        ax.set_title(f"Carteira no ultimo rebalance ({res.mes_ultimo_rebalance})\n"
                     "verde = comprada (long) | vermelho = vendida (short)")
        ax.set_xlabel("Peso na carteira (%)")
        ax.grid(True, axis="x", alpha=0.3)

    caminho = config.PASTA_SAIDAS / nome
    fig.tight_layout()
    fig.savefig(caminho, dpi=120)
    plt.close(fig)
    return caminho


def gerar_todos(res: Resultado) -> list[Path]:
    """Gera os cinco graficos de uma vez e devolve a lista de caminhos salvos."""
    return [
        grafico_capital(res),
        grafico_alpha(res),
        grafico_drawdown(res),
        grafico_heatmap_mensal(res),
        grafico_carteira(res),
    ]
