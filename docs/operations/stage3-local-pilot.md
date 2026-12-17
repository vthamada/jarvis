# Etapa 3 do piloto de leitura — recorte local

Recorte experimental sobre a composição de bancada da etapa 2, não
habilitado por padrão e não promovido. PR #4 continua direção documental.
Binding e WAV não fazem parte deste recorte.

O host confiável pode declarar `required_report_ids` por operação do
piloto. O catálogo do leitor continua separado e é a única lista de
fontes admissíveis. A declaração não autoriza leitura, não é
enviada ao modelo e entra no vínculo imutável da operação. Ausência
(`None`) preserva o piloto anterior; tupla vazia não impõe fontes
obrigatórias a tarefas abertas. Não há heurística por palavra-chave.

Uma conclusão com manifesto precisa de citação literal para cada fonte
requerida, validada contra observações autorizadas. Se faltarem fontes
e houver evidência útil, o Core emite `partial` com a lacuna e trechos
verificados, sem reproduzir uma conclusão contraditória do modelo.
Sem evidência ou após cancelamento/expiração não há entrega concluída.
Isso verifica cobertura; uma citação não prova a correção de todo o
raciocínio. Nenhuma mudança em autorização, escrita ou política externa.

Para voltar ao comportamento anterior, omita a declaração de fontes e
deixe desativadas as opções de experimento. Nenhuma migração é necessária.
