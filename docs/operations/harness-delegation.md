# Revisão única de uma resposta de grupo

Extensão opcional do host local via `AnalysisService.group_send`. Não existe
seleção automática de revisor, novo endpoint, autorização pelo texto do modelo,
VM ou concessão de acesso. A UI e o HTTP mantêm o contrato anterior.

## Uso

Com grupo, sessão e perfil já autorizados, o host guarda uma chave aleatória
por **pedido humano de revisão**, por exemplo `uuid4().hex`. Nunca derive a
chave da mensagem privada nem peça ao modelo para escolhê-la. Exemplo após
os dois consentimentos e escolha explícita da resposta e do revisor:

```python
run = service.group_send(
    identity, group_id, content="Quais pontos da resposta anterior precisam de confirmação?",
    recipient_ids=[reviewer_id], consent=True, parent_message_id=reply_id,
    delegation_consent=True, review_key=saved_review_key,
)
receipt = service.group_run(identity, run["run_id"])
```

O revisor recebe a instrução, seu papel e somente o texto público selecionado
como contexto de par sem autoridade. Não recebe o histórico adicional do grupo
nem ferramentas. O Core preserva governança, síntese, gravação e verificação da
resposta. O perfil não muda e a reserva de **uma** chamada de aplicação usa o
mesmo saldo do host. Não é limite de requisições internas do provedor. Se a
instrução exigir uma análise que o perfil restrito não admite, a revisão pode
falhar; não há troca automática para um modo mais permissivo.

## Confirmação perdida e rollback

- Chave: 32 dígitos hexadecimais minúsculos, única por workspace. O hash
  com domínio próprio identifica a execução no registro existente. Sem novo
  banco, migração, cópia de histórico ou gravação da chave bruta.
- Durante outra execução, consulte o status ou aguarde a liberação do Core.
  Após reinício, pareie normalmente. Reenviar a mesma chave e os mesmos dados
  com consentimento devolve o registro sem nova inferência. Grupo, destinatário,
  origem ou texto divergente não podem reutilizar a chave.
- Execução interrompida sem conclusão fica `unknown`; cancelada ou falha não é
  repetida. A chave não dá acesso nem recupera permissões revogadas. Um novo
  pedido intencional exige nova chave. Não há garantia de execução única entre
  workspaces, chaves diferentes ou após perda do banco.
- Para desativar, pare de criar revisões com chave. Mantenha a consulta por
  identificador; não reenvie o trabalho como delegação comum. Nenhuma remoção
  de histórico é necessária.

Regressão: `python -B -m pytest tests/integration/test_group_chat_review_once.py`.
Usa Core, SQLite e serviço reais com transporte de inferência sintético.
Valida o isolamento do contexto entregue, não a qualidade de um modelo real.
