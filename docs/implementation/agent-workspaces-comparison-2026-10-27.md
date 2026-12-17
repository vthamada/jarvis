# OpenBot Nightly, OpenBot CopilotKit e OpenMausBot — comparação

Data: 2026-10-27. Classificação: **usar como referência**, com candidatos a
experimento delimitado. Esta atualização registra o estudo solicitado pelo
operador; não instala produtos, promove capacidades ou altera a fila executável.

## Decisão para o JARVIS

- **OpenMausBot:** candidato preferencial para avaliar reuso de componentes de
  providers, colaboração e voz do núcleo aberto, condicionado a lacuna real,
  licença, acoplamento e comparação. Não incorporar o aplicativo inteiro.
- **OpenBot CopilotKit:** referência de autorização, auditoria, AG-UI e handoffs
  estruturados com limites. Não importar sua infraestrutura por padrão.
- **OpenBot Nightly:** referência de sessões, filas duráveis, contexto e tarefas
  com responsável. Sua licença atual não permite presumir reuso comercial.

Esta é uma recomendação de engenharia, não um placar de desempenho. O JARVIS
já possui adaptação opt-in de protocolo do OpenMausBot e replay Hermes; conferir
o [runbook de reuso nativo](../operations/native-tool-reuse-2026-10-25.md) antes
de duplicar componentes. Este estudo não altera o aceite desses experimentos.

## Alvos e limites da evidência

Foram consultados os três repositórios exatos, evitando confundir homônimos:

