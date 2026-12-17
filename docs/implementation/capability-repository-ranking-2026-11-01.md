# Ranking de referências por capacidade do JARVIS

Data da revisão: **2026-11-01**. Natureza: pesquisa documental e inspeção
estática; não é benchmark nem nova integração. Este mapa complementa a
[ordem de absorção](../architecture/technology-absorption-order.md) e alimenta a
[fila única](execution-backlog.md); não abre uma fila paralela de implantação.
Classificação: **usar como referência**, com recortes candidatos a **absorver
depois**, condicionados aos aceites abaixo.

## Adendo de código — MiroFish — 2026-11-04

[Estudo pinado](mirofish-assessment-2026-11-04.md): E2, sem execução ou benchmark.
Bom candidato para a capacidade específica de simulação de cenários/personas,
não um novo vencedor geral de harness, memória ou agentes operacionais. Recortes
mais úteis para investigar: reconciliação de efeito externo incerto, barreiras
de ingestão antes da síntese e resultados de ferramentas separados da prosa.
AGPL-3.0 e dependência de Zep Cloud precisam avaliação antes de reuso de código.
Mantém a prioridade de conversa/ferramentas/voz; nenhum componente foi integrado.

## Decisão executiva

Não existe um repositório vencedor para todas as capacidades. O melhor próximo
investimento é melhorar a experiência em torno da composição já demonstrada:
**Core + Codex nativo + ferramentas e memória canônicas + conversa legível**.
Copiar outro agente inteiro agora repetiria autoridade, contexto e estado.

Ordem recomendada para as próximas análises aplicadas:

1. **Conversa e motor:** Codex nativo; Hermes para contexto/skills, não outro Core.
2. **Chat de produto:** padrões de assistant-ui e CopilotKit; conservar o visual
   cinematográfico e a implementação atual enquanto a adaptação pequena bastar.
3. **Voz:** otimizar o caminho Qwen já existente; estudar player do OpenMausBot e
   Voicebox; Pipecat entra para transporte/turnos, não para resolver timbre.
4. **Memória relevante:** comparar ranking lexical atual com uma projeção
   FTS/RRF inspirada no ai-memory, mantendo uma única memória canônica.
5. **Agentes/grupos:** OpenMausBot para componentes; CopilotKit para grants e
   handoffs; Nightly para UX/filas, condicionado aos termos não comerciais.
6. **Browser e análise de software:** Browser Use e REA como especialistas
   subordinados. Graphify permanece complemento experimental de navegação.
7. **Evolução:** método contrastivo do Harness², depois de medir tarefas úteis.
   Nenhuma promoção automática, autoedição de política ou concessão de autoridade.

Essa ordem é uma **inferência de engenharia para o nosso estado**, não um ranking
mundial de qualidade dos projetos. Licença permissiva reduz atrito, mas não
prova qualidade; popularidade, demos e números upstream não pontuam desempenho
local. Não há estimativa defensável de dias sem delimitar cada slice.

## Critério e leitura da evidência

Cada escolha considera aderência à lacuna atual, menor superfície de adaptação,
compatibilidade com Windows/hardware, manutenção, licença e evidência existente.
Custos abaixo são estimativas qualitativas: **baixo** para mecanismo localizado,
**médio** para adapter com lifecycle/contratos, **alto** para novo runtime ou
substrato operacional. Não representam orçamento aprovado.

- **E1 — local executado:** o runbook registra execução delimitada no JARVIS.
- **E2 — código inspecionado:** componente ou pin examinado, sem prova equivalente
  ponta a ponta neste host.
- **E3 — fonte primária consultada:** README/docs/licença; candidato ainda exige
  inspeção de implementação e versão antes de copiar.

Os runbooks recentes prevalecem sobre conclusões históricas. A
[prova nativa Web](../operations/codex-native-integration-2026-10-30.md) passou
em 31/10 no recorte de relatórios sintéticos, duas interações e controle sem
histórico. As nove reservas estão encerradas; isso não autoriza nova campanha,
chat irrestrito, voz fluida ou alegação de superioridade sobre Hermes.
O estudo antigo de 20/10 que ainda dizia “memória não comprovada” deve ser lido
no contexto daquela campanha, não como negação do recorte posterior.

## Ranking por capacidade

Os números valem **dentro de cada linha**, para decidir o próximo estudo ou
experimento; não significam que todos os candidatos serão instalados.

