"""
analyze_ab_test.py
==================
Solução reutilizável para análise de testes A/B de cashback – Méliuz Growth.

Uso:
    python analyze_ab_test.py <caminho_do_csv> [--output-dir <pasta>]

Exemplos:
    python analyze_ab_test.py datasets/dataset_01_parceiroA.csv
    python analyze_ab_test.py datasets/dataset_02_parceiroB.csv --output-dir reports/
    python analyze_ab_test.py datasets/dataset_03_parceiroC.csv

O script gera:
  - Relatório HTML completo em <output_dir>/report_<parceiro>.html
  - Linha de resumo adicionada a tracking_log.csv (criado se não existir)
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats


# ──────────────────────────────────────────────────────────────────────────────
# 1. LEITURA E LIMPEZA
# ──────────────────────────────────────────────────────────────────────────────

def parse_currency(s: str) -> float:
    """'R$ 10.273' → 10273.0   |   NaN → NaN"""
    if pd.isna(s):
        return np.nan
    cleaned = str(s).replace("R$", "").replace(".", "").replace(",", ".").strip()
    return float(cleaned)


def load_dataset(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    required_cols = {
        "Data", "Grupos de usuários", "Parceiro",
        "compradores", "comissão", "cashback", "vendas totais",
    }
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Colunas ausentes no CSV: {missing}")

    df["Data"] = pd.to_datetime(df["Data"])
    df["comissao"]    = df["comissão"].apply(parse_currency)
    df["cashback_val"] = df["cashback"].apply(parse_currency)
    df["vendas"]      = df["vendas totais"].apply(parse_currency)

    # métricas derivadas diárias
    df["margem_diaria"]   = df["comissao"] - df["cashback_val"]
    df["cb_rate"]         = df["cashback_val"] / df["vendas"] * 100
    df["commission_rate"] = df["comissao"] / df["vendas"] * 100

    return df


# ──────────────────────────────────────────────────────────────────────────────
# 2. ANÁLISE POR GRUPO
# ──────────────────────────────────────────────────────────────────────────────

def aggregate_by_group(df: pd.DataFrame) -> pd.DataFrame:
    agg = df.groupby("Grupos de usuários").agg(
        parceiro          = ("Parceiro", "first"),
        periodo_inicio    = ("Data", "min"),
        periodo_fim       = ("Data", "max"),
        dias              = ("Data", "nunique"),
        compradores_total = ("compradores", "sum"),
        compradores_media = ("compradores", "mean"),
        comissao_total    = ("comissao", "sum"),
        cashback_total    = ("cashback_val", "sum"),
        vendas_total      = ("vendas", "sum"),
        cb_rate_medio     = ("cb_rate", "mean"),
        comm_rate_medio   = ("commission_rate", "mean"),
    ).reset_index()

    agg["margem_liquida"]        = agg["comissao_total"] - agg["cashback_total"]
    agg["margem_pct"]            = agg["margem_liquida"] / agg["comissao_total"] * 100
    agg["cashback_pct_venda"]    = agg["cashback_total"] / agg["vendas_total"] * 100
    agg["ticket_medio"]          = agg["vendas_total"] / agg["compradores_total"]
    agg["receita_por_comprador"] = agg["margem_liquida"] / agg["compradores_total"]

    return agg


def significance_tests(df: pd.DataFrame) -> list[dict]:
    """Realiza t-tests bilaterais entre todos os pares de grupos."""
    grupos = sorted(df["Grupos de usuários"].unique())
    results = []
    for i in range(len(grupos)):
        for j in range(i + 1, len(grupos)):
            g1_name, g2_name = grupos[i], grupos[j]
            g1 = df[df["Grupos de usuários"] == g1_name]
            g2 = df[df["Grupos de usuários"] == g2_name]

            # compradores
            t_comp, p_comp = stats.ttest_ind(g1["compradores"], g2["compradores"])
            # margem diária
            t_marg, p_marg = stats.ttest_ind(g1["margem_diaria"], g2["margem_diaria"])

            results.append({
                "par":             f"{g1_name} vs {g2_name}",
                "p_compradores":   round(p_comp, 4),
                "sig_compradores": p_comp < 0.05,
                "p_margem":        round(p_marg, 4),
                "sig_margem":      p_marg < 0.05,
            })
    return results


# ──────────────────────────────────────────────────────────────────────────────
# 3. DECISÃO
# ──────────────────────────────────────────────────────────────────────────────

def decide(agg: pd.DataFrame, sig_tests: list[dict]) -> dict:
    """
    Regra de decisão:
      1. Elimina grupos com margem_liquida <= 0 (insustentáveis).
      2. Entre os restantes, escolhe o de maior receita_por_comprador
         (melhor equilíbrio entre atração e lucratividade).
      3. Verifica se a diferença é estatisticamente significativa.
    """
    viavel = agg[agg["margem_liquida"] > 0].copy()

    if viavel.empty:
        vencedor = agg.sort_values("receita_por_comprador", ascending=False).iloc[0]
        aviso = "⚠️ Nenhum grupo apresentou margem positiva. Recomendar revisão do modelo de cashback."
    else:
        vencedor = viavel.sort_values("receita_por_comprador", ascending=False).iloc[0]
        aviso = ""

    grupo_vencedor = vencedor["Grupos de usuários"]
    cb_rate        = vencedor["cb_rate_medio"]

    # verifica se há significância estatística contra ao menos um rival
    has_sig = any(
        (grupo_vencedor in t["par"]) and t["sig_margem"]
        for t in sig_tests
    )
    confianca = "Alta (p < 0.05 vs pelo menos um grupo)" if has_sig else "Moderada (sem diferença significativa na margem diária)"

    return {
        "grupo_vencedor":    grupo_vencedor,
        "cb_rate":           cb_rate,
        "margem_pct":        vencedor["margem_pct"],
        "receita_comprador": vencedor["receita_por_comprador"],
        "confianca":         confianca,
        "aviso":             aviso,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 4. RELATÓRIO HTML
# ──────────────────────────────────────────────────────────────────────────────

def fmt_brl(value: float) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(value: float) -> str:
    return f"{value:.2f}%"


def build_html_report(df: pd.DataFrame, agg: pd.DataFrame,
                      sig_tests: list[dict], decision: dict,
                      parceiro: str, periodo: str) -> str:

    grupos = agg["Grupos de usuários"].tolist()
    winner = decision["grupo_vencedor"]

    # ── Tabela de métricas ──────────────────────────────────────────────────
    rows = ""
    for _, row in agg.iterrows():
        bg = "#e6f4ea" if row["Grupos de usuários"] == winner else ""
        badge = " 🏆" if row["Grupos de usuários"] == winner else ""
        rows += f"""
        <tr style="background:{bg}">
          <td><strong>{row['Grupos de usuários']}{badge}</strong></td>
          <td>{fmt_pct(row['cb_rate_medio'])}</td>
          <td>{int(row['compradores_total']):,}</td>
          <td>{fmt_brl(row['vendas_total'])}</td>
          <td>{fmt_brl(row['comissao_total'])}</td>
          <td>{fmt_brl(row['cashback_total'])}</td>
          <td>{fmt_brl(row['margem_liquida'])}</td>
          <td>{fmt_pct(row['margem_pct'])}</td>
          <td>{fmt_brl(row['ticket_medio'])}</td>
          <td>{fmt_brl(row['receita_por_comprador'])}</td>
        </tr>"""

    # ── Tabela de significância ─────────────────────────────────────────────
    sig_rows = ""
    for t in sig_tests:
        def badge(sig): return "✅ Sim" if sig else "❌ Não"
        sig_rows += f"""
        <tr>
          <td>{t['par']}</td>
          <td>{t['p_compradores']}</td>
          <td>{badge(t['sig_compradores'])}</td>
          <td>{t['p_margem']}</td>
          <td>{badge(t['sig_margem'])}</td>
        </tr>"""

    aviso_html = f'<div class="alert">{decision["aviso"]}</div>' if decision["aviso"] else ""

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Relatório A/B — {parceiro}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
         background: #f8f9fa; color: #1a1a2e; padding: 24px; }}
  .container {{ max-width: 1100px; margin: 0 auto; }}
  h1 {{ font-size: 1.8rem; color: #1a1a2e; margin-bottom: 4px; }}
  .subtitle {{ color: #6c757d; font-size: 0.95rem; margin-bottom: 24px; }}
  h2 {{ font-size: 1.1rem; color: #1a1a2e; margin-bottom: 12px; margin-top: 28px; border-left: 4px solid #6c63ff; padding-left: 10px; }}
  .card {{ background: #fff; border-radius: 10px; padding: 20px; box-shadow: 0 1px 4px rgba(0,0,0,.08); margin-bottom: 20px; }}
  .decision-card {{ background: linear-gradient(135deg, #6c63ff 0%, #3ecf8e 100%); color: white; border-radius: 12px; padding: 24px; margin-bottom: 24px; }}
  .decision-card h2 {{ color: white; border-left: 4px solid rgba(255,255,255,.5); }}
  .decision-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-top: 16px; }}
  .decision-metric {{ background: rgba(255,255,255,.2); border-radius: 8px; padding: 14px; }}
  .decision-metric .label {{ font-size: 0.75rem; opacity: .85; text-transform: uppercase; letter-spacing: .05em; }}
  .decision-metric .value {{ font-size: 1.4rem; font-weight: 700; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.875rem; }}
  th {{ background: #f0efff; color: #6c63ff; font-weight: 600; padding: 10px 12px; text-align: left; white-space: nowrap; }}
  td {{ padding: 10px 12px; border-bottom: 1px solid #f0f0f0; }}
  tr:last-child td {{ border-bottom: none; }}
  .alert {{ background: #fff3cd; border: 1px solid #ffc107; border-radius: 6px; padding: 12px 16px; margin-bottom: 16px; font-size: 0.9rem; }}
  .badge-yes {{ color: #198754; font-weight: 600; }}
  .badge-no  {{ color: #adb5bd; }}
  .insight-box {{ background: #f0efff; border-radius: 8px; padding: 16px; margin-top: 12px; font-size: 0.9rem; line-height: 1.6; }}
  footer {{ text-align: center; color: #adb5bd; font-size: 0.8rem; margin-top: 32px; }}
</style>
</head>
<body>
<div class="container">

  <h1>📊 Relatório de Teste A/B — {parceiro}</h1>
  <p class="subtitle">Período: {periodo} &nbsp;|&nbsp; Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>

  {aviso_html}

  <!-- DECISÃO -->
  <div class="decision-card">
    <h2> Decisão: Escalar {winner}</h2>
    <div class="decision-grid">
      <div class="decision-metric">
        <div class="label">Cashback oferecido</div>
        <div class="value">≈ {fmt_pct(decision['cb_rate'])}</div>
      </div>
      <div class="decision-metric">
        <div class="label">Margem sobre comissão</div>
        <div class="value">{fmt_pct(decision['margem_pct'])}</div>
      </div>
      <div class="decision-metric">
        <div class="label">Receita / comprador</div>
        <div class="value">{fmt_brl(decision['receita_comprador'])}</div>
      </div>
      <div class="decision-metric">
        <div class="label">Confiança estatística</div>
        <div class="value" style="font-size:0.85rem;line-height:1.3">{decision['confianca']}</div>
      </div>
    </div>
  </div>

  <!-- MÉTRICAS POR GRUPO -->
  <div class="card">
    <h2>Métricas por Grupo</h2>
    <div style="overflow-x:auto">
    <table>
      <thead>
        <tr>
          <th>Grupo</th>
          <th>Cashback %</th>
          <th>Compradores</th>
          <th>Vendas Totais</th>
          <th>Comissão Total</th>
          <th>Cashback Distribuído</th>
          <th>Margem Líquida</th>
          <th>Margem %</th>
          <th>Ticket Médio</th>
          <th>Receita/Comprador</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
    </div>
  </div>

  <!-- SIGNIFICÂNCIA ESTATÍSTICA -->
  <div class="card">
    <h2>Significância Estatística (t-test bilateral, α = 0,05)</h2>
    <div style="overflow-x:auto">
    <table>
      <thead>
        <tr>
          <th>Comparação</th>
          <th>p-valor (Compradores)</th>
          <th>Significativo?</th>
          <th>p-valor (Margem Diária)</th>
          <th>Significativo?</th>
        </tr>
      </thead>
      <tbody>{sig_rows}</tbody>
    </table>
    </div>
  </div>

  <!-- RACIOCÍNIO -->
  <div class="card">
    <h2>💡 Raciocínio da Decisão</h2>
    <div class="insight-box">
      <p>A métrica-chave usada para comparação é a <strong>Receita por Comprador</strong>
         (margem líquida ÷ compradores únicos), que equilibra dois objetivos em tensão:</p>
      <ul style="margin: 8px 0 0 20px">
        <li><strong>Atração:</strong> cashback maior traz mais compradores (↑ volume)</li>
        <li><strong>Sustentabilidade:</strong> cashback menor preserva margem por transação</li>
      </ul>
      <p style="margin-top:10px">Grupos com margem líquida negativa ou nula (cashback ≥ comissão) são
         inviáveis e descartados antes da comparação.
         A confiança da decisão depende da significância estatística da diferença
         de margem diária entre o grupo vencedor e seus rivais.</p>
    </div>
  </div>

  <footer>Méliuz · Time de Growth · Análise automatizada de testes A/B</footer>

</div>
</body>
</html>"""
    return html


