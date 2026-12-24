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
