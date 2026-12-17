# Etapa 3 do piloto de leitura — recorte local

Recorte experimental sobre a composição de bancada da etapa 2, não
habilitado por padrão e não promovido. PR #4 continua direção documental.
Binding e WAV não fazem parte deste recorte.

O host confiável pode fornecer um `ReportCoverageContract` com
`request_id`, `session_id` e `required_report_ids`. Só a tarefa que
corresponde aos dois identificadores recebe a declaração. O catálogo
do leitor continua sendo apenas a lista de acesso. A declaração não
autoriza leitura e não é enviada ao modelo. Sem contrato aplicável,
a tarefa é aberta: nenhuma fonte vira obrigatória por estar no
catálogo, pelo texto do usuário ou por proposta do modelo.

Uma conclusão com manifesto precisa de citação literal para cada fonte
requerida, validada contra observações autorizadas. Se faltarem fontes
e houver evidência útil, o Core emite `partial` com a lacuna e trechos
verificados, sem reproduzir uma conclusão contraditória do modelo.
Sem evidência ou após cancelamento/expiração não há entrega concluída.
Isso verifica cobertura; uma citação não prova a correção de todo o
raciocínio. Nenhuma mudança em autorização, escrita ou política externa.

Para voltar ao comportamento anterior, omita a declaração de fontes e
deixe desativadas as opções de experimento. Nenhuma migração é necessária.
