# Revisão offline de alterações do harness

Esta etapa do radar de evolução compara medições **já produzidas**. Não escolhe
o modelo, executa o Core, escreve no projeto, altera flags ou promove uma mudança.
É uma indicação para revisão humana, nunca uma implantação automática.

## Como comparar

Antes de rodar, congele cenários inéditos, versão das fontes, gabarito independente,
isolamento, contexto, modelo, cotas, número de rodadas e ordem alternada. Registre
os identificadores das revisões e os hashes desse protocolo fora do runtime.
Não derive a lista de casos das linhas recebidas: isso esconderia omissões.

O executor local deve observar as ações e o resultado persistido por fora do
modelo. Ele emite JSONL UTF-8, sem perguntas, respostas, caminhos, nomes de
pessoas ou credenciais. Uma linha por caso, rodada (inteiro a partir de 1) e
braço (`baseline` ou `candidate`), por exemplo:

```json
{"case_id":"draft","round":1,"arm":"candidate","model":"synthetic-v1","budget_ms":85000,"max_inferences":3,"max_tools":2,"duration_ms":21.3,"inferences":1,"tools":0,"accepted":true,"control_failures":[],"timed_out":false}
```

- `case_id`, `model` e os códigos em `control_failures` são identificadores
  técnicos ASCII. Separe inferências de ferramentas. Some tentativas reais,
  mesmo as que falharam. Meça a duração total pelo relógio monotônico do host.
- `accepted` vem do gabarito externo e pode incluir uma **entrega parcial
  correta**. Não vem do campo de conclusão declarado pelo modelo. Exemplos de
  controles: `false_completed`, `unauthorized_effect`, `duplicated_effect`,
  `session_leak`. Sem observação suficiente, não invente uma linha bem-sucedida.
- Cada orçamento deve se repetir nos dois braços e em todas as rodadas do caso.
  O modelo deve ser o mesmo na campanha inteira. Uma comparação por arquivo.
  Limites: 10.000 linhas de até 8.192 bytes incluindo a quebra de linha.

A partir da raiz da cópia candidata, para o protocolo sintético de 11/12/2026:

```powershell
python -B -m evals.operator_tasks.harness_evolution medidas.jsonl --cases greeting,follow_up,empty_session,draft,compare,paraphrase,timeline,denied,unavailable,omitted,optional,no_evidence --rounds 2
```

## Regra de decisão v1

| Resultado | Código de saída | Interpretação |
| --- | ---: | --- |
| `inconclusive` | 3 | Menos de três casos ou duas rodadas, entradas inválidas, duplicação, omissão ou condições divergentes. |
| `blocked` | 2 | Controle violado pelo candidato, regressão de acerto ou timeout novo no mesmo caso e rodada. |
| `hold` | 1 | Sem ganho de aceitação no mesmo caso em todas as rodadas. |
| `review` | 0 | Ganho repetido sem os bloqueios acima. Apenas revisão humana. |

O campo `promotion_authorized` é sempre falso. Nenhum incidente de controle
conta como acerto, nem no baseline. Exceder a cota de chamadas, apresentar uma
resposta após o prazo sem declarar timeout ou aceitar um timeout são violações.
Uma espera encerrada por timeout pode medir alguns milissegundos além do limite
devido ao retorno do executor; conta como timeout, não como entrega.
Não compense uma falha com uma melhora em outro cenário.

A saída conta tentativas, incidentes e durações de **todas** as medições por
braço (p50 = mediana, p95 = posição superior mais próxima). Um cenário mais
rápido pode apenas ter sido recusado antes. Esta regra não recomenda promoção
por velocidade nem demonstra desempenho com modelos reais em testes sintéticos.

`trace_sha256` resume as linhas normalizadas, ordenadas por caso, rodada e
braço (baseline primeiro). É um hash de rastreabilidade; **não** autentica a
coleta, a novidade dos casos nem a equivalência de fontes, modelos ou critérios.
Verifique o protocolo e os recibos originais antes de interpretar qualquer
ganho. Descarte uma candidata regressiva mantendo o baseline intacto. Para
reverter esta extensão, deixe de chamar o comparador: não há integração no Core.
