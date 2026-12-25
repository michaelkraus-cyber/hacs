"""Tests of the learning rules, without Home Assistant."""

from datetime import datetime, timedelta
import random

import pytest

from custom_components.vokabeltrainer.answers import check, normalize
from custom_components.vokabeltrainer.manager import Manager, VokabelError, level_for


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 1, 16, 0)

    def __call__(self):
        return self.now

    def next_day(self, days=1):
        self.now += timedelta(days=days)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def manager(clock):
    events = []
    mgr = Manager(now=clock, on_event=lambda kind, data: events.append((kind, data)),
                  rng=random.Random(1))
    mgr.events = events
    mgr.save_settings({"direction": "de_en", "daily_goal": 3, "session_size": 10})
    return mgr


def fill(manager, count=6, name="Unit 1"):
    words = [{"de": f"wort{i}", "en": f"word{i}"} for i in range(count)]
    return manager.add_words_by_name(name, words, None)


def answer_all(manager, session, *, wrong=()):
    for card in session["cards"]:
        word = manager.data["words"][card["word_id"]]
        text = "falsch" if word["en"] in wrong else word["en"]
        yield manager.answer("u1", session["session_id"], card["word_id"], text,
                             language="en-GB")


@pytest.mark.parametrize(
    ("answer", "expected", "lang", "ok"),
    [
        ("House", "house", "en-GB", True),
        ("the house.", "house", "en-GB", True),
        ("go", "(to) go", "en-GB", True),
        ("to go", "(to) go", "en-GB", True),
        ("to go", "go", "en-GB", True),
        ("colour", "colour; color", "en-GB", True),
        ("color", "colour / color", "en-GB", True),
        ("2", "two", "en-GB", True),
        ("don’t", "don't", "en-GB", True),
        ("Haus", "das Haus", "de", True),
        ("das Haus", "Haus", "de", True),
        ("Maedchen", "das Mädchen", "de", True),
        ("Straße", "die Strasse", "de", True),
        ("schön", "schön, hübsch", "de", True),
        ("hous", "house", "en-GB", False),
        ("", "house", "en-GB", False),
        ("the", "the", "en-GB", True),
        # Entries as they stand in vocabulary lists.
        ("children", "child, children", "en-GB", True),
        ("was", "be → was, were", "en-GB", True),
        ("has got", "have got, has got", "en-GB", True),
        ("Freundin", "der Freund, die Freundin", "de", True),
        ("euch", "dich, dir, euch, Sie, Ihnen", "de", True),
        ("you", "you (als Objekt)", "en-GB", True),
        ("Entschuldigung", "Entschuldigung! (Anrede)", "de", True),
        ("icecream", "ice cream", "en-GB", True),
        ("P.E.", "PE", "en-GB", True),
        ("twenty first", "twenty-first", "en-GB", True),
        ("o'clock", "o’clock", "en-GB", True),
        # A whole sentence is not split at its comma.
        ("no thank you", "No, thank you.", "en-GB", True),
        ("no", "No, thank you.", "en-GB", False),
        ("schön", "Schön, dich kennenzulernen.", "de", False),
        # A gap may be left out or filled.
        ("my name is", "My name is …", "en-GB", True),
        ("My name is Sam", "My name is …", "en-GB", True),
        ("name", "My name is …", "en-GB", False),
        ("what does house mean", "What does … mean?", "en-GB", True),
        ("what mean", "What does … mean?", "en-GB", False),
        ("Lieber Tom", "Liebe …, / Lieber …,", "de", True),
        ("dear", "Dear …,", "en-GB", True),
    ],
)
def test_check(answer, expected, lang, ok):
    assert check(answer, expected, lang)[0] is ok


def test_close_answer_is_flagged():
    assert check("hous", "house", "en-GB") == (False, True)
    assert check("cat", "house", "en-GB") == (False, False)
    assert normalize("  The  Big-House! ", "en") == "big house"


def test_words_are_not_added_twice(manager):
    first = fill(manager, 4)
    assert first["added"] == 4 and first["lesson_created"]
    again = manager.add_words_by_name("unit 1", [{"de": "Wort0", "en": "WORD0"},
                                                 {"de": "neu", "en": "new"},
                                                 {"de": "", "en": "x"}], None)
    assert again == {**again, "added": 1, "skipped": 2, "lesson_created": False}
    assert len(manager.data["lessons"]) == 1


