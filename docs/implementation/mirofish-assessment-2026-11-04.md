# MiroFish: avaliação para o JARVIS

Data: 2026-11-04. Decisão: **usar como referência**, E2 (código inspecionado em
fatias relevantes), sem integração, execução externa, instalação ou benchmark.
O estudo alimenta a [fila única](execution-backlog.md) e o
[ranking por capacidade](capability-repository-ranking-2026-11-01.md).

## Conclusão

MiroFish é interessante como laboratório de cenários “e se?”, com personas,
relações e ações simuladas. Não é substituto direto do nosso harness de conversa,
coding/browser ou agentes operacionais. Para o estado atual do JARVIS, os padrões
de integridade do pipeline são mais aproveitáveis imediatamente do que importar
a plataforma inteira. Não muda a prioridade de conversa útil, ferramentas e voz.

“Predicting Anything” é uma apresentação do projeto, não um resultado validado
por este estudo. Opiniões de agentes sintéticos não são uma pesquisa com pessoas,
fatos do mundo, probabilidade calibrada ou confirmação de efeitos externos.
[README](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/README.md).

## Origem e escopo

- Repositório: [666ghj/MiroFish](https://github.com/666ghj/MiroFish).
- Branch main observada pelo conector GitHub, commit
  `7657031ac01184afe2cb220f5ee3545573b5e843`; links abaixo são imutáveis nesse pin.
- Árvore recursiva completa recebida; 18 arquivos consultados em fatias. Os SHAs
  de blob retornados por arquivo coincidiram com a árvore do commit. Índice privado
  `mirofish-source-review-20261104.json`; não é clone nem auditoria completa.
- [Licença declarada AGPL-3.0](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/LICENSE).
  Exige revisão de compatibilidade antes de copiar/incorporar código; este estudo
  não dá parecer jurídico nem presumiu licença permissiva.
- [Backend](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/pyproject.toml):
  Python>=3.11,<3.13, Flask, OpenAI SDK, zep-cloud3.25.0,
  camel-oasis0.2.5/camel-ai0.2.78 e PyMuPDF.
- [Frontend](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/frontend/package.json):
  Vue3, Vite, D3 e axios; não é componente pronto para nossa UI atual.

## Como funciona no código

1. Documentos viram fragmentos, ontologia e grafo no Zep. A construção em lote
   registra operation_id determinístico e batch_id para reconciliar operações.
2. Entidades do grafo alimentam personas individuais/grupais e configuração de
   simulação. Personas são geração de modelo, não identidade humana verificada.
3. OASIS executa mundos de Twitter/Reddit simulados, com agentes e rodadas.
   O script paralelo define semaphore30 por ambiente; não são publicações reais
   nessas redes. Isso não demonstra a escala/qualidade prometida pelo README.
4. Ações são registradas e agrupadas em episódios para atualizar o grafo; uma
   barreira impede gerar relatório enquanto simulação/ingestão estiver ativa.
5. ReportAgent produz seções com ferramentas de busca/entrevista no mundo
   simulado. Usuário pode conversar com o relatório ou agentes da simulação.

Fontes: [perfis](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/oasis_profile_generator.py),
[simulação](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts/run_parallel_simulation.py),
[ReportAgent](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/report_agent.py).

## O que extrair e o que não copiar automaticamente

| Recorte observado | Valor possível no JARVIS | Condição ou limite |
| --- | --- | --- |
| Grafo com origem e eventos de simulação | Contexto relacional e consulta temporal de um cenário | Projeção derivada, nunca segunda memória canônica nem fato real por default |
| operation_id antes do envio e reconciliação por leitura | Evitar repetir efeito externo quando a resposta se perde | Validar identidade/estado remoto; ausência de resposta não prova ausência de efeito |
| Fechar admissão, drenar fila e esperar ingestão antes do relatório | Não sintetizar uma visão parcialmente atualizada como completa | Precisa estado de falha explícito, prazo e teste de crash/restart |
| Separar resultado real da ferramenta do texto do modelo | Reduzir aceitação de resultados inventados | Sanitizar tags não prova origem/verdade; usar os recibos e contratos do Core |
| Personas, entrevistas e comparação de mundos | Especialista opt-in de cenários e adversarial testing | Cenário e memória sintéticos isolados; resultados são hipóteses |

Em [graph_builder.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/graph_builder.py),
mutações ambíguas não são repetidas cegamente: o código tenta reencontrar o lote
pela identidade, ou verifica seu estado por GET. Em
[zep_graph_memory_updater.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/zep_graph_memory_updater.py),
falha de graph.add fica contabilizada e impede concluir ingestão como sucesso.
O fechamento serializa admissão, join do worker, flush e espera dos episódios.

[api/report.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/report.py)
recheca estado sob lock e recusa relatório/stale cache durante atualização.
ReportAgent limita ferramentas por seção/chat e remove blocos tool_result que o
modelo inventa antes de acrescentar resultados reais. É um bom padrão defensivo,
mas não substitui validação de observações, autorização nem síntese soberana.

## Custos e riscos concretos

- **Cloud, não local-first:**
  [configuração](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/config.py)
  exige chaves LLM/Zep; o
  [cliente Zep](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/utils/zep.py)
  fixa Zep Cloud e recusa ZEP_API_URL alternativo. Código aberto não implica
  implantação completamente offline nem custo nulo.
- **Não resolve nosso OAuth:** o
  [LLMClient](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/utils/llm_client.py)
  inspecionado usa chave e endpoint compatível com OpenAI. Não há nesta fatia uma
  integração nativa ChatGPT/Codex demonstrada. Não transferir a conta JARVIS.
- **Consumo:** personas x agentes ativos x rodadas x buscas/relatório multiplicam
  chamadas. LLMClient permite negociação/repetição em alguns erros e o gerador de
  personas tenta até três vezes; não herdar isso sob um orçamento “sem retry”.
- **Durabilidade parcial:** o
  [lease de leitura do grafo](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/utils/zep_lifecycle.py)
  usa sets/RLocks de processo. Não é, por si, lease persistente ou coordenação entre
  múltiplos workers. O updater usa fila em memória sem maxsize nessa implementação;
  nada disso deve substituir nossa retomada durável por simples cópia.
- **IPC e efeito incerto:**
  [simulation_ipc.py](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_ipc.py)
  usa arquivos/polling e remove comando após timeout. Isso não comprova que o
  consumidor não executou. Não importar como protocolo exactly-once.
- **Privacidade e confiança:** documentos, relações/personas e atividades podem
  sair para provedores; logs detalhados podem conter conteúdo integral. Consentir,
  minimizar e rotular fontes antes de usar material real. Não testar com chats,
  áudios, projetos privados ou dados de clientes nesta rodada.

Os testes upstream de barreiras, lifecycle e sanitização foram lidos, não executados:
[barreira de relatório](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/tests/test_zep_report_barrier.py),
[lifecycle](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/tests/test_zep_graph_lifecycle.py),
[sanitização](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/tests/test_report_tool_result_sanitizer.py).
São evidência de intenção/cobertura no código, não prova de correção neste host.

## Próximo recorte recomendado, não iniciado

Manter a conversa útil como prioridade. Se surgir uma tarefa real de cenários,
comparar análise simples contra um cenário pequeno (ex.: três personas, três
rodadas), primeiro com ports simulados e dados sintéticos. Medir fidelidade às
fontes, contradições, utilidade por revisão independente, latência e consumo total;
incluir resultado externo incerto e falha no fim da ingestão. A execução real
depende de nova autorização de orçamento/dados; este estudo não a concede.

Reuso de código só após avaliar licença, isolar runtime e definir um contrato
subordinado ao Core. Rollback: desativar o especialista/projeção do cenário sem
alterar conta, permissões ou memória canônica. Nenhum código externo foi copiado
para o runtime, nenhuma capability promovida ou alegação de superioridade feita.
