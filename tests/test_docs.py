import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from aurora.ask.linking import fold
from aurora.cli import main
from aurora.docs.answer import (
    FIGURE_ELSEWHERE,
    NOT_COVERED,
    NOT_PROVEN,
    DocAnswer,
    NotCovered,
    answer,
    quoted_in,
)
from aurora.docs.chunks import Chunk, load, split
from aurora.docs.evaluate import DocQuestion, load_questions, report, run, search_report
from aurora.docs.search import Vectors, by_words, merged, search, words
from aurora.llm import ModelError, OllamaEmbedder

SAMPLES = Path(__file__).parent.parent / "samples"
CHUNKS = load(SAMPLES / "docs")
QUESTIONS = load_questions(SAMPLES / "doc-questions.json")


class Says:
    def __init__(self, **fields: Any) -> None:
        self.said = json.dumps(fields) if fields else "not json"
        self.prompts: list[str] = []

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        self.prompts.append(prompt)
        return self.said


class CountsWords:
    """An embedder for tests: one dimension per known word, so alike texts get alike vectors."""

    VOCABULARY = ("iade", "vade", "kapor", "stok", "tesli", "iskon", "geri", "odeme")

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[float(words(text).count(word)) for word in self.VOCABULARY] for text in texts]


def passage(doc: str, section: str) -> Chunk:
    (found,) = [chunk for chunk in CHUNKS if (chunk.doc, chunk.section) == (doc, section)]
    return found


def test_a_document_is_cut_at_its_headings_and_each_piece_keeps_the_title() -> None:
    chunks = split("kurallar", "# Kurallar\n\ngiriş\n\n## Bir\n\nilk\nsatır\n\n## İki\n\nikinci\n")
    assert chunks == [
        Chunk("kurallar", "Kurallar", "Bir", "ilk satır"),
        Chunk("kurallar", "Kurallar", "İki", "ikinci"),
    ]
    assert chunks[0].searchable == "Kurallar. Bir. ilk satır"


def test_the_sample_documents_load_without_the_readme() -> None:
    assert len(CHUNKS) == 32
    assert {chunk.doc for chunk in CHUNKS} == {
        "iade-ve-degisim",
        "odeme-ve-vade",
        "mekan-rezervasyon",
        "stok-ve-satinalma",
        "sevkiyat-ve-teslimat",
        "musteri-ve-iskonto",
    }


def test_word_endings_do_not_hide_a_word() -> None:
    assert words("İadeler iadesinde iade") == ["iadel", "iades", "iade"]
    assert words("Paletlerin paleti") == ["palet", "palet"]
    assert words("bu bir kural mı") == ["kural"]


def test_searching_by_words_finds_the_passage_that_shares_the_rare_ones() -> None:
    (best, *_) = search(CHUNKS, "Geri getirilmeyen palet için ne kadar kesiyoruz?", "words")
    assert (best.doc, best.section) == ("sevkiyat-ve-teslimat", "Paletler")
    assert by_words(CHUNKS, "zebra uzay gemisi") == []


def test_two_rankings_merge_so_that_agreement_wins() -> None:
    assert merged([[4, 1, 2], [1, 4, 3]])[:2] == [1, 4]
    assert merged([[7, 8], [9, 8]])[0] == 8


def test_searching_by_meaning_embeds_each_passage_once(tmp_path: Path) -> None:
    embedder = CountsWords()
    vectors = Vectors(embedder, tmp_path / "deep" / "vectors.json")
    (best, *_) = search(CHUNKS, "kapora ne kadar", "meaning", vectors)
    assert best.doc == "mekan-rezervasyon"
    search(CHUNKS, "iade süresi", "both", vectors)
    assert [len(call) for call in embedder.calls] == [32, 1, 1]

    again = CountsWords()
    search(CHUNKS, "stok", "meaning", Vectors(again, tmp_path / "deep" / "vectors.json"))
    assert [len(call) for call in again.calls] == [1]

    other = CountsWords()
    other.model = "another-embedder"  # type: ignore[attr-defined]
    search(CHUNKS, "stok", "meaning", Vectors(other, tmp_path / "deep" / "vectors.json"))
    assert [len(call) for call in other.calls] == [32, 1]


def test_searching_by_meaning_without_an_embedder_is_an_error() -> None:
    with pytest.raises(ValueError):
        search(CHUNKS, "iade", "both")