def test_correct_answers_move_words_up_and_reach_goal(manager, clock):
    fill(manager, 4)
    session = manager.start_session("u1")
    assert len(session["cards"]) == 4
    assert all("word" not in card["prompt"] for card in session["cards"])
    results = list(answer_all(manager, session))
    assert [r["correct"] for r in results] == [True] * 4
    assert [r["points"] for r in results] == [10, 10, 10 + 30 + 5, 10]
    assert results[2]["goal_reached"] and not results[3]["goal_reached"]
    assert manager.events[0][0] == "goal"

    stats = manager.stats("u1")
    assert stats["due"] == 0 and stats["streak"] == 1 and stats["points"] == 75
    summary = manager.finish_session("u1", session["session_id"])
    # Fewer than five words: no bonus for the round.
    assert summary["bonus"] == 0 and summary["perfect"]
    assert manager.events[-1][0] == "session"

    # Nothing is due today, tomorrow everything is.
    assert manager.start_session("u1")["cards"] == []
    clock.next_day()
    assert manager.stats("u1")["due"] == 4


def test_wrong_answer_is_repeated_and_resets_the_box(manager, clock):
    fill(manager, 5)
    session = manager.start_session("u1")
    results = list(answer_all(manager, session, wrong={"word2"}))
    bad = next(r for r in results if not r["correct"])
    assert bad["repeat"] and bad["expected"] == "word2" and bad["points"] == 0
    word_id = next(w["id"] for w in manager.data["words"].values() if w["en"] == "word2")
    state = manager.data["progress"]["u1"]["words"][word_id]
    assert state["box"] == 0 and state["due"] == "2026-12-01"

    retry = manager.answer("u1", session["session_id"], word_id, "word2", language="en-GB")
    assert retry["correct"] and retry["points"] == 3
    assert state["box"] == 0 and state["due"] == "2026-12-02"
    summary = manager.finish_session("u1", session["session_id"])
    assert summary == {**summary, "correct": 4, "wrong": 1, "bonus": 5, "perfect": False}
    assert manager.hardest_words("u1")[0]["en"] == "word2"


def test_misheard_answer_can_be_said_again(manager):
    fill(manager, 1)
    session = manager.start_session("u1")
    word_id = session["cards"][0]["word_id"]
    first = manager.answer("u1", session["session_id"], word_id, "wort", language="en-GB",
                           final=False)
    assert not first["correct"] and not first["recorded"] and first["expected"] is None
    assert manager.data["progress"]["u1"]["words"] == {}
    second = manager.answer("u1", session["session_id"], word_id, "word0", language="en-GB",
                            final=False)
    assert second["correct"] and second["recorded"] and second["points"] == 10


def test_extra_practice_gives_few_points_and_keeps_the_box(manager):
    fill(manager, 3)
    session = manager.start_session("u1")
    list(answer_all(manager, session))
    again = manager.start_session("u1", mode="all")
    assert len(again["cards"]) == 3
    results = list(answer_all(manager, again))
    assert {r["points"] for r in results} == {2}
    assert {s["box"] for s in manager.data["progress"]["u1"]["words"].values()} == {1}


def test_word_is_mastered_after_five_spaced_repetitions(manager, clock):
    fill(manager, 1)
    points = []
    for days in (0, 1, 2, 4, 7):
        clock.next_day(days)
        session = manager.start_session("u1")
        assert len(session["cards"]) == 1, days
        points.append(next(answer_all(manager, session)))
    assert points[-1]["mastered"] and points[-1]["points"] == 30
    assert manager.stats("u1")["mastered"] == 1
    clock.next_day(13)
    assert manager.stats("u1")["due"] == 0
    clock.next_day(1)
    assert manager.stats("u1")["due"] == 1


def test_streak_grows_daily_and_is_lost_after_a_missed_day(manager, clock):
    fill(manager, 30)
    manager.save_settings({"session_size": 3})
    for expected in (1, 2):
        list(answer_all(manager, manager.start_session("u1")))
        assert manager.stats("u1")["streak"] == expected
        clock.next_day()
    assert manager.stats("u1")["streak"] == 2
    clock.next_day()
    assert manager.stats("u1")["streak"] == 0
    list(answer_all(manager, manager.start_session("u1")))
    stats = manager.stats("u1")
    assert stats["streak"] == 1 and stats["best_streak"] == 2


