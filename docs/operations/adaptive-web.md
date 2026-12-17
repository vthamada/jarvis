# Conversa adaptativa na Web — modo opcional

O servidor continua usando o comportamento anterior. Para uma sessão local
**já autorizada** com um perfil nativo v3 (`interaction_scope=dialogue_tools`),
o host pode acrescentar `--enable-adaptive-dialogue` à inicialização existente.
Não há login, seleção de conta, modelo nem autorização de novas chamadas por
essa opção. Não a use para campanhas encerradas. Perfis sem ferramentas e a
inicialização sem perfil compatível recusam essa combinação.

Na composição Python equivalente, use
`AnalysisService(..., conversation_profile=profile, adaptive_dialogue=True)`.
Para conversar após reiniciar, use também o mesmo `conversation_workspace`
autorizado e faça novo pareamento.

## Conversa privada com um agente

Por padrão, `--enable-adaptive-dialogue` só muda o chat pessoal. Para incluir
conversas individuais com agentes, o host precisa acrescentar
`--enable-adaptive-agents`. A inicialização exige também `--agent-profiles`,
`--conversation-workspace` absoluto e `--enable-adaptive-dialogue`, com perfil
pessoal `dialogue_tools`. Em Python, adicione `adaptive_agents=True` à composição
que já tem `enable_agent_profiles=True`, workspace e diálogo adaptativo.
Veja os [exemplos de configuração dos motores](agent-providers.md#inicialização-opcional).
Grupos, delegações, revisões e devoluções continuam no fluxo anterior.

Depois do pareamento, abra a conversa em **Meus agentes**. Quando o catálogo
já forneceu destinos, após uma alteração confirmada que omita esses dados,
o painel adaptativo consulta o catálogo uma vez por GET se a sessão estiver
livre. Isso não repete a alteração nem reaproveita o saldo anterior. Em caso
de falha, use **Atualizar agentes**. Confira nome e motor antes de enviar.
A opção para exigir
todos os relatórios só aparece com a conversa identificada, agente ativo e
destino indicado como configurado. Se faltar, atualize o catálogo e confira
o destino; não envie como pedido aberto se a cobertura for obrigatória.
O marcador HTML `data-adaptive-agents="true"` informa a configuração do host;
não é uma autorização. Sem o marcador, o navegador não oferece essa escolha
para agentes.

## Fluxo e limites

- O host vincula cada ticket adaptativo ao turno antes de enviar o
  contrato ao Core. Continuam obrigatórios o consentimento explícito ao emitir
  e ao enviar, o vínculo com a sessão, os limites do perfil e a política do Core.
  O navegador não configura a opção, não seleciona arquivos e não concede acesso.
- O pedido continua aberto por padrão: ter um catálogo autorizado **não**
  obriga a consultar todos os itens. Nos dois chats v2 há uma escolha por
  pergunta para exigir todos os relatórios já admitidos pelo perfil do destino.
  Sem marcar, ainda pode haver leitura autorizada. O navegador envia
  `coverage: "all_authorized"` com `consent: true`
  tanto em `POST /api/dialogue-tickets` quanto em `POST /api/dialogue`.
  A escolha não admite nomes, caminhos, listas ou IDs. O host fixa o conjunto
  ao emitir o ticket e rejeita mudanças no perfil ou na escolha antes de enviar.
  Em conversa privada, vale o catálogo do agente, nunca a soma dos catálogos.
  Essa opção não é aceita em v1 nem em grupo.
  Na chamada Python direta, somente o host pode fixar
  obrigações no ticket com `issue_dialogue_ticket(owner, consent=True,
  required_reports=("a", "b"))`. O conjunto não concede permissões nem é
  deduzido por vocabulário. O serviço não confirma a verdade de cada conclusão.
- O esquema `jarvis-local-dialogue-tools-v2` conserva os sete campos da união
  anterior. Para relatórios usa a intenção real `general_assistance`, sem
  reinterpretar a v1. `status=completed` no envelope indica que o ticket já
  tem resultado; a entrega é determinada por `dialogue_tools_status`.
  Uma entrega `partial` tem código `report_gap`, indicação de lacuna e somente
  trechos verificados. Não é narrada e não é uma conclusão da tarefa.
- Um resultado não completo após consumir uma proposta, inclusive uma parcial,
  interrompe o perfil usado. Isso afeta também outros chats que usam o mesmo
  perfil. Não há repetição, recomposição por IA ou renovação de autorização.
- O histórico reconstrói a versão pelo evento de admissão do Core. Em v2,
  confere a autorização e a observação de cada fonte citada, por impressão
  digital vinculada à requisição e à sessão. Não reabre arquivos, reativa
  tickets ou autoriza efeitos. Os resumos não são assinaturas contra quem
  tenha escrita no banco nem reconstituem nomes de fontes ausentes.

## Verificação e retorno

### Alternativa V5.1: Qwen local (não habilitada por padrão)

Exemplo PowerShell com servidor Ollama e modelo já instalados, arquivos
sintéticos sob controle do operador. Substitua os caminhos por dois arquivos
de texto absolutos aceitos pelo leitor. Não use dados pessoais no piloto.

```powershell
python -m apps.jarvis_api --authorized --enable-adaptive-dialogue --enable-local-dialogue --acknowledge-local-egress --local-turns 6 --local-report documentation C:\Lab\a.txt --local-report observability C:\Lab\b.txt
```

Esse exemplo habilita somente o chat pessoal. O processo aceita um ou dois
relatórios, orçamento de 1 a 64 propostas, histórico do Core e prazo de 85 s
do loop; até duas leituras e três propostas por pergunta. Mesmo uma falha pode consumir a
reserva e parar o perfil. Não há repetição automática. Sem workspace
explícito, inicia em um runtime novo. Para abrir uma conversa anterior,
use o mesmo `--conversation-workspace` absoluto de teste nas duas sessões,
com novo pareamento. A abertura não restaura a autorização de um ticket.

Destino fixo: `127.0.0.1:11434/v1/chat/completions`, modelo
`qwen3:4b-instruct`, temperatura zero, até 384 tokens por proposta. Não
inicia o servidor nem baixa modelos. Loopback não impede encaminhamento
pelo serviço local. Confirme o servidor antes de autorizar. Sem alternar
para OAuth ou outro serviço em caso de erro. Para voltar, encerre e suba
sem as opções locais nem o modo adaptativo, preservando o workspace.
O código e a conta de pareamento não são provas de identidade humana.

### Verificação sem contas e retorno

`python -B -m pytest tests/integration/test_adaptive_web.py tests/integration/test_web_report_coverage.py` usa Core, SQLite,
HTTP local, fontes sintéticas e provedor injetado, sem conta, TTS ou modelo
real. Para conferir também os agentes, inclua no comando
`tests/integration/test_adaptive_agent_startup.py`,
`tests/integration/test_private_adaptive_agents.py` e
`tests/integration/test_private_agent_adaptive_history.py`.
Esses testes não comprovam acesso a uma conta ou qualidade de modelo.

Para desativar a v2 só nos agentes, reinicie sem
`--enable-adaptive-agents` e faça novo pareamento. Para voltar à v1 também no
chat pessoal nativo, retire ainda `--enable-adaptive-dialogue`. Preserve os
bancos. Mantenha o leitor v2 para abrir entradas já produzidas com essa versão;
um binário anterior não entende o novo formato.