def test_an_answer_comes_with_the_sentence_it_rests_on() -> None:
    found = [passage("odeme-ve-vade", "Gecikme"), passage("odeme-ve-vade", "Erken ödeme")]
    model = Says(
        found=True,
        source=1,
        quote="vadesi geçen faturalara  aylık %2,5 gecikme faizi işletilir",
        answer="Aylık %2,5 gecikme faizi uygulanır.",
    )
    got = answer("Geç ödenen faturaya ne kadar faiz biner?", found, model)
    assert isinstance(got, DocAnswer)
    assert got.source.section == "Gecikme"
    assert "[1] Ödeme ve Vade Koşulları / Gecikme" in model.prompts[0]
    assert "[2] Ödeme ve Vade Koşulları / Erken ödeme" in model.prompts[0]


def test_a_quote_that_is_not_in_the_passage_is_not_shown() -> None:
    found = [passage("odeme-ve-vade", "Gecikme")]
    made_up = Says(
        found=True,
        source=1,
        quote="Vadesi geçen faturalara aylık %5 gecikme faizi işletilir",
        answer="Aylık %5.",
    )
    got = answer("Gecikme faizi ne kadar?", found, made_up)
    assert isinstance(got, NotCovered)
    assert got.reason == NOT_PROVEN
    assert got.said.startswith("odeme-ve-vade / Gecikme: Aylık %5. «Vadesi geçen")


def test_a_figure_from_another_passage_is_not_shown_under_this_one() -> None:
    found = [passage("stok-ve-satinalma", "Sipariş günü")]
    mixed = Says(
        found=True,
        source=1,
        quote="bunun için depo müdürünün yazılı onayı gerekir",
        answer="Tedarikçi fiyatını %10'dan fazla artırırsa depo müdürünün onayı gerekir.",
    )
    got = answer("Tedarikçi zam yaparsa kimin onayı gerekir?", found, mixed)
    assert isinstance(got, NotCovered)
    assert got.reason == FIGURE_ELSEWHERE


@pytest.mark.parametrize(
    "said",
    [
        {},
        {"found": False, "source": 0, "quote": "", "answer": ""},
        {"found": True, "source": 0, "quote": "Perakende satışlar peşindir", "answer": "Peşin."},
        {"found": True, "source": 5, "quote": "Perakende satışlar peşindir", "answer": "Peşin."},
        {"found": True, "source": 1, "quote": "30 gün", "answer": "30 gün."},
        {"found": True, "source": 1, "quote": "Perakende satışlar peşindir", "answer": ""},
        {"found": "yes", "source": 1, "quote": "Perakende satışlar peşindir", "answer": "Peşin."},
    ],
)
def test_anything_short_of_a_real_answer_is_not_covered(said: dict[str, Any]) -> None:
    found = [passage("odeme-ve-vade", "Vade süreleri")]
    assert answer("Perakende nasıl ödüyor?", found, Says(**said)) == NotCovered(NOT_COVERED)


def test_nothing_found_means_the_model_is_not_asked() -> None:
    model = Says(found=True, source=1, quote="x" * 20, answer="x")
    assert answer("zebra", [], model) == NotCovered(NOT_COVERED)
    assert model.prompts == []


def test_every_question_points_at_a_passage_that_holds_its_answer() -> None:
    assert len(QUESTIONS) == 38
    assert sum(question.doc is None for question in QUESTIONS) == 6
    for question in QUESTIONS:
        if question.doc is not None:
            text = fold(passage(question.doc, question.section).text)
            assert all(fold(needed) in text for needed in question.must), question.text


def test_the_search_report_counts_first_place_and_top_three() -> None:
    text = search_report(QUESTIONS, CHUNKS, ["words"], None)
    assert "# Search: 32 questions over 32 passages" in text
    assert "| words | 23 of 32 | 27 of 32 |" in text
    assert "- [words] Toptan müşteriye yüzde kaç indirim yapıyoruz?" in text


def test_measuring_tells_a_search_miss_from_a_wrong_answer() -> None:
    questions = [
        DocQuestion(
            "Geri getirilmeyen palet için ne kadar kesiyoruz?",
            "sevkiyat-ve-teslimat",
            "Paletler",
            ("400",),
        ),
        DocQuestion("Paletler kimin?", "sevkiyat-ve-teslimat", "Paletler", ("müşteri",)),
        DocQuestion("Çalışanların yıllık izin hakkı palet mi?", None),
    ]
    model = Says(
        found=True,
        source=1,
        quote="30 gün içinde iade edilmeyen her palet için 400 TL fatura edilir",
        answer="Palet başına 400 TL.",
    )
    results = list(run(questions, CHUNKS, model, "words"))
    assert [result.outcome for result in results] == ["right", "wrong", "answered_unanswerable"]
    assert results[0].place == 1
    text = report(results, "test-model", "words")
    assert "- Right passage among those shown to the model: 2/2 (100%)" in text
    assert "- Answered right, from the right passage: 1/2 (50%)" in text
    assert "- [wrong] Paletler kimin? (passage was number 1)" in text


