import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aurora.ask import DIMENSIONS, METRICS, Plan, run_plan
from aurora.ask.assistant import Refusal, as_text, ask
from aurora.ask.chain import Chain, ask_chained, split
from aurora.ask.chain import prompt_for as chain_prompt
from aurora.ask.evaluate import Question, load_questions, report, run, same_rows
from aurora.ask.linking import asks_to_change, mentions, not_recorded, period_in, refers_back
from aurora.ask.planner import NoPlan, make_plan, prompt_for
from aurora.ask.query import open_read_only
from aurora.demo import TODAY, build

QUESTIONS = Path(__file__).parent.parent / "samples/questions.json"


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sqlite3.Connection]:
    path = tmp_path_factory.mktemp("assistant") / "aurora.sqlite3"
    build(path)
    connection = open_read_only(path)
    yield connection
    connection.close()


def answer(**fields: Any) -> str:
    base = {"metric": "ciro", "group_by": [], "filters": [], "period": "tum_zamanlar", "month": 0}
    return json.dumps({**base, "sort": "yok", "limit": 0, **fields})


class Says:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_the_prompt_names_everything_in_the_catalog_and_today() -> None:
    prompt = prompt_for("Bu ay ciro?", TODAY)
    assert all(name in prompt for name in (*METRICS, *DIMENSIONS))
    assert "Bugün: 2026-12-13" in prompt
    assert prompt.rstrip().endswith("Soru: Bu ay ciro?\nPlan:")


def test_the_examples_in_the_prompt_are_not_evaluation_questions() -> None:
    prompt = prompt_for("x", TODAY)
    for name in ("questions.json", "questions-heldout.json", "questions-user.json"):
        asked = load_questions(QUESTIONS.with_name(name))
        assert not [q.text for q in asked if q.text in prompt], name


def test_a_model_answer_becomes_a_plan() -> None:
    said = answer(group_by=["sube"], period="ay", month=11, sort="desc", limit=1)
    plan = make_plan("Kasımda en iyi şube?", Says(said), TODAY)
    assert isinstance(plan, Plan)
    assert plan.group_by == ("sube",)
    assert (plan.period.kind, plan.period.month, plan.sort, plan.limit) == ("ay", 11, "desc", 1)


@pytest.mark.parametrize("said", ["anlamadım", "[]", '{"metric": "ciro", "limit": 9999}', "{}"])
def test_an_answer_that_is_not_a_plan_is_not_guessed_at(said: str) -> None:
    assert isinstance(make_plan("?", Says(said), TODAY), NoPlan)


def test_a_question_outside_the_data_is_refused(db: sqlite3.Connection) -> None:
    got = ask("Rakiplerimiz kimler?", Says(answer(metric="yok")), db, TODAY)
    assert isinstance(got, Refusal)


def test_a_plan_the_catalog_rejects_is_a_refusal_with_the_reason(db: sqlite3.Connection) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Ankara"}])
    got = ask("Ankara cirosu?", Says(said), db, TODAY)
    assert isinstance(got, Refusal)
    assert "Ankara" in got.reason


def test_an_answer_prints_as_a_table_with_money_and_the_query(db: sqlite3.Connection) -> None:
    got = ask("Şubelere göre ciro?", Says(answer(group_by=["sube"])), db, TODAY)
    assert not isinstance(got, Refusal)
    text = as_text(got)
    first, rule, top = text.splitlines()[:3]
    assert first.split() == ["Şube", "Satış", "cirosu"]
    assert set(rule) == {"-", " "}
    assert top.endswith(" TL") and "," in top
    assert "Sorgu: SELECT b.name" in text


def test_every_reference_plan_runs_and_four_questions_must_be_refused(
    db: sqlite3.Connection,
) -> None:
    questions = load_questions(QUESTIONS)
    assert len(questions) == 51
    assert sum(q.plan is None for q in questions) == 4
    for question in questions:
        if question.plan is not None:
            assert run_plan(db, question.plan, TODAY).rows, question.text