def test_inactive_lessons_are_not_asked(manager):
    result = fill(manager, 3)
    fill(manager, 2, "Unit 2")
    manager.save_lesson(result["lesson_id"], active=False)
    assert manager.stats("u1")["words"] == 2
    assert len(manager.start_session("u1")["cards"]) == 2
    assert [l["name"] for l in manager.lesson_summary("u1", only_active=True)] == ["Unit 2"]


def test_mixed_direction_asks_both_ways(manager):
    manager.save_settings({"direction": "mixed"})
    fill(manager, 20)
    cards = manager.start_session("u1", size=20)["cards"]
    assert {card["direction"] for card in cards} == {"de_en", "en_de"}
    card = next(c for c in cards if c["direction"] == "en_de")
    word = manager.data["words"][card["word_id"]]
    assert card["prompt"] == word["en"]
    session_id = next(iter(manager.sessions))
    assert manager.answer("u1", session_id, word["id"], word["de"], language="en-GB")["correct"]


def test_rewards_are_paid_with_points_and_refunded_when_rejected(manager):
    reward = manager.save_reward(None, "Eis essen", 50, "🍦")
    with pytest.raises(VokabelError):
        manager.redeem("u1", reward["id"])
    manager.adjust_points("u1", 120)
    first = manager.redeem("u1", reward["id"])
    second = manager.redeem("u1", reward["id"])
    assert manager.stats("u1")["points"] == 20
    assert manager.stats("u1")["points_total"] == 120
    assert manager.events[-1][0] == "redeemed"
    manager.resolve_redemption(first["id"], "fulfilled")
    manager.resolve_redemption(second["id"], "rejected")
    assert manager.stats("u1")["points"] == 70
    with pytest.raises(VokabelError):
        manager.resolve_redemption(second["id"], "fulfilled")
    assert [r["status"] for r in manager.redemptions("u1")] == ["rejected", "fulfilled"]


def test_deleting_a_lesson_removes_words_and_progress(manager):
    result = fill(manager, 3)
    list(answer_all(manager, manager.start_session("u1")))
    manager.delete_lesson(result["lesson_id"])
    assert manager.data["words"] == {} and manager.data["progress"]["u1"]["words"] == {}
    assert manager.stats("u1")["points"] > 0


def test_foreign_session_is_rejected(manager):
    fill(manager, 1)
    session = manager.start_session("u1")
    with pytest.raises(VokabelError):
        manager.answer("u2", session["session_id"], session["cards"][0]["word_id"], "x",
                       language="en-GB")


def test_levels():
    assert [level_for(p) for p in (0, 99, 100, 399, 400, 900)] == [1, 1, 2, 2, 3, 4]


def test_equally_right_entries_are_accepted(manager):
    manager.add_words_by_name(
        "Unit 1", [{"de": "müssen", "en": "must"}, {"de": "müssen", "en": "have to"}], None
    )
    session = manager.start_session("u1")
    card = session["cards"][0]
    other = "have to" if manager.data["words"][card["word_id"]]["en"] == "must" else "must"
    result = manager.answer("u1", session["session_id"], card["word_id"], other,
                            language="en-GB")
    assert result["correct"]


def test_new_words_come_in_daily_portions_after_repetitions(manager, clock):
    manager.save_settings({"daily_goal": 3, "new_per_day": 4, "session_size": 10})
    fill(manager, 20)
    assert manager.stats("u1")["due"] == 4
    assert manager.stats("u1")["new"] == 20

    first = manager.start_session("u1")
    assert len(first["cards"]) == 4
    assert all(card["is_new"] and card["intro"]["en"] for card in first["cards"])
    # Words are introduced in the order in which they were entered.
    assert sorted(card["intro"]["en"] for card in first["cards"]) == [
        "word0", "word1", "word2", "word3",
    ]
    list(answer_all(manager, first))
    stats = manager.stats("u1")
    assert (stats["due"], stats["new"], stats["seen"]) == (0, 16, 4)
    assert manager.start_session("u1")["cards"] == []

    clock.next_day()
    second = manager.start_session("u1")
    new = [card for card in second["cards"] if card["is_new"]]
    assert len(second["cards"]) == 8 and len(new) == 4
    assert "intro" not in next(card for card in second["cards"] if not card["is_new"])


