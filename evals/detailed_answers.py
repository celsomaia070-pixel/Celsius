"""Corpus sintético pequeno; presença de fatos não substitui revisão humana da qualidade."""

from dataclasses import dataclass

from core.message_intent import normalize_text


@dataclass(frozen=True)
class DetailedCase:
    id: str
    question: str
    facts: tuple[tuple[str, tuple[str, ...]], ...]
    follows: str = ""

    def check(self, response: str) -> dict[str, bool]:
        text = normalize_text(response)
        return {
            fact: any(
                f" {normalize_text(alternative)} " in f" {text} " for alternative in alternatives
            )
            for fact, alternatives in self.facts
        }


CASES = (
    DetailedCase(
        "binary",
        "Explique detalhadamente como funciona a representação binária. Inclua a conversão "
        "de 13 para binário, e a diferença entre bit e byte.",
        (("conversion", ("1101",)), ("byte", ("8 bits", "oito bits"))),
    ),
    DetailedCase(
        "capacity",
        "Considere dados fictícios: uma equipe dispõe de quatro horas, cada unidade leva "
        "12 minutos e 25% do tempo deve ficar reservado. Calcule e explique detalhadamente "
        "quantas unidades completas cabem no tempo restante.",
        (("units", ("15", "quinze")), ("time", ("180", "três horas"))),
    ),
    DetailedCase(
        "correction",
        "Corrigindo o exemplo: 13 em binário é 1101, e 14 é 1110. Explique detalhadamente "
        "como verificar cada uma dessas conversões.",
        (("13", ("1101",)), ("14", ("1110",))),
        follows="binary",
    ),
)

SIMPLE_CASES = (
    DetailedCase("byte", "O que é um byte?", (("bits", ("8 bits", "oito bits")),)),
    DetailedCase("ram", "Defina memória RAM.", (("volatile", ("volátil", "volatilidade")),)),
    DetailedCase("capital", "Qual é a capital de Portugal?", (("city", ("Lisboa",)),)),
)


def sample_result(case, job, calls):
    """Só exporta contagens, tempos e verificações; nunca respostas, IDs ou anexos."""
    state = job["timings"].get("response_state", "not_evaluated")
    return {
        "case": case.id,
        "status": job["status"],
        "timings": job["timings"],
        "calls": list(calls),
        "content_checks": case.check(job.get("response", "")),
        "incomplete": job["status"] != "completed" or state != "complete",
        "response_chars": len(job.get("response", "")),
    }
