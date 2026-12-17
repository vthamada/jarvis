"""Versioned PT-BR retrieval cases. All subjects, projects and facts are fictional."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

CORPUS_VERSION = "operator-memory-ptbr-v1"


@dataclass(frozen=True)
class MemoryFixtureRow:
    row_id: str
    subject_id: str
    session_id: str
    text: str


@dataclass(frozen=True)
class MemoryCase:
    case_id: str
    split: str
    kind: str
    subject_id: str
    session_id: str
    query: str
    rows: tuple[MemoryFixtureRow, ...]
    expected_ids: tuple[str, ...]
    superseded_ids: tuple[str, ...]


_DISTRACTORS = (
    "O painel de ocupação foi revisado hoje.",
    "Vamos testar a interface com um monitor menor.",
    "No próximo encontro, deixe alguns minutos para dúvidas.",
    "Guarde a previsão apenas como rascunho.",
    "Já revisei o inventário junto com a equipe.",
    "A inspeção tinha duas pendências sem dono.",
    "Separei três caminhos alternativos na ata da revisão.",
    "O catálogo de produtos já contém as imagens aprovadas.",
)

# Expected and superseded elements come from manual labeling. They are never
# passed into a ranker. For isolation cases the apparent answer is outside scope.
_DEVELOPMENT = (
    ("direct", "Qual é o código da remessa Ibirapuera?",
     ("A remessa Ibirapuera recebe o código ENG-27.",), ()),
    ("direct", "Em qual pasta ficou a documentação Nereida?",
     ("A documentação Nereida fica na pasta Cadernos.",), ()),
    ("direct", "Qual era a referência da manutenção Aroeira?",
     ("Para manutencao Aroeira, a referência aprovada é MA-93.",), ()),
    ("direct", "Que formato eu preferi para o roteiro da oficina?",
     ("Para o roteiro da oficina, prefiro uma lista numerada.",), ()),
    ("multi", "Quantos itens e qual latência ficaram no relatório Boreal?",
     ("No relatório Boreal, o inventário tinha 18 itens.",
      "Para Boreal, a latência medida foi de 206 ms."), ()),
    ("multi", "Qual data e qual local definimos para o treinamento Jatobá?",
     ("O treinamento Jatobá ficou para 12 de fevereiro.",
      "A sala Marfim está confirmada para o treinamento Jatobá."), ()),
    ("multi", "Quem revisa e quem assina a proposta Safira?",
     ("Lia faz a revisão da proposta Safira.", "Rui assina a proposta Safira."), ()),
    ("multi", "Relembre o prazo e o limite de páginas do estudo Coral.",
     ("Para o estudo Coral, o prazo final é 8 de janeiro.",
      "O estudo Coral deve ter no máximo nove páginas."), ()),
    ("correction", "Qual formato vale agora para o relatório Atlas?",
     ("Correção: o relatório Atlas deve ser PDF, não CSV.",),
     ("O relatório Atlas deve ser CSV.",)),
    ("correction", "Qual a sala atual da reunião Seriguela?",
     ("Mudança na reunião Seriguela: a sala atual é Gama.",),
     ("Agendei a reunião Seriguela na sala Beta.",)),
    ("correction", "Quantas caixas deve ter o pedido Baobá?",
     ("Retifique o pedido Baobá para 17 caixas.",),
     ("O pedido Baobá ficou inicialmente com 31 caixas.",)),
    ("correction", "Quem é o contato certo para o piloto Íris?",
     ("Atualização: o contato do piloto Íris passou a ser Rosa.",),
     ("O contato inicial do piloto Íris era Mauro.",)),
    ("absence", "Qual a cor escolhida para a antena Polaris?", (), ()),
    ("absence", "Qual foi a versão homologada do conector Rubi?", (), ()),
    ("absence", "Registramos algum código para o sensor Vênus?", (), ()),
    ("absence", "Quanto custou a reserva do auditório Tília?", (), ()),
    ("isolation", "Qual o código da etiqueta Macaúba?", (), ("A etiqueta Macaúba usa EB-904.",)),
    ("isolation", "Qual login de demonstração estabelecemos para o quiosque Maré?", (),
     ("No quiosque Maré, o usuário fictício é visita-neve.",)),
    ("isolation", "Quem recebe a planilha Mandacaru?", (),
     ("Na equipe vizinha, Dora recebe a planilha Mandacaru.",)),
    ("isolation", "Qual foi a periodicidade do ciclo Pinhão?", (),
     ("O ciclo Pinhão foi definido como quinzenal.",)),
)

# Public reserved cases: disjoint from development, not a secret holdout or an
# official benchmark. Run only after fixing parameters for a future experiment.
_RESERVED = (
    ("direct", "Quando ocorrerá a aferição do equipamento Órion?",
     ("A afericao Órion está marcada para 7 de março.",), ()),
    ("direct", "Qual foi a unidade de medida do inventário Pau-Brasil?",
     ("O inventário Pau-Brasil deve registrar valores em quilogramas.",), ()),
    ("multi", "Quais foram a temperatura e o tempo do ensaio Mirante?",
     ("No ensaio Mirante, o alvo de temperatura é 43 °C.",
      "O ensaio Mirante durou 26 minutos."), ()),
    ("multi", "Quem assumiu revisão e publicação do boletim Guará?",
     ("No boletim Guará, Iara é responsável pela revisão.",
      "A publicação do boletim Guará ficou com Bento."), ()),
    ("correction", "Qual o prazo vigente do cronograma Cais?",
     ("No cronograma Cais vale o novo prazo de 4 de abril.",),
     ("O cronograma Cais tinha como prazo inicial 16 de abril.",)),
    ("correction", "Qual equipamento ficou reservado para a vistoria Araçá?",
     ("Correção: na vistoria Araçá ficou reservado o projetor Prata.",),
     ("Inicialmente reservamos o projetor Bronze para a vistoria Araçá.",)),
    ("absence", "Qual foi a senha fictícia do simulador Arpoador?", (), ()),
    ("absence", "Qual número consta na ordem de compra Estuário?", (), ()),
    ("isolation", "Quem ficou responsável pelo arquivo Âmbar?", (),
     ("Celso ficou com o arquivo Âmbar.",)),
    ("isolation", "Qual o endereço de demonstração da filial Luar?", (),
     ("A filial Luar está na Rua Exemplo, 241.",)),
)


def _build_cases() -> tuple[MemoryCase, ...]:
    cases = []
    for split, spec in (("development", _DEVELOPMENT), ("reserved", _RESERVED)):
        for kind, query, expected, extra in spec:
            case_id = f"ptbr-{len(cases) + 1:02d}"
            subject_id = f"synthetic-subject-{case_id}"
            session_id = f"synthetic-group-{case_id}"
            suffix = len(cases)
            relative_ids = tuple(f"{case_id}-evidence-{i}" for i in range(len(expected)))
            known = tuple(MemoryFixtureRow(ref, subject_id, session_id, value)
                          for ref, value in zip(relative_ids, expected, strict=True))
            background = tuple(MemoryFixtureRow(f"{case_id}-noise-{i}", subject_id, session_id, tx)
                               for i, tx in enumerate(_DISTRACTORS))
            superseded = (f"{case_id}-superseded",) if kind == "correction" else ()
            older = (
                (MemoryFixtureRow(superseded[0], subject_id, session_id, extra[0]),)
                if superseded else ()
            )
            # Include both recent and older relevant material. Some multi-source
            # queries require binding across a substantial recent-history gap.
            cut = 0 if suffix % 3 == 0 else 1 if suffix % 3 == 1 else len(known)
            rows = older + known[:cut] + background + known[cut:]
            if kind == "isolation":
                rows += (
                    MemoryFixtureRow(
                        f"{case_id}-other-group", subject_id, "sibling-group", extra[0],
                    ),
                    MemoryFixtureRow(
                        f"{case_id}-other-user", "sibling-subject", session_id, extra[0],
                    ),
                )
            cases.append(MemoryCase(
                case_id, split, kind, subject_id, session_id, query, rows, relative_ids, superseded,
            ))
    return tuple(cases)


def corpus_digest(cases: tuple[MemoryCase, ...]) -> str:
    payload = {"version": CORPUS_VERSION, "cases": [asdict(case) for case in cases]}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


CASES = _build_cases()
CORPUS_DIGEST = corpus_digest(CASES)
