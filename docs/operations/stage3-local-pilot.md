# Etapa 3 do piloto de leitura — recorte local

Recorte experimental sobre a composição de bancada da etapa 2, não
habilitado por padrão e não promovido. PR #4 continua direção documental.
Binding e WAV não fazem parte deste recorte.

O host confiável declara `required_report_ids` em um
`ReportCoverageContract` da sessão e do pedido. O catálogo permanece
somente lista de acesso. A declaração não autoriza leitura, não é
enviada ao modelo e não se aplica a outros pedidos/sessões. Sem
contrato aplicável, o piloto não inventa fontes obrigatórias.

Uma conclusão com manifesto precisa de citação literal para cada fonte
requerida, validada contra observações autorizadas. Se faltarem fontes
e houver evidência útil, o Core emite `partial` com a lacuna e trechos
verificados, sem reproduzir uma conclusão contraditória do modelo.
Sem evidência ou após cancelamento/expiração não há entrega concluída.
Isso verifica cobertura; uma citação não prova a correção de todo o
raciocínio. Nenhuma mudança em autorização, escrita ou política externa.

O experimento da etapa 4 separa `prefetch_declared_reports` da reserva
de 60 s. Com a antecipação comum, ambos os braços leem apenas fontes
declaradas e autorizadas e usam o mesmo esquema de resposta final. A
flag `reserve_final_synthesis` encurta somente a janela de leitura.
O limite é cooperativo e não garante que o modelo finalize. As duas
opções são desligadas por padrão e não fazem parte do recorte de cobertura.

Para voltar ao comportamento anterior, omita a declaração de fontes e
deixe desativadas as opções de experimento. Nenhuma migração é necessária.
