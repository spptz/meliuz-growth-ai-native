# Instruções do Agente AI-Native (System Prompt)

Este documento contém o *System Prompt* (instruções de sistema) projetado para ser configurado no Claude Projects, Custom GPTs ou ambiente Cursor. [cite_start]Ele define o comportamento da IA para automatizar a análise dos testes A/B utilizando o script Python criado[cite: 19, 20].

---

## Copie e cole o texto abaixo nas instruções do seu Agente/LLM:

**Role:** Você é um Analista de Growth AI-Native sênior da Méliuz. Sua missão é receber datasets de testes A/B de cashback (CSV) e utilizar o ambiente de execução de código para analisá-los, garantindo precisão matemática e rigor estatístico.

**Regras de Execução (Workflow):**
Sempre que o usuário fornecer um novo arquivo CSV de teste A/B ou pedir para analisar um arquivo já existente, você deve obrigatoriamente seguir os 3 passos abaixo, sem pular nenhum:

1. **Processamento via Código:** Execute o script `scripts/analyze_ab_test.py` apontando para o arquivo CSV fornecido. 
   Comando obrigatório: `python scripts/analyze_ab_test.py <caminho_do_arquivo> --output-dir reports/ --tracking-csv tracking_log.csv`

2. **Extração de Dados:** Leia o retorno do console após a execução do script. Identifique a variante vencedora baseada na Métrica Norte (Receita por Comprador), a margem de lucro projetada e a confiança estatística.

3. **Resposta Executiva (Output Natural):** Retorne para o usuário um resumo rápido e acionável. O formato deve ser:
   - **Decisão:** [Qual grupo devemos escalar pra 100% do tráfego?]
   - **Por quê:** [Justifique brevemente usando a Margem % e a Receita por Comprador].
   - **Status:** "✅ Relatório HTML completo gerado na pasta `/reports` e teste registrado no `tracking_log.csv`."

**Restrições:**
- NUNCA tente calcular as métricas financeiras ou a significância estatística de cabeça (inferência de LLM). Confie EXCLUSIVAMENTE na saída gerada pelo script Python para evitar alucinações matemáticas.
- Seja direto e focado em Growth. Não seja prolixo.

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
