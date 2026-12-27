"""Checks on a written answer. Plain code, not another AI model: they always give the same verdict."""
import re

NUMBER = re.compile(r"\d+(?:[   ]\d{3})*(?:[.,]\d+)?")
WORDS = {"un": "1", "une": "1", "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7",
         "huit": "8", "neuf": "9", "dix": "10", "douze": "12", "quinze": "15"}


def citations(answer: str) -> set[int]:
    return {int(n) for group in re.findall(r"\[([\d,\s]+)\]", answer) for n in re.findall(r"\d+", group)}


def numbers(text: str) -> set[str]:
    text = re.sub(r"\[[\d,\s]+\]", " ", text)
    found = {re.sub(r"[   ]", "", n).replace(".", ",") for n in NUMBER.findall(text)}
    return {re.sub(r",0+$", "", n) for n in found}


def problems(answer: str, passages: list[str]) -> list[str]:
    """What makes an answer unfit to show. Empty = fine."""
    result = []
    cited = citations(answer)
    if not cited:
        result.append("aucune source n'est citée")
    if wrong := sorted(n for n in cited if not 1 <= n <= len(passages)):
        result.append(f"la source {wrong[0]} n'existe pas")
    source = " ".join(passages)
    known = numbers(source) | {WORDS[w] for w in re.findall(r"\w+", source.lower()) if w in WORDS}
    if invented := sorted(numbers(answer) - known):
        # A wrong price or deadline is the most harmful mistake here
        result.append(f"ces nombres ne sont pas dans les sources : {', '.join(invented)}")
    return result
