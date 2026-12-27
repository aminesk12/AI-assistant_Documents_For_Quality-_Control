import pytest

from assistant.checks import problems

SOURCES = ["Le délai est de 3 mois. L'amende atteint 45 000 €.", "La demande coûte 25 €, ou deux timbres."]


@pytest.mark.parametrize("answer", [
    "Le délai est de 3 mois [1].",
    "L'amende peut aller jusqu'à 45 000 € [1].",
    "Cela coûte 25,00 € [2].",
    "Il faut 2 timbres [1, 2].",
])
def test_good_answers(answer):
    assert problems(answer, SOURCES) == []


@pytest.mark.parametrize("answer, reason", [
    ("Le délai est de 3 mois.", "aucune source"),
    ("Le délai est de 3 mois [4].", "source 4 n'existe pas"),
    ("Le délai est de 6 mois [1].", "pas dans les sources : 6"),
    ("L'amende est de 45 € [1].", "pas dans les sources : 45"),
])
def test_bad_answers(answer, reason):
    assert reason in problems(answer, SOURCES)[0]