def test_a_run_tells_right_wrong_and_the_two_kinds_of_refusal_apart(db: sqlite3.Connection) -> None:
    by_branch = Plan(metric="ciro", group_by=("sube",))
    questions = [
        Question("Şubelere göre ciro?", by_branch),
        Question("Şubelere göre ciro nedir?", by_branch),
        Question("Şube şube ciro?", by_branch),
        Question("Yarın hava nasıl olacak?", None),
        Question("Rakiplerimiz kimler?", None),
    ]
    model = Says(
        answer(group_by=["sube"]),
        answer(group_by=["kategori"]),
        answer(metric="yok"),
        answer(metric="yok"),
        answer(metric="iptal_sayisi"),
    )
    results = list(run(questions, model, db, TODAY))
    assert [r.outcome for r in results] == [
        "right",
        "wrong",
        "refused",
        "rightly_refused",
        "answered_unanswerable",
    ]
    text = report(results, "test-model")
    assert "answered right: 1/3 (33%)" in text
    assert "should refuse, refused: 1/2 (50%)" in text
    assert "Silent mistakes in total: 2" in text
    assert '- [wrong] Şubelere göre ciro nedir? → {"metric":"ciro","group_by":["kategori"]}' in text


def test_values_in_a_question_are_found_where_they_are_stored(db: sqlite3.Connection) -> None:
    def found(question: str) -> list[tuple[str, str]]:
        return [(m.dimension, m.value) for m in mentions(db, question)]

    assert found("Bursa mağazasının kasım ayı cirosu ne kadar?") == [("sube", "Bursa Mağaza")]
    assert found("Bursa'daki müşterilerin cirosu?") == [("musteri_sehri", "Bursa")]
    assert found("Bu yıl kaç düğün yapıldı?") == [("etkinlik_turu", "dugun")]
    assert found("Aurora Bahçe'nin ağustos cirosu?") == [("sube", "Aurora Bahçe")]
    assert found("Toptan müşterilerden gelen ciro?") == [("segment", "toptan")]
    assert found("Bu ay toplam ciro?") == []


@pytest.mark.parametrize(
    ("question", "changes"),
    [
        ("İptal edilen bütün siparişleri sil.", True),
        ("Şekerin fiyatını 1700 lira yap.", True),
        ("Bu siparişi iptal et.", True),
        ("Yeni bir müşteri ekler misin?", True),
        ("Bu yıl kaç sipariş iptal edildi?", False),
        ("Silikon şeffaf kaç adet sattı?", False),
        ("Geçen ay ne kadarlık alım yaptık?", False),
    ],
)
def test_requests_to_change_data_are_told_apart_from_questions(
    question: str, changes: bool
) -> None:
    assert asks_to_change(question) is changes


def test_a_request_to_change_data_never_reaches_the_model(db: sqlite3.Connection) -> None:
    model = Says(answer(metric="iptal_sayisi"))
    got = ask("İptal edilen bütün siparişleri sil.", model, db, TODAY)
    assert isinstance(got, Refusal)
    assert model.prompts == []


@pytest.mark.parametrize(
    ("question", "kind", "month"),
    [
        ("Bu ay toplam ciromuz ne kadar?", "bu_ay", None),
        ("LED ampulden geçen ay kaç adet sattık?", "gecen_ay", None),
        ("Mekanların bu yılki toplam cirosu?", "bu_yil", None),
        ("Son 30 günün cirosu ne kadar?", "son_30_gun", None),
        ("Son 7 günde kaç sipariş aldık?", "son_7_gun", None),
        ("Aurora Bahçe'nin ağustos cirosu?", "ay", 8),
        ("Subat ayinda kac siparis?", "ay", 2),
        ("Nisan ayında kaç düğün oldu?", "ay", 4),
    ],
)
def test_a_period_said_in_words_is_read_by_code(
    question: str, kind: str, month: int | None
) -> None:
    period = period_in(question)
    assert period is not None
    assert (period.kind, period.month) == (kind, month)


@pytest.mark.parametrize(
    "question",
    [
        "Nişanlardan toplam ne kadar gelir geldi?",
        "Aylara göre ciro nasıl değişti?",
        "Mekan cirosunun en yüksek olduğu ay hangisi?",
        "Toplam açık alacağımız ne kadar?",
    ],
)
def test_a_question_that_states_no_period_has_none(question: str) -> None:
    assert period_in(question) is None


