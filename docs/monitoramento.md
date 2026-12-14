# Monitoramento e dashboard

O serviço de monitoramento é separado da inteligência artificial. Ele utiliza Psutil para consultar recursos do Linux e SQLite para ler os registros de consumo dos provedores.

## Consumo de IA

O backend registra os contadores retornados pela Groq e pelo Ollama, além do tempo de resposta e do resultado da solicitação. Os registros ficam no banco `metrics.sqlite3`, na pasta de monitoramento. Não são armazenados textos de perguntas ou respostas nesse banco.

Os totais diários e mensais consideram o horário de Brasília. O histórico começa na ativação da telemetria; ele não representa necessariamente o consumo de toda a conta Groq. Falhas sem contadores podem ter consumo desconhecido.

## Rotas públicas

| Rota | Informação |
| --- | --- |
| `/api/metrics` | CPU, RAM, disco, swap e métricas gerais |
| `/api/usage/today` | Consumo diário |
| `/api/usage/month` | Consumo mensal |
| `/api/usage/history` | Histórico para gráficos |

O Nginx limita as requisições e mantém cache de cinco segundos. Rotas detalhadas de processos e serviços internos devem continuar bloqueadas. Por isso, o indicador de dados parciais pode aparecer na interface atual.

## Validação

```bash
curl -sS http://127.0.0.1:8001/metrics | python3 -m json.tool
curl -sS http://127.0.0.1:8001/usage/today | python3 -m json.tool
curl -I https://dashboard.alb.ia.br/api/processes
```

A última consulta deve retornar 403. O consumo Groq foi validado com uma solicitação real de 493 tokens (427 de entrada e 66 de saída). O monitoramento do Ollama ainda precisa ser validado com chamadas reais.

## Interface

O dashboard utiliza HTML, CSS e JavaScript, gráficos circulares e de barras, cards de métricas e núcleo de partículas interativo. A atualização das métricas não exige novas perguntas à inteligência artificial.