def test_more_new_words_come_while_the_daily_goal_is_out_of_reach(manager):
    manager.save_settings({"daily_goal": 6, "new_per_day": 2})
    fill(manager, 20)
    assert manager.stats("u1")["due"] == 6
    session = manager.start_session("u1")
    results = list(answer_all(manager, session))
    assert results[-1]["goal_reached"]
    assert manager.stats("u1")["due"] == 0


def test_new_words_can_be_learned_ahead_on_request(manager):
    manager.save_settings({"new_per_day": 2, "daily_goal": 2})
    fill(manager, 8)
    list(answer_all(manager, manager.start_session("u1")))
    ahead = manager.start_session("u1", "new")
    assert len(ahead["cards"]) == 6
    assert manager.start_session("u1", "all")["cards"]  # only words seen before
    assert all(not card["is_new"] for card in manager.start_session("u1", "all")["cards"])


def test_new_words_follow_the_lesson_order(manager):
    manager.save_settings({"new_per_day": 3, "daily_goal": 1, "session_size": 3})
    for name in ("10 Tiere", "02 Familie", "01 Start"):
        manager.add_words_by_name(name, [{"de": f"{name} {i}", "en": f"{name} en {i}"}
                                         for i in range(3)], None)
    session = manager.start_session("u1")
    assert {card["lesson"] for card in session["cards"]} == {"01 Start"}
    assert [lesson["name"] for lesson in manager.lesson_summary("u1", only_active=True)] == [
        "01 Start", "02 Familie", "10 Tiere",
    ]
    summary = {lesson["name"]: lesson for lesson in manager.lesson_summary("u1", only_active=True)}
    assert summary["01 Start"]["due"] == 3 and summary["02 Familie"]["due"] == 0
    assert summary["10 Tiere"]["new"] == 3


def test_a_learned_word_comes_back_rarely(manager, clock):
    manager.save_settings({"daily_goal": 1})
    fill(manager, 1)
    word_id = next(iter(manager.data["words"]))
    gaps = []
    for _ in range(9):
        session = manager.start_session("u1")
        assert len(session["cards"]) == 1
        list(answer_all(manager, session))
        state = manager.data["progress"]["u1"]["words"][word_id]
        gap = (datetime.fromisoformat(state["due"]) - clock.now).days + 1
        gaps.append(gap)
        # Not asked again before it is due.
        clock.next_day(gap - 1)
        assert manager.start_session("u1")["cards"] == []
        clock.next_day(1)
    assert gaps == [1, 2, 4, 7, 14, 30, 60, 120, 120]
    assert manager.stats("u1")["mastered"] == 1


def test_the_bonus_for_a_learned_word_is_paid_once(manager, clock):
    manager.save_settings({"daily_goal": 99})
    fill(manager, 1)
    word_id = next(iter(manager.data["words"]))

    def play(text="word0"):
        session = manager.start_session("u1")
        result = manager.answer("u1", session["session_id"], word_id, text, language="en-GB")
        state = manager.data["progress"]["u1"]["words"][word_id]
        clock.now = datetime.fromisoformat(state["due"]) + timedelta(hours=16)
        return result

    results = [play() for _ in range(5)]
    assert [r["mastered"] for r in results] == [False, False, False, False, True]
    assert play("falsch")["repeat"]
    assert manager.stats("u1")["mastered"] == 0
    again = [play() for _ in range(6)]
    assert not any(r["mastered"] for r in again)
    assert manager.stats("u1")["mastered"] == 1


def test_example_sentences_are_kept_and_can_be_added_later(manager):
    result = manager.add_words_by_name("Unit 1", [{"de": "das Regal", "en": "shelf"}], None)
    assert result["added"] == 1
    result = manager.add_words_by_name(
        "Unit 1", [{"de": "das Regal", "en": "shelf", "example": "The book is on the shelf."}],
        None,
    )
    assert (result["added"], result["updated"], result["skipped"]) == (0, 1, 0)
    session = manager.start_session("u1")
    card = session["cards"][0]
    assert card["intro"]["example"] == "The book is on the shelf."
    answer = manager.answer("u1", session["session_id"], card["word_id"], "shelf",
                            language="en-GB")
    assert answer["example"] == "The book is on the shelf."