def test_the_embedder_asks_ollama_for_all_texts_at_once() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/embed"
        assert body == {"model": "bge-m3", "input": ["bir", "iki"]}
        return httpx.Response(200, json={"embeddings": [[1, 0], [0, 1]]})

    embedder = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(respond)))
    assert embedder.embed(["bir", "iki"]) == [[1.0, 0.0], [0.0, 1.0]]


def test_too_few_embeddings_is_an_error_not_a_shifted_index() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"embeddings": [[1]]}))
    with pytest.raises(ModelError):
        OllamaEmbedder(client=httpx.Client(transport=transport)).embed(["bir", "iki"])


def test_the_search_can_be_measured_from_the_command_line_without_a_model(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "docs-eval",
            str(SAMPLES / "doc-questions.json"),
            "--docs",
            str(SAMPLES / "docs"),
            "--search-only",
            "--search",
            "words",
        ]
    )
    assert code == 0
    assert "| words | 23 of 32 | 27 of 32 |" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("quote", "section"),
    [
        (
            "Yeni müşteri kaydı\nVadeli çalışacak yeni müşteriden vergi levhası, imza sirküleri",
            "Yeni müşteri kaydı",
        ),
        (
            "Son kullanma tarihiye 30 günden az kalan gıda ürünleri satışa verilmez",
            "Son kullanma tarihi",
        ),
        ("cumartesi 09.00 ile 13.00 arasında yapılır", "Teslimat saatleri"),
    ],
)
def test_a_quote_survives_a_heading_a_typo_and_punctuation(quote: str, section: str) -> None:
    (chunk,) = [c for c in CHUNKS if c.section == section]
    assert quoted_in(quote, chunk)


@pytest.mark.parametrize(
    "quote",
    [
        "Son kullanma tarihine 30 günden az kalan gıda ürünleri satışa verilir",
        "Son kullanma tarihine 20 günden az kalan gıda ürünleri satışa verilmez",
        "Son kullanma tarihiye 30 günden az kalan gıde ürünlari satışe verilmez",
        "Gıda ürünlerinde son kullanma tarihine 30 günden az kalanlar satılmaz",
    ],
)
def test_a_changed_word_or_number_is_a_different_quote(quote: str) -> None:
    assert not quoted_in(quote, passage("stok-ve-satinalma", "Son kullanma tarihi"))


def test_an_elided_quote_is_not_a_quote() -> None:
    chunk = passage("musteri-ve-iskonto", "İskonto oranları")
    assert not quoted_in("Toptan müşterilere liste fiyatı üzerinden %12 iskonto uygulanır.", chunk)


def test_the_source_is_the_passage_that_holds_the_quote() -> None:
    found = [
        passage("iade-ve-degisim", "Hasarlı ya da eksik teslimat"),
        passage("iade-ve-degisim", "İade nakliyesi"),
    ]
    model = Says(
        found=True,
        source=1,
        quote="Yanlış ürün gönderilmişse ya da ürün hasarlıysa nakliyeyi şirket öder.",
        answer="Yanlış ürün gönderdiysek nakliyeyi şirket öder.",
    )
    got = answer("Yanlış ürün gönderdiysek geri gönderim masrafı kimde?", found, model)
    assert isinstance(got, DocAnswer)
    assert got.source.section == "İade nakliyesi"


def test_a_clock_time_written_with_a_colon_is_the_same_figure() -> None:
    found = [passage("sevkiyat-ve-teslimat", "Teslimat saatleri")]
    model = Says(
        found=True,
        source=1,
        quote="cumartesi 09.00 ile 13.00 arasında yapılır",
        answer="Cumartesi 09:00 ile 13:00 arası teslimat var.",
    )
    assert isinstance(answer("Cumartesi dağıtım var mı?", found, model), DocAnswer)


def test_qdrant_ranks_like_the_file_and_embeds_each_passage_once() -> None:
    qdrant_client = pytest.importorskip("qdrant_client")
    from aurora.docs.qdrant_store import QdrantVectors

    client = qdrant_client.QdrantClient(":memory:")
    embedder = CountsWords()
    store = QdrantVectors(embedder, client)
    for question in ("kapora ne kadar", "iade süresi", "palet geri gelmezse"):
        ours = search(CHUNKS, question, "meaning", Vectors(CountsWords()), top=1)
        theirs = search(CHUNKS, question, "meaning", store, top=3)
        # The toy embedder makes ties, and the two stores may break them differently.
        assert ours[0].section in [chunk.section for chunk in theirs]
    assert [len(call) for call in embedder.calls] == [32, 1, 1, 1]

    again = CountsWords()
    search(CHUNKS, "stok", "meaning", QdrantVectors(again, client))
    assert [len(call) for call in again.calls] == [1]
