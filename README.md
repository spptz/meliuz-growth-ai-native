# Análise de Testes A/B de Cashback — Méliuz Growth

Solução reutilizável para analisar testes A/B de cashback e produzir relatórios acionáveis para o time de Growth.

---

## O que faz

> Link da Planilha de Tracking (Google Sheets): https://docs.google.com/spreadsheets/d/1RLGtRVAk7OdXeRCgHy8mB72nae3nuPZbdL6lY-LiLww/edit?usp=sharing
- Lê qualquer CSV no schema padrão do Méliuz (Data, Grupos de usuários, Parceiro, compradores, comissão, cashback, vendas totais)
- Calcula métricas por grupo: margem líquida, margem %, cashback %, ticket médio, receita por comprador
- Testa significância estatística entre todos os pares (t-test bilateral, α = 0,05)
- Escolhe automaticamente o grupo vencedor com base na **receita por comprador**
- Gera um **relatório HTML** apresentável para gestores
- Registra cada teste em um **CSV de tracking** acumulado (`tracking_log.csv`)

---

## Requisitos

```bash
pip install pandas numpy scipy
```

Python 3.10+

---

## Como usar

```bash
# Análise de um teste
python scripts/analyze_ab_test.py datasets/dataset_01_parceiroA.csv

# Escolhendo a pasta de saída
python scripts/analyze_ab_test.py datasets/dataset_02_parceiroB.csv --output-dir reports/

# Todos os três testes de uma vez
python scripts/analyze_ab_test.py datasets/dataset_01_parceiroA.csv --output-dir reports/ --tracking-csv tracking_log.csv
python scripts/analyze_ab_test.py datasets/dataset_02_parceiroB.csv --output-dir reports/ --tracking-csv tracking_log.csv
python scripts/analyze_ab_test.py datasets/dataset_03_parceiroC.csv --output-dir reports/ --tracking-csv tracking_log.csv
```

Para rodar com um **novo teste**: basta indicar o novo arquivo CSV. Nenhum código precisa ser alterado.

```bash
python scripts/analyze_ab_test.py datasets/dataset_04_parceiroD.csv
```

---

## Saídas

| Arquivo | Descrição |
|---|---|
| `reports/report_parceiro_a.html` | Relatório completo do Parceiro A |
| `reports/report_parceiro_b.html` | Relatório completo do Parceiro B |
| `reports/report_parceiro_c.html` | Relatório completo do Parceiro C |
| `tracking_log.csv` | Log acumulado de todos os testes analisados |

---

## Estrutura do projeto

```
ab-analysis/
├── README.md
├── scripts/
│   └── analyze_ab_test.py      # script principal reutilizável
├── datasets/
│   ├── dataset_01_parceiroA.csv
│   ├── dataset_02_parceiroB.csv
│   └── dataset_03_parceiroC.csv
├── reports/
│   ├── report_parceiro_a.html
│   ├── report_parceiro_b.html
│   └── report_parceiro_c.html
└── tracking_log.csv
```

---

## Resultados dos 3 testes

| Parceiro | Período | Vencedor | Cashback | Margem | Receita/Comprador | Confiança |
|---|---|---|---|---|---|---|
| Parceiro A | Jan–Abr 2011 | Grupo 1 | ~4,1% | 63,4% | R$ 42,01 | Alta |
| Parceiro B | Mai–Jun 2011 | Grupo 1 | ~4,0% | 63,6% | R$ 35,87 | Alta |
| Parceiro C | Jul–Ago 2011 | Grupo 1 | ~5,0% | 28,6% | R$ 7,64 | Alta |

---

## Lógica de decisão

A métrica-chave é a **receita por comprador** (margem líquida ÷ compradores únicos), que equilibra:

- **Atração**: cashback maior traz mais compradores
- **Sustentabilidade**: cashback menor preserva margem por transação

Grupos com margem líquida ≤ 0 são descartados antes da comparação. A confiança da decisão é Alta quando a diferença de margem diária entre o vencedor e ao menos um rival é estatisticamente significativa (p < 0,05 no t-test bilateral).

---

## Uso com IA (Claude, ChatGPT, Cursor, Gemini)

Você pode pedir ao seu agente de IA:

> "Analise o arquivo `datasets/dataset_04_parceiroD.csv` usando o script `scripts/analyze_ab_test.py` e me diga qual variante escalar."

O agente executa o comando, lê o relatório HTML gerado e resume a decisão em linguagem natural — sem necessidade de alteração de código.