| Capacidade / lacuna | 1º | 2º | 3º / reserva | O que agregar sem duplicar o Core |
| --- | --- | --- | --- | --- |
| Motor nativo e continuidade | Codex App Server | Hermes | OpenCode | Lifecycle, eventos e falhas tipadas; ferramenta e memória continuam no JARVIS |
| Chat legível no visual aprovado | assistant-ui | CopilotKit OpenBot | OpenMausBot | Thread, composer, estados acessíveis e detalhes expansíveis, sem trocar o design pela UI do fornecedor |
| Contexto e memória procedural | Hermes | ai-memory | Letta, estudo anterior | Skills versionadas e seleção/reidratação; histórico não vira instrução ou permissão |
| Recuperação de memória relevante | ai-memory | Hermes | Mem0, estudo anterior | FTS/RRF, proveniência, escopo e correções; não criar segunda fonte factual |
| Clonagem PT-BR no laboratório atual | Qwen3-TTS | Chatterbox Multilingual/PT-BR | Fish S2-Pro; Drama 3 depois | Reusar referência/transcrição e R0; comparar semelhança e latência separadamente |
| Curadoria e operação de takes | Voicebox | VoiceStudio | Ferramentas locais já existentes | Perfis, referências, comparação e segmentação; interface nova não melhora o modelo por si |
| Fluidez de áudio / interrupção | OpenMausBot, player | Pipecat | Transporte WebRTC a avaliar | Fila, cancelamento, VAD e barge-in com eco/consentimento; não prometer full duplex por ter waveform |
| Agentes persistentes e grupos | OpenMausBot | CopilotKit OpenBot | Nightly OpenBot | Papéis/modelos, handoff e resultados vinculados; uma autoridade para dispatch |
| UX de sessões e filas | Nightly OpenBot, referência | OpenMausBot | CopilotKit OpenBot | Dono da tarefa, fila visível, interrupção/retomada e reconciliação de resultado incerto |
| Browser controlado | Browser Use | OpenMausBot, referência | Nightly, referência | Operador especializado, seleção de perfil, takeover e leitura antes de escrita |
| Coding especializado | Codex | OpenCode | OpenHands, estudo anterior | Sandbox/patch/testes/retomada por tarefa; nenhuma edição no projeto real sem autorização |
| Engenharia reversa | REA, fork escolhido | Fontes + busca estática | Graphify para relações de código | Evidência vinculada ao alvo, cobertura e limites; não executar setup genérico no host |
| Navegação estrutural no código | rg/leitura atual, baseline | Graphify AST-only | REA por família de alvo | Ponteiros conferidos e direção de chamadas; grafo não vira verdade canônica |
| Provedores e modelos locais | Ollama + adapters atuais | LiteLLM, candidato | OmniRoute, estudo pendente de pin | Modelos/capabilities explícitos, sem fallback/retry ou acesso à conta implícitos |
| MCP e integrações | SDK oficial MCP da linguagem | Browser Use/REA, ferramentas específicas | OpenBots como referência | Descoberta e transporte separados da autorização efetiva do Core |
| Retomada durável | Runtime nativo atual, baseline | LangGraph, estudo anterior | Mastra, estudo anterior | Comparar crash/restart, replay e efeito externo incerto antes de substituir o que existe |
| Avaliação e autoevolução | Corpus/comparador JARVIS, baseline | Harness², método | DSPy, estudo anterior | Contraste baseline/candidato, transferência e rollback; não aceitar melhoria por autoavaliação apenas |
| Mobile e canais | Contratos/Web responsiva atuais | Hermes, canais | OpenClaw, estudo anterior | Uma sessão/proveniência coerente entre superfícies; nenhum novo app mobile integrado por este estudo |

## Quinze candidatos principais: recorte e próximo aceite

### 1. Codex nativo — motor e lifecycle