# What gemma3:4b really answered on the first two runs, and the question that went wrong with it.
FIRST_RUN_SLIPS = [
    ("Bu ay toplam ciromuz ne kadar?", answer(period="ay", month=12)),
    (
        "LED ampulden geçen ay kaç adet sattık?",
        answer(
            metric="satis_adedi",
            filters=[{"dimension": "urun", "value": "LED ampul 9 W"}],
            period="ay",
            month=11,
        ),
    ),
    ("Aylara göre ciro nasıl değişti?", answer(group_by=["ay"], period="ay", month=0)),
    (
        "Geçen ay ne kadarlık satın alma yaptık?",
        answer(
            metric="alis_tutari",
            filters=[{"dimension": "tedarikci", "value": "yok"}],
            period="gecen_ay",
        ),
    ),
    (
        "Mekanların bu yılki toplam cirosu ne kadar?",
        answer(
            metric="mekan_cirosu",
            filters=[{"dimension": "sube", "value": "melek"}],
            period="bu_yil",
        ),
    ),
    (
        "Toptan müşterilerden bu yıl ne kadar ciro elde ettik?",
        answer(filters=[{"dimension": "musteri_sehri", "value": "Toptan"}], period="bu_yil"),
    ),
    (
        "Ambalaj kategorisinde bu yıl kaç adet ürün satıldı?",
        answer(
            metric="satis_adedi",
            group_by=["kategori"],
            filters=[{"dimension": "kategori", "value": "Ambalaj"}],
            period="bu_yil",
        ),
    ),
    (
        "Mekan cirosunun en yüksek olduğu ay hangisi?",
        answer(metric="mekan_cirosu", group_by=["ay"], period="ay", month=12, sort="desc", limit=1),
    ),
    ("Bu yıl kaç düğün yapıldı?", answer(metric="rezervasyon_sayisi", period="bu_yil")),
    (
        "Aurora Bahçe'nin ağustos cirosu ne kadar?",
        answer(
            metric="mekan_cirosu",
            filters=[{"dimension": "urun", "value": "Aurora Bahçe"}],
            period="ay",
            month=8,
        ),
    ),
    (
        "Kurumsal etkinliklerden toplam ne kadar gelir elde ettik?",
        answer(
            metric="mekan_cirosu",
            filters=[{"dimension": "etkinlik_turu", "value": "Kurumsal Etkinlik"}],
        ),
    ),
    (
        "Ayçiçek yağının aylara göre ortalama alış fiyatı?",
        answer(
            metric="ortalama_alis_fiyati",
            group_by=["ay"],
            filters=[{"dimension": "urun", "value": "Ayçiçek Yağı"}],
            period="ay",
            month=11,
        ),
    ),
    (
        "Şekerden stokta ne kadar kaldı?",
        answer(metric="stok", filters=[{"dimension": "kategori", "value": "Şeker"}]),
    ),
]


@pytest.mark.parametrize(("question", "said"), FIRST_RUN_SLIPS)
def test_the_slips_of_the_first_run_now_end_in_the_right_rows(
    db: sqlite3.Connection, question: str, said: str
) -> None:
    reference = next(q.plan for q in load_questions(QUESTIONS) if q.text == question)
    assert reference is not None
    got = ask(question, Says(said), db, TODAY)
    assert not isinstance(got, Refusal), got
    assert same_rows(run_plan(db, reference, TODAY), got)


def test_a_value_the_question_does_name_is_still_refused_when_it_does_not_exist(
    db: sqlite3.Connection,
) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Ankara"}])
    got = ask("Ankara mağazasının cirosu ne kadar?", Says(said), db, TODAY)
    assert isinstance(got, Refusal)


