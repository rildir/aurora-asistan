"""The house rules, ready to be asked: the passages, how to search them, how many to show."""

from dataclasses import dataclass

from aurora.docs.answer import DocAnswer, NotCovered, answer
from aurora.docs.chunks import Chunk
from aurora.docs.search import Method, Vectors, search
from aurora.llm import TextModel


@dataclass(frozen=True)
class Library:
    chunks: list[Chunk]
    vectors: Vectors | None = None
    method: Method = "meaning"
    top: int = 1

    def ask(self, question: str, model: TextModel) -> DocAnswer | NotCovered:
        found = search(self.chunks, question, self.method, self.vectors, self.top)
        return answer(question, found, model)
