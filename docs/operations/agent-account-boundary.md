# Limites de conta nos agentes nativos

Em um workspace novo, habilite o perfil de conversa correspondente antes de criar os agentes. O cadastro sem motor permanece apenas metadado. Não crie um agente offline esperando que o primeiro perfil que aparecer se torne automaticamente seu destino.

O host fixa a conta esperada para cada novo agente nativo. A tabela de metadados agent_routes contém o identificador aleatório do agente e um hash derivado do destino. Não contém token ou identificador da conta em claro. Não é criptografia do histórico nem autenticação de uma pessoa.

Depois de mudar a conta ou na ausência de prova do destino, o operador pareado pode consultar o histórico do workspace. Não pode continuar a conversa do agente no destino incompatível. Em grupos com destino nativo, a conferência vale inclusive para integrantes pausados. Consultar um recibo existente não repete a revisão. Não há transferência automática nem troca silenciosa de modelo.

Em caso de bloqueio, use o perfil original vinculado ou crie outro agente e grupo. Se o destino antigo jamais foi registrado, o histórico é somente para consulta. Para uma conversa pessoal antiga sem destino, inicie outra conversa. Uma interrupção entre o cadastro e a gravação do vínculo pode deixar metadados sem uso; não altere o banco para forçar uma associação.

A adição de agent_routes impede a abertura do catálogo por versões que não conhecem a tabela. Use um workspace novo no piloto, preserve o original e, se necessário, volte à cópia anterior com o workspace correspondente. Nenhuma migração automática.