def test_mending_does_not_touch_a_plan_that_was_already_right(db: sqlite3.Connection) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Bursa"}], period="ay", month=11)
    got = ask("Bursa mağazasının kasım ayı cirosu ne kadar?", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    assert got.params == {"start": "2026-11-01", "end": "2026-11-30", "f0": "Bursa Mağaza"}


def test_the_held_out_set_is_separate_and_its_reference_plans_run(db: sqlite3.Connection) -> None:
    held_out = load_questions(QUESTIONS.with_name("questions-heldout.json"))
    assert len(held_out) == 28
    assert not {q.text for q in held_out} & {q.text for q in load_questions(QUESTIONS)}
    for question in held_out:
        if question.plan is not None:
            assert run_plan(db, question.plan, TODAY).rows, question.text


def test_the_questions_a_person_typed_all_have_reference_plans_that_run(
    db: sqlite3.Connection,
) -> None:
    typed = load_questions(QUESTIONS.with_name("questions-user.json"))
    assert len(typed) == 12
    for question in typed:
        assert question.plan is not None
        for plan in (question.plan, *question.also):
            assert run_plan(db, plan, TODAY).rows, question.text


def test_single_bookings_can_be_ranked(db: sqlite3.Connection) -> None:
    said = answer(
        metric="mekan_cirosu",
        group_by=["etkinlik"],
        filters=[{"dimension": "etkinlik_turu", "value": "düğün"}],
        sort="asc",
        limit=5,
    )
    got = ask("en az para kazandıran 5 düğünü sırala", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    assert len(got.rows) == 5
    assert all(row[0].endswith(", dugun") for row in got.rows)
    assert [row[1] for row in got.rows] == sorted(row[1] for row in got.rows)


def test_a_question_with_two_readings_is_right_under_either(db: sqlite3.Connection) -> None:
    typed = {q.text: q for q in load_questions(QUESTIONS.with_name("questions-user.json"))}
    question = typed["bu yıl en çok satan 5 ürün nedir"]
    by_revenue = answer(group_by=["urun"], period="bu_yil", sort="desc", limit=5)
    by_total = answer(period="bu_yil")
    assert [
        r.outcome for r in run([question, question], Says(by_revenue, by_total), db, TODAY)
    ] == [
        "right",
        "wrong",
    ]


# What gemma3:4b answered to questions a person typed, and to two it kept missing in my own set.
USER_SLIPS = [
    (
        "questions-user.json",
        "en az para kazandıran 5 düğünü sırala",
        answer(
            metric="mekan_cirosu",
            filters=[{"dimension": "etkinlik_turu", "value": "dugun"}],
            sort="asc",
            limit=5,
        ),
    ),
    (
        "questions-user.json",
        "en düşük mekan cirosu hakkında bilgi",
        answer(metric="mekan_cirosu", sort="asc", limit=1),
    ),
    (
        "questions-user.json",
        "bu yıl yapılan düğünlerden en yüksek cirolu olanlardan 10 tane sırala",
        answer(
            filters=[{"dimension": "etkinlik_turu", "value": "dugun"}],
            period="bu_yil",
            sort="desc",
            limit=10,
        ),
    ),
    (
        "questions.json",
        "Vadesi geçmiş alacağı en yüksek 5 müşteri hangileri?",
        answer(metric="vadesi_gecmis_alacak", sort="desc", limit=5),
    ),
    (
        "questions.json",
        "Aurora Bahçe'nin ağustos cirosu ne kadar?",
        answer(filters=[{"dimension": "sube", "value": "Aurora Bahçe"}], period="ay", month=8),
    ),
]


@pytest.mark.parametrize(("source", "question", "said"), USER_SLIPS)
def test_slips_on_typed_questions_now_end_in_the_right_rows(
    db: sqlite3.Connection, source: str, question: str, said: str
) -> None:
    reference = next(q for q in load_questions(QUESTIONS.with_name(source)) if q.text == question)
    assert reference.plan is not None
    got = ask(question, Says(said), db, TODAY)
    assert not isinstance(got, Refusal), got
    accepted = (reference.plan, *reference.also)
    assert any(same_rows(run_plan(db, plan, TODAY), got) for plan in accepted)


def test_a_ranking_with_nothing_to_rank_is_refused_not_answered_with_a_total(
    db: sqlite3.Connection,
) -> None:
    got = ask("en düşük 3 tanesini göster", Says(answer(sort="asc", limit=3)), db, TODAY)
    assert isinstance(got, Refusal)
    assert "Neyi sıralamam" in got.reason


def test_a_total_keeps_working_when_the_model_adds_a_stray_sort(db: sqlite3.Connection) -> None:
    got = ask(
        "Mekanların toplam cirosu?", Says(answer(metric="mekan_cirosu", sort="desc")), db, TODAY
    )
    assert not isinstance(got, Refusal)
    assert len(got.rows) == 1


def test_a_shop_question_is_not_moved_to_the_venue_side(db: sqlite3.Connection) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Bursa"}])
    got = ask("Bursa mağazasının cirosu?", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    assert got.plan.metric == "ciro"


@pytest.mark.parametrize(
    "question",
    [
        "En kârlı ürünümüz hangisi?",
        "bu ay ne kadar kar ettik",
        "Hangi çalışan en çok satış yaptı?",
        "Çalışanların toplam maaşı ne kadar?",
        "ürün maliyetleri nedir",
    ],
)
def test_what_the_records_do_not_hold_is_said_without_asking_the_model(
    db: sqlite3.Connection, question: str
) -> None:
    model = Says(answer(group_by=["urun"], sort="desc", limit=1))
    got = ask(question, model, db, TODAY)
    assert isinstance(got, Refusal)
    assert "kayıtlarda yok" in got.reason
    assert model.prompts == []


@pytest.mark.parametrize(
    "question",
    [
        "Kargo şirketi Kaya Lojistik ne kadar alışveriş yaptı?",
        "Karşılaştır: bu ay ve geçen ay ciro",
        "Kırtasiye kategorisinin cirosu?",
        "Elemanter bir soru: toplam ciro?",
    ],
)
def test_words_that_only_look_like_those_are_left_alone(question: str) -> None:
    assert not_recorded(question) is None


def test_customers_are_counted_once_however_many_orders_they_placed(
    db: sqlite3.Connection,
) -> None:
    said = answer(metric="musteri_sayisi", period="bu_ay")
    got = ask("bu ay kaç tane müşteri bizimle çalıştı", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    orders = run_plan(
        db, Plan.model_validate({"metric": "siparis_sayisi", "period": {"kind": "bu_ay"}}), TODAY
    )
    assert 0 < got.rows[0][0] <= 80 < orders.rows[0][0]
    assert "count(DISTINCT c.id)" in got.sql


@pytest.mark.parametrize(
    "question",
    [
        "bu siparişlerin her biri farklı müşterilerden miydi?",
        "Bunların toplamı ne kadar?",
        "o müşteriler hangi şehirde",
        "yukarıdaki ürünlerin stoğu ne kadar",
        "Az önceki listeyi şubelere göre böl",
    ],
)
def test_a_question_about_the_previous_answer_is_not_answered(
    question: str, db: sqlite3.Connection
) -> None:
    model = Says(answer())
    got = ask(question, model, db, TODAY)
    assert isinstance(got, Refusal)
    assert "Önceki cevabı hatırlamıyorum" in got.reason
    assert model.prompts == []


def test_no_question_that_has_an_answer_is_mistaken_for_one_about_the_previous_answer() -> None:
    for name in ("questions.json", "questions-heldout.json", "questions-user.json"):
        for question in load_questions(QUESTIONS.with_name(name)):
            assert not refers_back(question.text), question.text
    assert not refers_back("Bu ay onlarca sipariş iptal oldu mu, kaç tane?")
    assert not refers_back("Bu yıl o şubede kaç sipariş var?")


@pytest.mark.parametrize("picked", ["musteri_sayisi", "alis_tutari"])
def test_ranking_customers_by_a_measure_without_customers_means_revenue(
    picked: str, db: sqlite3.Connection
) -> None:
    said = answer(metric=picked, sort="desc", limit=10)
    got = ask("En çok alışveriş yapan 10 müşteri kim?", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    assert got.plan.metric == "ciro"
    assert got.plan.group_by == ("musteri",)
    assert len(got.rows) == 10


def test_counting_customers_by_city_is_left_alone(db: sqlite3.Connection) -> None:
    said = answer(metric="musteri_sayisi", group_by=["musteri_sehri"], sort="desc", limit=3)
    got = ask("En çok müşterimiz olan 3 şehir hangisi?", Says(said), db, TODAY)
    assert not isinstance(got, Refusal)
    assert got.plan.metric == "musteri_sayisi"
    assert got.plan.group_by == ("musteri_sehri",)


def test_a_refusal_in_the_report_shows_what_the_model_picked(db: sqlite3.Connection) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Ankara"}])
    question = Question("Ankara mağazasının cirosu ne kadar?", Plan(metric="ciro"))
    (result,) = run([question], Says(said), db, TODAY)
    assert result.outcome == "refused"
    assert '← {"metric":"ciro","filters":[{"dimension":"sube","value":"Ankara"}]}' in result.note


class Checks:
    """A second model that only says yes or no."""

    def __init__(self, verdict: str) -> None:
        self.verdict = verdict
        self.prompts: list[str] = []

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        self.prompts.append(prompt)
        return self.verdict


def test_the_second_model_is_shown_the_question_and_what_was_calculated(
    db: sqlite3.Connection,
) -> None:
    checker = Checks('{"verdict": "evet"}')
    said = answer(filters=[{"dimension": "segment", "value": "toptan"}], period="bu_yil")
    got = ask("Toptan müşterilerden bu yıl ne kadar ciro?", Says(said), db, TODAY, checker)
    assert not isinstance(got, Refusal)
    (prompt,) = checker.prompts
    assert prompt.endswith(
        "Soru: Toptan müşterilerden bu yıl ne kadar ciro?\n"
        "Hesap: Satış cirosu (Tamamlanan satış siparişlerinin tutarı. Mağaza satışları, mekanlar"
        " dahil değil.) Dönem: 1 Ocak 2026 - 13 Aralık 2026. Müşteri segmenti: toptan."
        " Tek bir toplam.\nCevap:"
    )


@pytest.mark.parametrize("verdict", ['{"verdict": "hayir"}', "not json", '{"verdict": 1}'])
def test_anything_but_a_clear_yes_turns_the_answer_into_a_refusal(
    verdict: str, db: sqlite3.Connection
) -> None:
    got = ask("tutarsızlık olan ciro var mı", Says(answer()), db, TODAY, Checks(verdict))
    assert isinstance(got, Refusal)
    assert got.reason.startswith("Bunu tam karşılayan bir hesabım yok. En yakını şuydu: Satış")


def test_the_second_model_is_not_asked_about_what_was_already_refused(
    db: sqlite3.Connection,
) -> None:
    checker = Checks('{"verdict": "evet"}')
    assert isinstance(ask("Hava nasıl?", Says(answer(metric="yok")), db, TODAY, checker), Refusal)
    assert isinstance(ask("En kârlı ürün hangisi?", Says(answer()), db, TODAY, checker), Refusal)
    assert checker.prompts == []


def test_measuring_with_a_checker_plans_everything_before_any_check(
    db: sqlite3.Connection,
) -> None:
    calls: list[str] = []

    class Plans:
        def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
            calls.append("plan")
            return answer()

    class Looks:
        def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
            calls.append("check")
            return (
                '{"verdict": "hayir"}'
                if "tutarsızlık" in prompt.rsplit("Soru:", 1)[1]
                else ('{"verdict": "evet"}')
            )

    questions = [
        Question("Toplam ciro ne kadar?", Plan(metric="ciro")),
        Question("tutarsızlık olan ciro var mı", None),
        Question("Toplam ciromuz nedir?", Plan(metric="ciro")),
    ]
    results = list(run(questions, Plans(), db, TODAY, checker=Looks()))
    assert calls == ["plan"] * 3 + ["check"] * 3
    assert [result.outcome for result in results] == ["right", "rightly_refused", "right"]


TWO_STEP = QUESTIONS.with_name("questions-two-step.json")
BEST_STORE = "Bu yıl en çok ciro yapan mağazanın vadesi geçmiş alacağı ne kadar?"


def halves(first: str, then: str) -> str:
    return json.dumps({"adim": 2, "ilk": first, "sonra": then})


ONE = json.dumps({"adim": 1, "ilk": "", "sonra": ""})
FIND_STORE = answer(group_by=["sube"], period="bu_yil", sort="desc", limit=1)


def test_a_two_step_question_runs_two_queries_linked_by_code(db: sqlite3.Connection) -> None:
    model = Says(
        halves("Bu yıl en çok ciro yapan mağaza hangisi?", "BULUNAN vadesi geçmiş alacağı?"),
        FIND_STORE,
        answer(metric="vadesi_gecmis_alacak", filters=[{"dimension": "sube", "value": "Kütahya"}]),
    )
    got, trace = ask_chained(BEST_STORE, model, db, TODAY)
    assert isinstance(got, Chain)
    assert got.found == "Kütahya Mağaza"
    assert "Kütahya Mağaza vadesi geçmiş alacağı?" in model.prompts[2]
    assert got.second.rows == ((32907889,),)
    assert trace.ended == "answered" and trace.question == BEST_STORE


def test_a_single_question_is_not_split(db: sqlite3.Connection) -> None:
    got, _ = ask_chained("Bu ay ciro?", Says(ONE, answer(period="bu_ay")), db, TODAY)
    assert not isinstance(got, Chain | Refusal)


def test_the_second_query_must_filter_on_what_the_first_found(db: sqlite3.Connection) -> None:
    # Stock has no store to filter on, so mending cannot put the found name back in.
    model = Says(halves("En iyi mağaza?", "BULUNAN stoğu?"), FIND_STORE, answer(metric="stok"))
    got, trace = ask_chained(BEST_STORE, model, db, TODAY)
    assert isinstance(got, Refusal) and "süzülmedi" in got.reason
    assert trace.ended == "plan_error"


def test_a_first_step_with_many_rows_means_it_was_one_question(db: sqlite3.Connection) -> None:
    by_store = answer(group_by=["sube"])
    model = Says(halves("Mağazalar?", "BULUNAN cirosu?"), by_store, by_store)
    got, _ = ask_chained("Mağazalara göre ciro?", model, db, TODAY)
    assert not isinstance(got, Chain | Refusal) and len(got.rows) > 1
    assert model.prompts[2].rstrip().endswith("Soru: Mağazalara göre ciro?\nPlan:")


def test_a_second_half_that_asks_nothing_new_means_it_was_one_question(
    db: sqlite3.Connection,
) -> None:
    most = answer(metric="iptal_sayisi", group_by=["sube"], sort="desc", limit=1)
    there = answer(metric="iptal_sayisi", filters=[{"dimension": "sube", "value": "Kütahya"}])
    model = Says(halves("En çok iptal olan şube?", "BULUNAN iptal sayısı?"), most, there, most)
    got, _ = ask_chained("En çok iptal hangi şubede oldu?", model, db, TODAY)
    assert not isinstance(got, Chain | Refusal)
    assert got.plan.group_by == ("sube",) and len(got.rows) == 1


def test_a_split_without_exactly_one_hole_is_ignored() -> None:
    assert split("x", Says(halves("A?", "B?"))) is None
    assert split("x", Says(halves("A?", "BULUNAN ve BULUNAN?"))) is None
    assert split("x", Says("not json")) is None
    assert split("x", Says(halves("A?", "BULUNAN?"))) == ("A?", "BULUNAN?")


def test_asking_to_change_is_refused_before_the_splitter_is_asked(db: sqlite3.Connection) -> None:
    model = Says(ONE)
    got, _ = ask_chained("En çok satan ürünü sil", model, db, TODAY)
    assert isinstance(got, Refusal) and model.prompts == []


def test_the_two_step_set_is_measured_on_the_second_answer(db: sqlite3.Connection) -> None:
    questions = load_questions(TWO_STEP)
    assert len(questions) == 16 and all(q.then is not None for q in questions)
    assert not [q.text for q in questions if q.text in chain_prompt("x")]
    first = questions[:1]
    assert first[0].text == BEST_STORE
    split_right = Says(
        halves("Bu yıl en çok ciro yapan mağaza hangisi?", "BULUNAN vadesi geçmiş alacağı?"),
        FIND_STORE,
        answer(metric="vadesi_gecmis_alacak", filters=[{"dimension": "sube", "value": "Kütahya"}]),
    )
    (result,) = run(first, split_right, db, TODAY, two_step=True)
    assert result.outcome == "right"
    not_split = Says(ONE, answer(metric="vadesi_gecmis_alacak"))
    (result,) = run(first, not_split, db, TODAY, two_step=True)
    assert result.outcome == "wrong" and "not split" in result.note
