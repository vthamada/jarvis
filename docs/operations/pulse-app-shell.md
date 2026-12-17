# Pulse e App Shell

A interface local compartilha a barra lateral e o compositor do Pulse. Use Ctrl+K
para buscar nas conversas carregadas, grupos e agentes; Esc sai dos ajustes.
Os títulos vêm dos registros verificados da sessão, não de texto digitado
nem de outro workspace. Sem título disponível, a data e o código continuam úteis.

- A lista de modos vem do servidor após pareamento. A disponibilidade não autoriza
  inferência. Verifique destino e autorização a cada envio. Trocar de agente
  no grupo ou editar a mensagem limpa o consentimento anterior.
- O progresso via SSE representa fases do processamento, não tokens do modelo.
  Somente o envelope validado apresenta uma resposta final.
- Parar de aguardar interrompe a espera local. Solicitar cancelamento sinaliza o
  pedido ao servidor; não reverte ações. Consulte o resultado do mesmo ticket antes
  de cogitar novo envio. No grupo, Consultar novamente lê o histórico ou o recibo.
- Em caso de falha, registre apenas fase e código do erro, sem segredos, conteúdo
  ou títulos. Para reverter, use a cópia anterior sem importar dados de teste.

Validação: executar `python tools/engineering_gate.py --mode standard`. Conferir em
navegador pareado com dados sintéticos: ajustes, busca, largura de 320 e 390 px,
envio e retomada sem duplicação. A validação não pressupõe provedor real ou
microfone físico.