- [nightly-labs/openbot](https://github.com/nightly-labs/openbot);
- [CopilotKit/OpenBot](https://github.com/CopilotKit/OpenBot);
- [milind-soni/OpenMausBot](https://github.com/milind-soni/OpenMausBot).

A revisão comparativa leu README, documentação, licenças e arquivos selecionados
de código dos branches `main`. No CopilotKit, o comportamento foi avaliado
principalmente pela documentação de arquitetura/coworkers. Não houve instalação,
execução desses produtos, chamada a modelo, importação de contas ou benchmark.
Os links `main` são mutáveis: fixar commit, arquivos, licenças e dependências
antes de qualquer cópia. O [estudo de OpenMausBot de 20/10](openmausbot-assessment-2026-10-20.md)
mantém sua revisão fixada própria e não foi reclassificado retrospectivamente.

## Comparação por capacidade

| Projeto | Mecanismos relevantes | Limites para o JARVIS |
| --- | --- | --- |
| Nightly OpenBot | Agentes/workspaces individuais, filas persistentes, continuidade ao trocar provedor e canais com delegação | Referência de arquitetura; não um segundo cérebro/store; defaults e licença exigem atenção |
| CopilotKit OpenBot | Agentes AG-UI, gateway de ação, auditoria, grants e limites de handoff | Template alpha; PostgreSQL/Docker/Intelligence não se tornam requisitos do JARVIS |
| OpenMausBot | Drivers nativos e APIs compatíveis, perfis, canais, aprovações e fluxo de voz | Reuso seletivo do núcleo aberto, sem copiar enterprise, contas ou defaults permissivos |

Fontes: [Nightly README](https://github.com/nightly-labs/openbot/blob/main/README.md),
[CopilotKit README](https://github.com/CopilotKit/OpenBot/blob/main/README.md),
[coworkers](https://github.com/CopilotKit/OpenBot/blob/main/docs/coworkers.md),
[OpenMausBot README](https://github.com/milind-soni/OpenMausBot/blob/main/README.md).

### Nightly: sessões e execução durável

O [cliente Codex](https://github.com/nightly-labs/openbot/blob/main/src/backend/app-server-client.ts)
inicia App Server por stdio/JSONL e trata requests, interrupções e término do
processo. O [registro de providers](https://github.com/nightly-labs/openbot/blob/main/src/backend/provider-drivers.ts)
concentra diferenças de catálogo/autenticação. Isso é referência para uma
fronteira de motores, não prova de resolver o transporte OAuth do JARVIS.

O [catálogo sob demanda](https://github.com/nightly-labs/openbot/blob/main/src/backend/agent/tool-catalog.ts)
separa descoberta de esquemas da execução autorizada. A documentação de
[contexto/providers](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/providers.md)
distingue histórico da aplicação e sessão nativa; enviar instruções num teste
fake não prova que o modelo real as adotou. Essa distinção vale para nosso recall.

Nos [canais](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/channels-and-messaging.md),
IDs/revisões combatem duplicações e resultados incertos após reinício exigem
atenção. Não há promessa geral de exactly-once para efeitos externos.

### CopilotKit: autorização não pertence ao texto do modelo

A [arquitetura](https://github.com/CopilotKit/OpenBot/blob/main/docs/architecture.md)
descreve resolver alvo, avaliar política, registrar decisão e só então agir.
Handoffs estruturados carregam tarefa/restrições, enquanto identidade, destino e
limites são definidos pela plataforma. É referência para os contratos nativos,
não justificativa para substituir o Core ou a memória canônica.

O template começa com opções permissivas de política e modo single-user de
administrador. Ter um gateway não comprova configuração segura para dados reais.
A dependência de CopilotKit Intelligence e a operação de seus serviços precisam
de avaliação própria; MIT no repositório não elimina esses requisitos.

### OpenMausBot: componentes concretos para estudar

O [contrato dos drivers](https://github.com/milind-soni/OpenMausBot/blob/main/server/contracts.ts)
separa instâncias, eventos, continuação e pedidos de autorização. O
[driver Codex](https://github.com/milind-soni/OpenMausBot/blob/main/server/drivers/codex.ts)
usa App Server e trata conclusão/retomada/aprovações. Os
[engines configuráveis](https://github.com/milind-soni/OpenMausBot/blob/main/docs/custom-engines.md)
incluem ACP e endpoints compatíveis com OpenAI, inclusive locais; isso não
torna modelos sem tool support aptos a ferramentas.

A [seleção do respondente](https://github.com/milind-soni/OpenMausBot/blob/main/docs/decision-model.md)
tem orçamento curto e fallback para o líder. Não é um planejador autônomo que
executa todo o trabalho nem substitui grants ou síntese.

O [player atual](https://github.com/milind-soni/OpenMausBot/blob/main/src/lib/tts/index.ts)
tem fila de blocos, prefetch com janela de três e cancelamento contra fala
obsoleta. A [preparação de fala](https://github.com/milind-soni/OpenMausBot/blob/main/server/tts/speech-text.ts)
normaliza Markdown e pode encurtar o primeiro bloco. Adaptar linguagem/abreviações
ao PT-BR e medir pressão de hardware antes de reproduzir esses parâmetros.
São mecanismos de fluidez, não treino nem prova da qualidade de clonagem de voz.

O [guia atual de voz](https://github.com/milind-soni/OpenMausBot/blob/main/apps/docs/content/docs/features/voice-and-memory.mdx)
distingue fala local/por turnos e Live com API própria. Não usar o
[documento histórico](https://github.com/milind-soni/OpenMausBot/blob/main/docs/voice-mode.md)
para afirmar que o produto atual só oferece ElevenLabs ou half-duplex. Não há
prova de equivalência entre esse caminho e uma voz clonada PT-BR como o nosso R0.

## Licenças e defaults que não importar

| Projeto | Evidência consultada | Decisão documental |
| --- | --- | --- |
| Nightly | [PolyForm Noncommercial 1.0.0](https://github.com/nightly-labs/openbot/blob/main/LICENSE) | Não presumir licença permissiva nem autorização comercial; validar antes de copiar |
| CopilotKit | [MIT](https://github.com/CopilotKit/OpenBot/blob/main/LICENSE) | Preservar avisos; verificar também dependências/Intelligence |
| OpenMausBot | [Apache-2.0 e exceção enterprise](https://github.com/milind-soni/OpenMausBot/blob/main/LICENSING.md) | Reuso elegível por módulo do núcleo aberto, com proveniência; não importar enterprise |

O README Nightly alerta para `danger-full-access` e `approvalPolicy: never`.
Não adotar esses defaults. No OpenMausBot, a configuração do onboarding CLI é
documentada como texto claro; esconder chaves na UI não significa criptografia
em disco. Nenhum estudo concede acesso a credenciais ou dispensa governança.

## Candidatos aos aceites existentes, não nova fila

| Recorte existente | Experimento candidato | Aceite antes de promoção |
| --- | --- | --- |
| F01/F02 — conversa, ferramentas e memória | Comparar uma adaptação pequena de driver/protocolo com o baseline e reuso já existente | Duas interações úteis, fontes atuais, restart e controle sem histórico; falhas classificadas e sem inferências ocultas |
| F05/F06 — agentes, grupos e atividade | Responsável único, delegação identificada, fila/IDs e estados visíveis | Grants, isolamento, limites globais, cancelamento e nenhuma publicação/reexecução incerta |
| F07/F06 — voz e interface | Texto falável, bloco inicial curto, preparação limitada e cancelamento | Latência até primeiro áudio e pausas medidas, teste de eco/interrupção e revisão humana contra R0; nenhum ganho de timbre presumido |

Usar a [fila única](execution-backlog.md), o
[plano de agentes/grupos](persistent-agents-and-groups-plan-2026-10-24.md) e a
[direção de absorção](../architecture/technology-absorption-order.md).
Não abrir um item ready por projeto estudado nem substituir o WIP de conversa
útil. Antes do experimento: pin/licença, baseline, orçamento, evidência e rollback.
OAuth, API paga, downloads, modelos reais ou instalações precisam de autorização
própria; esta anotação não reutiliza cotas antigas nem desbloqueia MB236.