**E1; custo médio.** Manter a composição já demonstrada e estudar eventos de
progresso/interrupção. A documentação oficial posiciona App Server para integrar
conversas, eventos e aprovações em produtos; isso não transfere regras de negócio
ao fornecedor. [Documentação oficial](https://developers.openai.com/blog/codex-as-a-platform).

Próximo aceite: mesma tarefa com resposta legível, histórico/ferramentas intactos,
falha/cancelamento sem reenvio e medição do tempo até conteúdo útil. Não confundir
stream de proposta com síntese final aprovada. Reutilizar o processo/port oficial
é preferível a reimplementar OAuth. Binário instalado e clone fonte têm pins
distintos; a fonte clonada não atesta equivalência ao executável.

### 2. Hermes Agent — contexto, skills e canais

**E1 para fatia adaptada; E2/E3 para o restante; custo médio.** Estudar seleção
cross-session, skills e isolamento de delegação. O projeto documenta memória
procedural, busca de sessões, vários providers e canais.
[Fonte primária](https://github.com/NousResearch/hermes-agent/blob/main/README.md).

Já existe [replay adaptado](../operations/hermes-context-comparison-2026-10-20.md);
não atribuir seu resultado ao runtime Hermes completo. Próximo aceite: pequena
fatia de contexto comparada no mesmo corpus/modelo, incluindo correção e
abstinência; nenhuma migração de contas, runtime ou autoridade por conveniência.

### 3. OpenMausBot — componentes operacionais

**E1 para protocolo adaptado; E2 para drivers/player; custo médio.** Priorizar
fila de fala/cancelamento e eventos de drivers já analisados, antes de copiar
UI, VM ou plataforma. A [comparação existente](agent-workspaces-comparison-2026-10-27.md)
identifica os arquivos concretos. Próximo aceite: fala obsoleta nunca reaparece
após cancelamento/troca de turno e o texto continua vinculado à final canônica.

O núcleo é Apache-2.0, mas `enterprise/` tem termos próprios. Não tratar toda a
árvore como Apache. [Fronteira de licença](https://github.com/milind-soni/OpenMausBot/blob/main/LICENSING.md).

### 4. CopilotKit OpenBot — chat, grants e handoff

**E2/E3; custo médio para padrão, alto para plataforma.** Comparar componentes
AG-UI e passagem explícita de tarefa/constraints. O projeto é um template beta,
não pacote operacional pronto; o modo single-user inicial não é autorização
adequada a uma implantação multiusuário.
[README](https://github.com/CopilotKit/OpenBot/blob/main/README.md).

Próximo aceite: handoff permitido e proibido com auditoria, limite de hops e
zero efeitos na recusa. Não introduzir PostgreSQL/Docker/Intelligence apenas
para melhorar a aparência do chat. MIT do repo não cobre serviços ou todas as
dependências. [Licença](https://github.com/CopilotKit/OpenBot/blob/main/LICENSE).

### 5. Nightly OpenBot — sessões, filas e workspace

**E2/E3; custo baixo como referência, alto como plataforma.** Estudar sessão
persistente e contexto ao trocar motor, sem copiar o histórico como fonte de
autoridade. [Projeto correto](https://github.com/nightly-labs/openbot).

Próximo aceite: tarefa com proprietário, cancelamento e resultado incerto após
restart, sem repetição silenciosa. A licença consultada é **PolyForm
Noncommercial 1.0.0**; não presumir elegibilidade comercial. Referência visual
e eventual incorporação de código são decisões diferentes.
[Licença](https://github.com/nightly-labs/openbot/blob/main/LICENSE).

### 6. ai-memory — recuperar melhor, sem outro store canônico

**E2; custo médio.** FTS/RRF, brief em camadas e proveniência são os primeiros
recortes. O [estudo fixado](ai-memory-assessment-2026-10-20.md) já identifica
efeitos de busca, escopo e limites do backup; o
[README atual](https://github.com/akitaonrails/ai-memory/blob/main/README.md)
continua sendo declaração do autor, não reprodução local.

Próximo aceite: índice descartável derivado do canônico versus janela/lexical
atual; Recall@k/MRR mais resposta correta, correção, frescor e zero vazamento
entre sujeitos. Sem hooks/backfill sobre chats reais ou embeddings baixados
automaticamente. MIT no pin inspecionado; não reusar o servidor inteiro só para
um algoritmo de ranking.

### 7. Browser Use — operador de navegador

**E2/E3; custo alto operacional.** Candidato principal para um especialista de
browser, não substituto do loop principal. O projeto oferece agente local e
serviços cloud separados; produto cloud e código MIT não são a mesma licença,
superfície ou orçamento. [README](https://github.com/browser-use/browser-use/blob/main/README.md).

Próximo aceite: site fixture local, leitura/navegação com perfil isolado e
takeover; ação escrita exige aprovação própria. Medir falhas, prompt injection,
foco/aba e saída da allowlist antes de admitir contas reais. Não importar
CAPTCHA/proxy/stealth por estar no catálogo upstream.

### 8. REA — investigação, não cérebro

**E1 no slice estático; custo médio por família.** Manter o fork solicitado e
o [runbook](../operations/rea-static-evidence-and-local-phase-timing.md).
A execução estática já observada é diferente de dispatch governado no loop;
Ghidra/IDA instalados não demonstram esse dispatch.
[Fork escolhido](https://github.com/vthamada/rea/tree/00a055be0fad728e1ba183c8de968d5538ba11ef).

Próximo aceite: uma família/alvo autorizado, política pré-I/O, limites,
cancelamento e recibo com cobertura/limitações. Não substituir pelo upstream
latest nem executar binário desconhecido apenas para estudar outra UI. MIT no
pin; Ghidra/IDA/Hopper e alvos têm requisitos/termos separados.

### 9. Graphify — sidecar de navegação

**E1 limitado; custo baixo/médio.** O [experimento AST-only](graphify-code-only-experiment-2026-10-29.md)
não mostrou superioridade geral sobre rg: termos técnicos localizaram 10/10
fontes, PT-BR 9/10 e houve limite na direção caller/callee. Não promover grafo a
memória factual nem extrapolar redução de tokens divulgada pelo autor.
[README atual](https://github.com/Graphify-Labs/graphify/blob/main/README.md).

Próximo aceite somente se uma tarefa real pedir relações difíceis de localizar:
origem/direção correta, custo total e corpus maior. O pin local é o wheel
`graphifyy 0.9.97`, não a branch atual; sem documentos multimodais ou chamadas a
modelos nesta absorção.

### 10. Harness² — método de melhoria comparativa

**E2; custo alto para executar framework.** Aproveitar contraste entre
execuções/propostas e condição de transferência. Não adotar autoedição de
guardrails nem tratar seleção como vitória comprovada.
[README](https://github.com/google-research/harness2/blob/main/README.md),
[análise fixada e riscos](harness2-assessment-2026-10-20.md).

Próximo aceite: uma mudança mínima com baseline elegível, mesma tarefa/ambiente,
todos os custos contados, possibilidade de rejeitar todas as candidatas e prova
em tarefa distinta. Apache-2.0 do núcleo não cobre automaticamente datasets;
o estudo anterior registra termos adicionais. Nenhum executor externo foi
rodado por esta revisão.

### 11. OpenCode — alternativa de coding e fronteiras de agentes

**E2/E3; custo alto como motor, baixo como referência.** Separação entre modo
build e plan e subagente de pesquisa é útil para desenho de responsabilidades.
[README oficial](https://github.com/anomalyco/opencode/blob/dev/README.md).

Próximo aceite: mesmo patch fixture, leitura/edição/autorização explícitas e
restart, sem importar automaticamente provider ou conta. Não adicionar mais um
motor no caminho crítico antes de resolver utilidade/latência do atual. MIT no
clone local; disponibilidade do serviço/modelo continua separada.

### 12. Qwen3-TTS — otimizar o baseline vocal existente

**E1 no laboratório; custo médio/alto no hardware registrado.** Primeiro
condicionamento reaproveitável, processo residente controlado e medição por
etapa, preservando L02 e R0 como controles. Não trocar referência, quantização
e decoding simultaneamente. A família oferece Base para clonagem e variantes
CustomVoice/VoiceDesign diferentes; não são intercambiáveis.
[Modelo/API](https://github.com/QwenLM/Qwen3-TTS/blob/main/README.md).

Próximo aceite: comparação cega de semelhança/naturalidade/PT-BR mais primeiro
áudio, RTF, RAM/VRAM e cancelamento. “Streaming” no paper não prova que a API
instalada devolve PCM incremental neste Windows. Código Apache-2.0;
pesos/runtime/quantização exigem pins e revisão próprios.
[Licença](https://github.com/QwenLM/Qwen3-TTS/blob/main/LICENSE).

### 13. Chatterbox — controle PT-BR independente

**E1 no laboratório; custo médio.** Usar Multilingual/PT-BR como comparação,
não assumir que Turbo/Nano em inglês substituem o modelo português. O upstream
separa essas famílias. [README](https://github.com/resemble-ai/chatterbox/blob/master/README.md).

Próximo aceite: mesmos recorte/texto/roteiros, identidade, omissões/repetições e
latência medidas; manter watermark e sem fallback silencioso. Código MIT, mas
verificar pesos específicos e condições antes da distribuição.
[Licença](https://github.com/resemble-ai/chatterbox/blob/master/LICENSE).
“Chatterbox-TTS Fork” sem URL continua ambíguo; não atribuir melhorias a fork
não identificado.

### 14. Fish Speech — S2-Pro / Drama 3

**E3; custo alto.** É candidato para qualidade/prosódia, não substituição já
demonstrada. O README distingue S2-Pro 4B e Drama 3 35B-A3B; parâmetros ativos
por token não equivalem ao footprint dos pesos em memória. Não cabe inferir
viabilidade na GPU registrada apenas pelo “3B ativo”.
[Modelos](https://github.com/fishaudio/fish-speech/blob/main/README.md).

Próximo aceite: revisão do modelo/termos exatos, estimativa de recursos e só
depois A/B autorizado. Código/pesos publicados não são MIT: a licença Community
atual tem condições próprias e o README ressalva S2-Pro sob Research License.
Não converter esta leitura em autorização comercial ou download.
[Termos publicados](https://github.com/fishaudio/fish-speech/blob/main/LICENSE).

### 15. Voicebox — bancada e ponte de voz

**E3; custo médio.** O link `voicebox.sh` aponta para **jamiepine/voicebox**.
O valor mais imediato é estudar perfis, segmentação e API/MCP de voz, não
instalar outra UI esperando melhorar identidade vocal. Qwen3-TTS é um dos
motores listados; **não foi identificada uma família separada “Queen TTS”**
nas fontes consultadas. [Projeto](https://github.com/jamiepine/voicebox),
[site de origem](https://voicebox.sh/).

Próximo aceite: um adapter local sem persona/rewrite oculto, áudio do mesmo
texto aprovado pelo Core, erro/cancelamento preservando texto e zero troca
automática de motor. App MIT, modelos com termos separados.
[Licença do app](https://github.com/jamiepine/voicebox/blob/main/LICENSE).
Esse projeto não é o VoiceStudio de debpalash.

## Complementos selecionados, sem nova instalação

| Referência | Posição / lacuna | Experimento antes de adotar |
| --- | --- | --- |
| [assistant-ui](https://github.com/assistant-ui/assistant-ui) | 1º para estudar componentes de chat; E3, React/TypeScript, não compatibilidade direta com nossa UI sem framework | Avaliar thread, acessibilidade, scroll e composer; adaptar padrões primeiro. Sem impor migração React para um slice pequeno; licença/pin de código ainda por conferir |
| [Pipecat](https://github.com/pipecat-ai/pipecat) | 2º para pipeline de voz; E3, não motor de clonagem | Loop fixture de interrupção/VAD/eco e consentimento antes de áudio real. Definir fronteira que não duplique memória/loop; licença/pin ainda por conferir |
| [VoiceStudio](https://github.com/debpalash/VoiceStudio) | 2º para curadoria de takes; E2 no estudo anterior | Comparar referências e runtimes sem importar app inteiro; [AGPL-3.0-only do app](https://github.com/debpalash/VoiceStudio/blob/main/LICENSE-NOTICE.md), pesos/tokenizers separados; [análise](../operations/voicestudio-cloning-assessment-2026-10-17.md) |
| [Ollama](https://github.com/ollama/ollama) | 1º caminho local já existente, não prova de que qualquer modelo segue o protocolo | Mesmo corpus de ferramentas/memória, orçamento/recursos e sem fallback remoto; inferência local não elimina erros de modelo |
| [LiteLLM](https://docs.litellm.ai/docs/) | 2º para uniformização de providers; E3, novo proxy pode ser custo desnecessário | Provider opt-in específico, streaming/tool schema e contabilidade. Desligar retries/fallbacks implícitos incompatíveis; não presumir que OAuth equivale à API paga |
| [MCP oficial](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture) | 1º contrato para integrações; protocolo, não agente concorrente | Versão negociada, allowlist, prazo, cancelamento, identidade e autorização separadas da descoberta; fixar SDK/licença antes de copiar |

Letta, Mem0, LangGraph, Mastra, DSPy, OpenHands e OpenClaw continuam referências
dos [estudos existentes](../architecture/technology-capability-extraction-map.md),
sem nova alegação de atualidade de código ou benchmark nesta rodada. OmniRoute
está no catálogo local, mas não recebeu auditoria nova aqui. OpenRouter/Groq são
serviços/opções de transporte; precisam comparação de catálogo, privacidade,
latência e preço próprios, não um placar de repositórios.

**Memo** permanece nome ambíguo: a busca textual nos documentos operacionais,
arquiteturais e de implementação consultados não identificou um projeto único
com esse nome. Não o equiparar silenciosamente a Mem0 ou ai-memory. Muse/Manus,
Devin, Grok Bot e Maestri podem fornecer referências de produto; este mapa não
afirma que seu runtime completo esteja disponível como código aberto. O clone
público `anthropics/claude-code` contém documentação/plugins e termos próprios;
presença no GitHub não significa licença permissiva do agente inteiro.

## Proveniência local e limites de versão

Consulta read-only em 01/11: `git rev-parse HEAD`, origem e cabeçalho de licença
nos clones já presentes. Nenhum fetch, checkout, instalação, modelo, credencial
ou execução de projeto externo. **Um HEAD lido não atesta árvore limpa**, nem
revalida todos os arquivos de estudos anteriores. Arquivos só serão elegíveis
para reuso após pin/hash/licença exatos no experimento correspondente.

| Fonte local | HEAD observado | Licença lida / ressalva |
| --- | --- | --- |
| Hermes | `fcace146e9ec62a6455b5a0894f55e5298574903` | MIT; diferente do pin histórico de replay |
| Codex, fonte | `970111f6cb62cc02fe36a82ea7d71b37a2889c97` | Apache-2.0; binário do piloto é outro artefato pinado |
| CopilotKit OpenBot | `46642d6c91daa663bccff673595f4e12a419a496` | MIT; clone `repositories/openbot` é CopilotKit, não Nightly |
| OpenMausBot | `0d8eacc65cd3b783a0d28d019d39e6367780b911` | Apache-2.0 no núcleo; enterprise separado |
| Browser Use | `3df5806a0d097a1546d92c49bcf1b28c9972c3bd` | MIT |
| ai-memory | `148d9bf48a258c242a25fab0202f41d5eb882455` | MIT; estudo anterior fixou outra revisão |
| Harness² | `1cfe254e8d25b15f37048c3730134686abe60335` | Apache-2.0 no núcleo, terceiros/datasets separados |
| Qwen3-TTS | `022e286b98fbec7e1e916cb940cdf532cd9f488e` | Apache-2.0 do código; não pin dos pesos instalados |
| Chatterbox | `5de7a54aa4e5e2baadb0182dde554908b48b85c2` | MIT do código; modelo/pesos separados |
| OpenCode | `9cc9e58c73a13d0d5aa29300b401b29a9266dad8` | MIT |
| VoiceStudio | `76b6697506584f8d78cd6a56ca0be80174544413` | AGPL-3.0; não licença única dos pesos |
| REA, diretório original movido | `00a055be0fad728e1ba183c8de968d5538ba11ef` | MIT; origem `vthamada/rea`, não substituir upstream |

Nightly, Fish, Voicebox, assistant-ui e Pipecat foram consultados pela web;
**sem pin novo resolvido nesta revisão**. Links `main`/`dev`/`master` são
mutáveis e documentam o estudo, não autorizam cópia futura dessas branches.
Graphify usa a distribuição/hash já registrados no experimento de 29/10.
Nenhum hash de conta, caminho de credenciais ou conteúdo de áudio/chat entrou
neste documento.

## Regra de execução e promoção

Para cada vencedor proposto, usar o item existente da fila: tarefa real e
baseline -> componente mínimo e licença/pin -> teste negativo e ponta a ponta
-> comparação com custos completos -> revisão humana -> rollback. Uma proposta
pode ser rejeitada por custo/acoplamento sem significar que o projeto seja ruim.

O primeiro recorte continua sendo a conversa solicitada pelo operador. Ranking
é orientação de seleção; **não bloqueia a entrega com mais inventário**, não
promove readiness e não concede chamadas de modelo, login, gastos ou efeitos
externos. Esta frente documental não executou gate: a coordenação verifica o
estado integrado da rodada. Projetos, áudios aprovados e histórico dos chats
não foram alterados.