# ──────────────────────────────────────────────────────────────────────────────
# 5. TRACKING LOG (CSV)
# ──────────────────────────────────────────────────────────────────────────────

TRACKING_COLS = [
    "data_analise", "nome_teste", "parceiro", "periodo",
    "grupos_testados", "cashback_rates", "grupo_vencedor",
    "cashback_vencedor_pct", "margem_vencedor_pct",
    "receita_por_comprador_vencedor", "confianca_estatistica",
    "descricao", "decisao",
]


def append_tracking(row: dict, tracking_path: str):
    new_row = pd.DataFrame([row], columns=TRACKING_COLS)
    if os.path.exists(tracking_path):
        existing = pd.read_csv(tracking_path)
        df_out = pd.concat([existing, new_row], ignore_index=True)
    else:
        df_out = new_row
    df_out.to_csv(tracking_path, index=False)


# ──────────────────────────────────────────────────────────────────────────────
# 6. ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Analisa teste A/B de cashback – Méliuz")
    parser.add_argument("csv_path", help="Caminho do CSV do teste")
    parser.add_argument("--output-dir", default="reports", help="Pasta de saída (default: reports/)")
    parser.add_argument("--tracking-csv", default="tracking_log.csv",
                        help="CSV de tracking acumulado (default: tracking_log.csv)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    print(f"\n Carregando dataset: {args.csv_path}")
    df = load_dataset(args.csv_path)

    parceiro = df["Parceiro"].iloc[0]
    periodo  = f"{df['Data'].min().strftime('%d/%m/%Y')} – {df['Data'].max().strftime('%d/%m/%Y')}"
    grupos   = sorted(df["Grupos de usuários"].unique())
    n_dias   = df["Data"].nunique()

    print(f"   Parceiro: {parceiro} | Período: {periodo} | {len(grupos)} grupos | {n_dias} dias")

    print(" Calculando métricas por grupo...")
    agg = aggregate_by_group(df)

    print(" Executando testes de significância...")
    sig = significance_tests(df)

    print(" Determinando decisão...")
    dec = decide(agg, sig)

    # ── Relatório HTML ──────────────────────────────────────────────────────
    html = build_html_report(df, agg, sig, dec, parceiro, periodo)
    slug = parceiro.lower().replace(" ", "_")
    report_path = os.path.join(args.output_dir, f"report_{slug}.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f" Relatório salvo: {report_path}")

    # ── Tracking log ────────────────────────────────────────────────────────
    cb_rates = " | ".join(
        f"{row['Grupos de usuários']}: {row['cb_rate_medio']:.1f}%"
        for _, row in agg.iterrows()
    )
    descricao = (
        f"Teste A/B de cashback com {len(grupos)} variantes para {parceiro}. "
        f"Período de {n_dias} dias. Cashback testado: {cb_rates}."
    )
    decisao_texto = (
        f"Escalar {dec['grupo_vencedor']} com cashback ≈ {dec['cb_rate']:.1f}%. "
        f"Margem: {dec['margem_pct']:.1f}% | Receita/comprador: R$ {dec['receita_comprador']:.2f}. "
        f"Confiança: {dec['confianca']}."
    )

    tracking_row = {
        "data_analise":                   datetime.now().strftime("%Y-%m-%d %H:%M"),
        "nome_teste":                      f"AB_{slug}_{df['Data'].min().strftime('%Y%m')}",
        "parceiro":                        parceiro,
        "periodo":                         periodo,
        "grupos_testados":                 " | ".join(grupos),
        "cashback_rates":                  cb_rates,
        "grupo_vencedor":                  dec["grupo_vencedor"],
        "cashback_vencedor_pct":           f"{dec['cb_rate']:.2f}%",
        "margem_vencedor_pct":             f"{dec['margem_pct']:.2f}%",
        "receita_por_comprador_vencedor":  f"R$ {dec['receita_comprador']:.2f}",
        "confianca_estatistica":           dec["confianca"],
        "descricao":                       descricao,
        "decisao":                         decisao_texto,
    }
    append_tracking(tracking_row, args.tracking_csv)
    print(f" Tracking atualizado: {args.tracking_csv}")

    print(f"\n Conclusão: Escalar {dec['grupo_vencedor']} (cashback ≈ {dec['cb_rate']:.1f}%)")
    print(f"   Margem sobre comissão: {dec['margem_pct']:.1f}%")
    print(f"   Receita por comprador: R$ {dec['receita_comprador']:.2f}")
    print(f"   Confiança: {dec['confianca']}\n")


if __name__ == "__main__":
    main()
