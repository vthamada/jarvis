# Ambiente isolado por bot

O bot é uma identidade de aplicação: papel, sessão, memória autorizada e tarefas.
O ambiente executa apenas uma tarefa já admitida. Criar um bot não cria uma VM,
e entrar em um grupo não autoriza uso de computador, rede, arquivos ou contas.
Chat e leitura mediada pelo Core não precisam de um desktop dedicado.

## Contêiner ou VM?

| Ambiente | Quando usar | Limite |
| --- | --- | --- |
| Workspace lógico no JARVIS | Chat, memória, relatórios lidos pelo Core | Não isola execução arbitrária de código |
| Contêiner Linux descartável por tarefa/bot | Testes e ferramentas controladas sem GUI | O Docker Desktop para Linux roda em uma VM; seus contêineres não são VMs individuais |
| VM Windows/Linux com kernel próprio | Desktop, ferramentas de SO ou isolamento mais forte | Requer host, imagem, licenciamento e capacidade; não concede acesso ao host |
| VM descartável remota / microVM Linux | Quando o notebook não comportar o isolamento necessário | Requer decisão sobre provedor, custo, saída de dados e acesso; Firecracker usa Linux/KVM |

Fontes: [Docker Desktop/WSL2](https://docs.docker.com/desktop/features/wsl/),
[Hyper-V e edições Windows](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/install-hyper-v),
[Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/threat-protection/windows-sandbox/windows-sandbox-overview),
[Firecracker](https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md).
Windows Sandbox é descartável e não é um provisionador persistente de
computadores por bot; não depender de rede, clipboard ou pastas do host por padrão.

### O que os projetos de referência fazem

- [Grok Bot](https://docs.x.ai/grok-bot/teams-and-enterprises): os bots pessoais de
  um usuário compartilham uma microVM persistente e têm telas separadas; tela
  por bot não é isolamento de arquivos ou credenciais.
- [OpenMausBot Local VM](https://github.com/milind-soni/OpenMausBot/blob/main/apps/docs/content/docs/computers/local-vm.mdx):
  oferece desktops Linux em contêineres separados por bot sobre Docker/Podman.
  O padrão documentado por desktop é um limite de 4 GiB e duas CPUs. O estudo
  de código já registrou leases e disputa por assentos; ambos são relevantes
  mesmo sem importar o runtime. Separação de kernel por convidado é outro nível.
- [Dots](https://learn.chatgpt.com/docs/dots/computers-and-apps): associa a tarefa
  a um computador, que pode ser um ambiente em nuvem ou um dispositivo
  conectado. Isso não confirma VM própria por agente.

## Checagem local sem provisionamento

```powershell
python tools/bot_workspace_preflight.py linux_container --concurrent-bots 1
python tools/bot_workspace_preflight.py linux_desktop_container --concurrent-bots 2
python tools/bot_workspace_preflight.py hyperv_vm --concurrent-bots 2
python tools/bot_workspace_preflight.py virtualbox_vm --concurrent-bots 1
```

O diagnóstico consulta edição, serviço Hyper-V instalado, RAM disponível, espaço
na unidade do sistema e somente o pipe Linux local do Docker Desktop, com
timeout. Não inicia o Docker, não lê o inventário de imagens/contêineres, não usa
contexto remoto e não provisiona. Edição/acesso que não puder ser confirmado não
é convertido em disponibilidade. `candidate` indica margem estimada para
investigar, não capacidade de executar nem consentimento.
O perfil `virtualbox_vm` consulta somente metadados dos executáveis Oracle
no caminho padrão local; não chama VBoxManage, não consulta o Docker, não
inspeciona convidados e não confirma drivers ou capacidade de inicialização.
Para um convidado leve usa as mesmas estimativas iniciais que `hyperv_vm`;
não exige Hyper-V. Ausência, acesso inconclusivo ou recursos insuficientes
mantêm o resultado em `defer`.

Estimativas iniciais, não requisitos do fabricante nem benchmark: reserva de
2 GiB de RAM e 4 GiB no disco do sistema para o host, mais 512 MiB/1 GiB por
contêiner simples, 4 GiB/4 GiB por desktop em contêiner ou 2 GiB/8 GiB por VM
Linux leve de laboratório. Imagem, navegador,
sistema convidado e estado persistente podem exigir bem mais; o diagnóstico não
sabe se os dados do Docker estão em outro disco. Em 22/11/2026 o Windows informou
`CoreSingleLanguage` (Home), Hyper-V completo ausente, WSL2 instalado,
engine local Docker inacessível, cerca de 0,73–1,89 GiB de RAM disponível
nas medições e 2,06–2,10 GiB livres na unidade C. Os perfis resultaram em
`defer`. Não houve criação de VM/contêiner, download ou mudança no Windows.

## Decisão para este host: VirtualBox, somente quando houver margem

O diagnóstico não achou um executável VirtualBox utilizável nos locais consultados.
O arquivo de configuração e o disco de uma VM Linux antiga, por si sós, não
comprovam instalação funcional, imagem reproduzível nem autorização de reuso.
O Windows é Home, e o Hyper-V completo não está disponível. Na medição após a
limpeza, havia cerca de 1,6 GiB de RAM disponível para o host: abaixo da estimativa
de 4 GiB para um único convidado leve mais a reserva. Sem provisionamento.

Para o primeiro piloto local, é mais simples avaliar o VirtualBox nativo do
Windows do que trocar a edição do host ou migrar o Core. Uma imagem-base
imutável, com disco diferencial exclusivo por execução, evita manter cópias
integrais ou uma VM ligada por bot. Os deltas não isolam por si sós: iniciar
sem placa de rede, pastas compartilhadas, área de transferência, arrastar e
soltar ou USB; NAT padrão não equivale a isolamento do host. Provar a via de
entrada/saída sem montar o workspace nem expor contas ou históricos do host.

Se o notebook continuar sem margem, um host Linux separado com KVM pode
testar Firecracker, sem que o JARVIS importe outro Core ou mude a memória.
Essa opção exige decisão explícita sobre envio de dados, custo e operação.
Não há driver de hipervisor integrado nem prova física nestas checagens.

Referências do fabricante: [clones VirtualBox](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/working-with-vms.html),
[segurança e rede](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/Security.html),
[pastas compartilhadas](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/guestadditions.html).

## Próximo piloto de isolamento

1. Um bot só solicita uma tarefa conhecida. O Core registra bot, workspace,
   versão da política, entrada selecionada, prazo e autorização. A solicitação
   não contém shell livre ou configuração de hypervisor.
2. Um broker confiável, fora do convidado, associa a tarefa a um ambiente
   efêmero com imagem versionada, limites de recursos e identidade próprios.
   Começar com fixture benigna, sem rede, credenciais, socket Docker, pasta
   pessoal, repositório real ou histórico; dar ao convidado somente a cópia
   dos insumos sintéticos daquela execução.
3. Resultados voltam por uma interface estreita, validados antes de incorporar
   à resposta. O convidado não toca o banco canônico, não concede permissões
   e não herda tokens de outros bots. Separar logs internos de recibos ao usuário.
4. Demonstrar que A não lê o marcador de B, que o host não fica montado, que
   o prazo limita a execução e que a recuperação classifica um resultado
   incerto sem reexecutar a tarefa. Recolher os ambientes do próprio piloto;
   não apagar imagens, bancos ou workspaces preexistentes.

Não manter uma VM ligada para cada agente textual. A recomendação inicial é
uma fila de ambientes sob demanda, com um convidado ativo por vez neste host
quando houver margem. Uma VM dedicada a uma identidade só é necessária se a
tarefa exigir desktop/estado persistente e uma política própria de retenção.
