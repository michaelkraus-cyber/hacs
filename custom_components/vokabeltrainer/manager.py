"""Data and learning logic of the Vokabeltrainer."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
import math
import random
import re
from typing import Any
import uuid

from .answers import check
from .const import (
    BOX_INTERVALS,
    DEFAULT_SETTINGS,
    DIRECTIONS,
    HISTORY_DAYS,
    MASTERED_BOX,
    MAX_BOX,
    POINTS_CORRECT,
    POINTS_EXTRA,
    POINTS_GOAL,
    POINTS_MASTERED,
    POINTS_REPEAT,
    POINTS_SESSION_DONE,
    POINTS_SESSION_PERFECT,
    POINTS_STREAK_STEP,
)


class VokabelError(Exception):
    """An error whose message is shown to the user."""


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def empty_data() -> dict[str, Any]:
    """Return the structure of a new store."""
    return {
        "lessons": {},
        "words": {},
        "progress": {},
        "rewards": {},
        "redemptions": [],
        "settings": dict(DEFAULT_SETTINGS),
    }


def _natural(text: str) -> list[Any]:
    """Sort key that puts 'Unit 2' before 'Unit 10'."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text.lower())]


def level_for(points_total: int) -> int:
    """Level 2 starts at 100 points, level 3 at 400, level 4 at 900."""
    return 1 + int(math.sqrt(max(points_total, 0) / 100))


def level_floor(level: int) -> int:
    """Points at which a level starts."""
    return (level - 1) ** 2 * 100


class Manager:
    """Holds all data and applies the learning rules.

    The class has no Home Assistant dependency so the rules can be tested
    on their own. `on_change` is called after every change that has to be
    saved, `on_event` with (event_type, data) for things worth announcing.
    """

    def __init__(
        self,
        data: dict[str, Any] | None = None,
        *,
        now: Callable[[], datetime] = datetime.now,
        on_change: Callable[[], None] | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.data = empty_data()
        if data:
            self.data.update(data)
        self.data["settings"] = {**DEFAULT_SETTINGS, **self.data.get("settings", {})}
        self._now = now
        self._on_change = on_change or (lambda: None)
        self._on_event = on_event or (lambda _type, _data: None)
        self._rng = rng or random.Random()
        self.sessions: dict[str, dict[str, Any]] = {}

    # ----------------------------------------------------------------- helpers

    def today(self) -> date:
        """Return the local date."""
        return self._now().date()

    def _changed(self) -> None:
        self._on_change()

    def _progress(self, user_id: str) -> dict[str, Any]:
        progress = self.data["progress"].setdefault(user_id, {})
        progress.setdefault("words", {})
        progress.setdefault("points", 0)
        progress.setdefault("points_total", 0)
        progress.setdefault("streak", 0)
        progress.setdefault("best_streak", 0)
        progress.setdefault("last_goal_day", None)
        progress.setdefault("history", {})
        return progress

    def _day(self, progress: dict[str, Any]) -> dict[str, int]:
        key = self.today().isoformat()
        history = progress["history"]
        if key not in history:
            history[key] = {"correct": 0, "wrong": 0, "points": 0, "new": 0}
            limit = (self.today() - timedelta(days=HISTORY_DAYS)).isoformat()
            for old in [day for day in history if day < limit]:
                del history[old]
        return history[key]

    def _add_points(self, progress: dict[str, Any], points: int) -> None:
        progress["points"] += points
        progress["points_total"] += points
        self._day(progress)["points"] += points

    def _current_streak(self, progress: dict[str, Any]) -> int:
        """Return the streak, which is lost after a day without the goal."""
        last = progress.get("last_goal_day")
        if not last:
            return 0
        if date.fromisoformat(last) < self.today() - timedelta(days=1):
            return 0
        return progress["streak"]

    def _is_due(self, state: dict[str, Any] | None) -> bool:
        if not state:
            return True
        return state.get("due", "") <= self.today().isoformat()

    def _active_words(self, lesson_ids: list[str] | None = None) -> list[dict[str, Any]]:
        lessons = self.data["lessons"]
        return [
            word
            for word in self.data["words"].values()
            if (lesson := lessons.get(word["lesson_id"]))
            and lesson["active"]
            and (not lesson_ids or word["lesson_id"] in lesson_ids)
        ]

    def _new_left(self, progress: dict[str, Any]) -> int:
        """How many more new words may be introduced today.

        The daily share, and more only while repetitions alone are too few
        to reach the daily goal.
        """
        settings = self.data["settings"]
        today = progress["history"].get(self.today().isoformat(), {})
        share = settings["new_per_day"] - today.get("new", 0)
        states = progress["words"]
        reviews = sum(
            1
            for word in self._active_words()
            if word["id"] in states and self._is_due(states[word["id"]])
        )
        to_goal = settings["daily_goal"] - today.get("correct", 0) - reviews
        return max(share, to_goal, 0)

    def _new_words(
        self, states: dict[str, Any], lesson_ids: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Words never asked, in the order in which they are introduced.

        The lesson created last comes first, so words from the current
        school unit are not stuck behind an older backlog. Lessons created
        on the same day follow their names, words the order of entry.
        """
        lessons = self.data["lessons"]

        def rank(lesson_id: str) -> tuple:
            lesson = lessons[lesson_id]
            day = date.fromisoformat(lesson["created"][:10]).toordinal()
            return (-day, _natural(lesson["name"]))

        fresh = [w for w in self._active_words(lesson_ids) if w["id"] not in states]
        fresh.sort(key=lambda word: rank(word["lesson_id"]))
        return fresh

    # ------------------------------------------------------------------ lessons

    def find_lesson(self, name: str) -> dict[str, Any] | None:
        """Find a lesson by its name, ignoring case."""
        wanted = name.strip().lower()
        for lesson in self.data["lessons"].values():
            if lesson["name"].strip().lower() == wanted:
                return lesson
        return None

    def save_lesson(
        self, lesson_id: str | None, name: str | None = None, active: bool | None = None
    ) -> dict[str, Any]:
        """Create or change a lesson."""
        lessons = self.data["lessons"]
        if lesson_id is None:
            if not name or not name.strip():
                raise VokabelError("Die Lektion braucht einen Namen.")
            lesson = {
                "id": _new_id(),
                "name": name.strip(),
                "active": True if active is None else active,
                "created": self._now().isoformat(timespec="seconds"),
            }
            lessons[lesson["id"]] = lesson
        else:
            lesson = lessons.get(lesson_id)
            if lesson is None:
                raise VokabelError("Lektion nicht gefunden.")
            if name is not None:
                if not name.strip():
                    raise VokabelError("Die Lektion braucht einen Namen.")
                lesson["name"] = name.strip()
            if active is not None:
                lesson["active"] = active
        self._changed()
        return lesson

    def delete_lesson(self, lesson_id: str) -> None:
        """Delete a lesson with its words and their progress."""
        if lesson_id not in self.data["lessons"]:
            raise VokabelError("Lektion nicht gefunden.")
        del self.data["lessons"][lesson_id]
        for word_id in [
            wid for wid, w in self.data["words"].items() if w["lesson_id"] == lesson_id
        ]:
            self._drop_word(word_id)
        self._changed()

    # -------------------------------------------------------------------- words

    def _drop_word(self, word_id: str) -> None:
        self.data["words"].pop(word_id, None)
        for progress in self.data["progress"].values():
            progress.get("words", {}).pop(word_id, None)

    def save_words(self, lesson_id: str, words: list[dict[str, Any]]) -> dict[str, int]:
        """Add words to a lesson or change them.

        A word without id that the lesson already holds (same German and
        English text) is not added twice.
        """
        if lesson_id not in self.data["lessons"]:
            raise VokabelError("Lektion nicht gefunden.")
        store = self.data["words"]
        existing = {
            (w["de"].strip().lower(), w["en"].strip().lower()): w
            for w in store.values()
            if w["lesson_id"] == lesson_id
        }
        added = updated = skipped = 0
        for item in words:
            german = str(item.get("de", "")).strip()
            english = str(item.get("en", "")).strip()
            example = item.get("example")
            if example is not None:
                example = str(example).strip()
            if not german or not english:
                skipped += 1
                continue
            word_id = item.get("id")
            if word_id:
                word = store.get(word_id)
                if word is None or word["lesson_id"] != lesson_id:
                    skipped += 1
                    continue
                word["de"], word["en"] = german, english
                if example is not None:
                    word["example"] = example
                updated += 1
                continue
            key = (german.lower(), english.lower())
            if key in existing:
                # Known word: only an example sentence can still be added.
                known = existing[key]
                if example and known.get("example") != example:
                    known["example"] = example
                    updated += 1
                else:
                    skipped += 1
                continue
            new_id = _new_id()
            store[new_id] = {
                "id": new_id,
                "lesson_id": lesson_id,
                "de": german,
                "en": english,
                "example": example or "",
                "created": self._now().isoformat(timespec="seconds"),
            }
            existing[key] = store[new_id]
            added += 1
        self._changed()
        return {"added": added, "updated": updated, "skipped": skipped}

    def delete_word(self, word_id: str) -> None:
        """Delete one word."""
        if word_id not in self.data["words"]:
            raise VokabelError("Vokabel nicht gefunden.")
        self._drop_word(word_id)
        self._changed()

    def add_words_by_name(
        self, lesson_name: str, words: list[dict[str, Any]], active: bool | None
    ) -> dict[str, Any]:
        """Add words to the lesson with this name, creating it if needed."""
        lesson = self.find_lesson(lesson_name)
        created = lesson is None
        if lesson is None:
            lesson = self.save_lesson(None, lesson_name, active)
        elif active is not None:
            lesson["active"] = active
        result = self.save_words(lesson["id"], words)
        return {
            **result,
            "lesson_id": lesson["id"],
            "lesson": lesson["name"],
            "lesson_created": created,
            "active": lesson["active"],
        }

    # ----------------------------------------------------------------- settings

    def save_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Change settings."""
        settings = self.data["settings"]
        if "daily_goal" in changes:
            settings["daily_goal"] = max(1, min(200, int(changes["daily_goal"])))
        if "session_size" in changes:
            settings["session_size"] = max(3, min(50, int(changes["session_size"])))
        if "direction" in changes:
            if changes["direction"] not in DIRECTIONS:
                raise VokabelError("Unbekannte Abfragerichtung.")
            settings["direction"] = changes["direction"]
        if "new_per_day" in changes:
            settings["new_per_day"] = max(0, min(100, int(changes["new_per_day"])))
        if "speak_examples" in changes:
            settings["speak_examples"] = bool(changes["speak_examples"])
        self._changed()
        return settings

    # ------------------------------------------------------------------- stats

    def stats(self, user_id: str) -> dict[str, Any]:
        """Return the numbers shown to a learner."""
        progress = self._progress(user_id)
        today = progress["history"].get(self.today().isoformat(), {})
        words = self._active_words()
        states = progress["words"]
        reviews = sum(
            1 for word in words if word["id"] in states and self._is_due(states[word["id"]])
        )
        new = sum(1 for word in words if word["id"] not in states)
        new_today = min(new, self._new_left(progress))
        due = reviews + new_today
        mastered = sum(
            1
            for word in words
            if states.get(word["id"], {}).get("box", 0) >= MASTERED_BOX
        )
        hard = sum(1 for word in words if states.get(word["id"], {}).get("wrong", 0) > 0)
        level = level_for(progress["points_total"])
        goal = self.data["settings"]["daily_goal"]
        return {
            "points": progress["points"],
            "points_total": progress["points_total"],
            "level": level,
            "level_floor": level_floor(level),
            "level_next": level_floor(level + 1),
            "streak": self._current_streak(progress),
            "best_streak": progress["best_streak"],
            "today_correct": today.get("correct", 0),
            "today_wrong": today.get("wrong", 0),
            "today_points": today.get("points", 0),
            "daily_goal": goal,
            "goal_reached": progress.get("last_goal_day") == self.today().isoformat(),
            "due": due,
            "reviews": reviews,
            "new": new,
            "new_today": new_today,
            "seen": len(words) - new,
            "mastered": mastered,
            "hard": hard,
            "words": len(words),
        }

    def lesson_summary(self, user_id: str, *, only_active: bool) -> list[dict[str, Any]]:
        """Return the lessons with the learner's progress in each."""
        progress = self._progress(user_id)
        states = progress["words"]
        # Today's new words go to the lessons that are next in line.
        new_today: dict[str, int] = {}
        for word in self._new_words(states)[: self._new_left(progress)]:
            new_today[word["lesson_id"]] = new_today.get(word["lesson_id"], 0) + 1
        result = []
        for lesson in self.data["lessons"].values():
            if only_active and not lesson["active"]:
                continue
            words = [
                w for w in self.data["words"].values() if w["lesson_id"] == lesson["id"]
            ]
            boxes = [
                min(states.get(w["id"], {}).get("box", 0), MASTERED_BOX) for w in words
            ]
            reviews = sum(
                1 for w in words if w["id"] in states and self._is_due(states[w["id"]])
            )
            result.append(
                {
                    "id": lesson["id"],
                    "name": lesson["name"],
                    "active": lesson["active"],
                    "created": lesson["created"],
                    "words": len(words),
                    "new": sum(1 for w in words if w["id"] not in states),
                    "due": reviews
                    + (new_today.get(lesson["id"], 0) if lesson["active"] else 0),
                    "mastered": sum(1 for box in boxes if box >= MASTERED_BOX),
                    "progress": round(sum(boxes) / (len(boxes) * MASTERED_BOX), 3)
                    if boxes
                    else 0,
                }
            )
        result.sort(
            key=lambda item: (
                -date.fromisoformat(item["created"][:10]).toordinal(),
                _natural(item["name"]),
            )
        )
        return result

    def history(self, user_id: str, days: int = 14) -> list[dict[str, Any]]:
        """Return the last days, oldest first."""
        history = self._progress(user_id)["history"]
        result = []
        for offset in range(days - 1, -1, -1):
            day = (self.today() - timedelta(days=offset)).isoformat()
            result.append(
                {
                    "day": day,
                    **{"correct": 0, "wrong": 0, "points": 0, "new": 0, **history.get(day, {})},
                }
            )
        return result

    def hardest_words(self, user_id: str, limit: int = 15) -> list[dict[str, Any]]:
        """Return the words answered wrong most often."""
        states = self._progress(user_id)["words"]
        rows = []
        for word_id, state in states.items():
            word = self.data["words"].get(word_id)
            if word and state.get("wrong", 0) > 0:
                rows.append(
                    {
                        "id": word_id,
                        "de": word["de"],
                        "en": word["en"],
                        "wrong": state["wrong"],
                        "correct": state.get("correct", 0),
                        "box": state.get("box", 0),
                    }
                )
        rows.sort(key=lambda row: (-row["wrong"], row["correct"]))
        return rows[:limit]

    # ---------------------------------------------------------------- sessions

    def start_session(
        self,
        user_id: str,
        mode: str = "due",
        lesson_ids: list[str] | None = None,
        size: int | None = None,
    ) -> dict[str, Any]:
        """Pick the words for a round of questions."""
        size = size or self.data["settings"]["session_size"]
        progress = self._progress(user_id)
        states = progress["words"]
        words = self._active_words(lesson_ids)
        seen = [w for w in words if w["id"] in states]

        if mode == "due":
            # Repetitions first, the longest overdue first, then today's
            # share of new words.
            pool = sorted(
                (w for w in seen if self._is_due(states[w["id"]])),
                key=lambda w: (states[w["id"]]["due"], states[w["id"]]["box"]),
            )[:size]
            room = min(size - len(pool), self._new_left(progress))
            if room > 0:
                pool += self._new_words(states, lesson_ids)[:room]
        elif mode == "new":
            # Asked for on purpose: more new words than the daily share.
            pool = self._new_words(states, lesson_ids)[:size]
        elif mode == "hard":
            pool = sorted(
                (w for w in words if states.get(w["id"], {}).get("wrong", 0) > 0),
                key=lambda w: (
                    -states[w["id"]]["wrong"] + states[w["id"]].get("correct", 0)
                ),
            )[:size]
        elif mode == "all":
            pool = list(seen)
            self._rng.shuffle(pool)
            pool.sort(key=lambda w: not self._is_due(states[w["id"]]))
            pool = pool[:size]
        else:
            raise VokabelError("Unbekannte Übungsart.")

        self._rng.shuffle(pool)
        direction = self.data["settings"]["direction"]
        cards = []
        for word in pool:
            way = direction if direction != "mixed" else self._rng.choice(("de_en", "en_de"))
            card = {
                "word_id": word["id"],
                "direction": way,
                "prompt": word["de"] if way == "de_en" else word["en"],
                "lesson": self.data["lessons"][word["lesson_id"]]["name"],
                "is_new": word["id"] not in states,
            }
            if card["is_new"]:
                # A new word is shown before it is asked.
                card["intro"] = {
                    "de": word["de"],
                    "en": word["en"],
                    "example": word.get("example", ""),
                }
            cards.append(card)

        session_id = _new_id()
        # One open session per learner is enough.
        for old in [sid for sid, s in self.sessions.items() if s["user_id"] == user_id]:
            del self.sessions[old]
        self.sessions[session_id] = {
            "user_id": user_id,
            "cards": {card["word_id"]: card for card in cards},
            "tries": {},
            "done": set(),
            "correct": 0,
            "wrong": 0,
            "points": 0,
        }
        return {"session_id": session_id, "cards": cards}

    def answer(
        self,
        user_id: str,
        session_id: str,
        word_id: str,
        text: str,
        *,
        language: str,
        final: bool = True,
    ) -> dict[str, Any]:
        """Check an answer and, if it counts, record it.

        `language` is the foreign language, e.g. 'en-GB'. With final=False a
        wrong answer is not recorded, so a misheard word can be said again.
        """
        session = self.sessions.get(session_id)
        if session is None or session["user_id"] != user_id:
            raise VokabelError("Diese Runde ist abgelaufen. Bitte starte eine neue.")
        card = session["cards"].get(word_id)
        word = self.data["words"].get(word_id)
        if card is None or word is None:
            raise VokabelError("Diese Vokabel gehört nicht zur Runde.")

        to_foreign = card["direction"] == "de_en"
        asked, wanted = ("de", "en") if to_foreign else ("en", "de")
        expected = word[wanted]
        # Another entry with the very same question is just as right:
        # "müssen" may be answered with "must" or "have to".
        question = word[asked].strip().casefold()
        also = tuple(
            other[wanted]
            for other in self._active_words()
            if other["id"] != word_id and other[asked].strip().casefold() == question
        )
        correct, close = check(text, expected, language if to_foreign else "de", also)
        result: dict[str, Any] = {
            "correct": correct,
            "close": close,
            "recorded": correct or final,
            "expected": expected,
            "example": word.get("example", ""),
            "heard": text,
            "points": 0,
            "repeat": False,
            "mastered": False,
            "goal_reached": False,
        }
        if not result["recorded"]:
            result["expected"] = None
            result["example"] = ""
            return result
        if word_id in session["done"]:
            # Already answered correctly in this round: nothing to record.
            result["stats"] = self.stats(user_id)
            return result

        progress = self._progress(user_id)
        states = progress["words"]
        state = states.get(word_id)
        first_try = word_id not in session["tries"]
        session["tries"][word_id] = session["tries"].get(word_id, 0) + 1
        was_due = self._is_due(state)
        today = self.today()
        tomorrow = (today + timedelta(days=1)).isoformat()
        day = self._day(progress)
        if state is None:
            state = states[word_id] = {"box": 0, "due": "", "correct": 0, "wrong": 0}
            day["new"] = day.get("new", 0) + 1
        points = 0

        if correct:
            session["done"].add(word_id)
            state["correct"] += 1
            day["correct"] += 1
            if not first_try:
                points = POINTS_REPEAT
                state["due"] = tomorrow
            elif was_due:
                points = POINTS_CORRECT
                was_mastered = state.get("mastered", state["box"] >= MASTERED_BOX)
                state["box"] = min(state["box"] + 1, MAX_BOX)
                state["due"] = (
                    today + timedelta(days=BOX_INTERVALS[state["box"]])
                ).isoformat()
                if state["box"] >= MASTERED_BOX and not was_mastered:
                    # The bonus is paid once per word, not again after a slip.
                    state["mastered"] = True
                    points += POINTS_MASTERED
                    result["mastered"] = True
            else:
                points = POINTS_EXTRA
            session["correct"] += first_try
        else:
            state["wrong"] += 1
            day["wrong"] += 1
            state["box"] = 0
            state["due"] = today.isoformat()
            result["repeat"] = True
            session["wrong"] += first_try
        state["last"] = self._now().isoformat(timespec="seconds")

        goal = self.data["settings"]["daily_goal"]
        if (
            correct
            and day["correct"] >= goal
            and progress.get("last_goal_day") != today.isoformat()
        ):
            streak = self._current_streak(progress) + 1
            progress["streak"] = streak
            progress["best_streak"] = max(progress["best_streak"], streak)
            progress["last_goal_day"] = today.isoformat()
            bonus = POINTS_GOAL + POINTS_STREAK_STEP * min(streak, 7)
            points += bonus
            result["goal_reached"] = True
            result["goal_bonus"] = bonus
            self._on_event(
                "goal", {"user_id": user_id, "streak": streak, "correct": day["correct"]}
            )

        if points:
            self._add_points(progress, points)
            session["points"] += points
        result["points"] = points
        result["stats"] = self.stats(user_id)
        self._changed()
        return result

    def finish_session(self, user_id: str, session_id: str) -> dict[str, Any]:
        """Close a round and award the bonus for finishing it."""
        session = self.sessions.get(session_id)
        if session is None or session["user_id"] != user_id:
            raise VokabelError("Diese Runde ist abgelaufen.")
        del self.sessions[session_id]
        total = len(session["cards"])
        complete = total > 0 and len(session["done"]) == total
        bonus = 0
        if complete and total >= 5:
            bonus = POINTS_SESSION_PERFECT if session["wrong"] == 0 else POINTS_SESSION_DONE
            self._add_points(self._progress(user_id), bonus)
            self._changed()
        summary = {
            "words": total,
            "correct": session["correct"],
            "wrong": session["wrong"],
            "points": session["points"] + bonus,
            "bonus": bonus,
            "perfect": complete and session["wrong"] == 0,
            "complete": complete,
            "stats": self.stats(user_id),
        }
        if session["tries"]:
            self._on_event("session", {"user_id": user_id, **{k: v for k, v in summary.items() if k != "stats"}})
        return summary

    # ----------------------------------------------------------------- rewards

    def save_reward(
        self, reward_id: str | None, name: str, cost: int, icon: str = ""
    ) -> dict[str, Any]:
        """Create or change a reward."""
        if not name.strip():
            raise VokabelError("Die Belohnung braucht einen Namen.")
        if cost < 1:
            raise VokabelError("Die Belohnung muss mindestens 1 Punkt kosten.")
        rewards = self.data["rewards"]
        if reward_id is None:
            reward_id = _new_id()
        elif reward_id not in rewards:
            raise VokabelError("Belohnung nicht gefunden.")
        rewards[reward_id] = {
            "id": reward_id,
            "name": name.strip(),
            "cost": int(cost),
            "icon": icon.strip()[:8],
        }
        self._changed()
        return rewards[reward_id]

    def delete_reward(self, reward_id: str) -> None:
        """Delete a reward. Redemptions already made are kept."""
        if self.data["rewards"].pop(reward_id, None) is None:
            raise VokabelError("Belohnung nicht gefunden.")
        self._changed()

    def redeem(self, user_id: str, reward_id: str) -> dict[str, Any]:
        """Spend points on a reward. An admin confirms it afterwards."""
        reward = self.data["rewards"].get(reward_id)
        if reward is None:
            raise VokabelError("Belohnung nicht gefunden.")
        progress = self._progress(user_id)
        if progress["points"] < reward["cost"]:
            raise VokabelError("Dafür reichen deine Punkte noch nicht.")
        progress["points"] -= reward["cost"]
        redemption = {
            "id": _new_id(),
            "user_id": user_id,
            "reward_id": reward_id,
            "name": reward["name"],
            "icon": reward["icon"],
            "cost": reward["cost"],
            "time": self._now().isoformat(timespec="seconds"),
            "status": "pending",
        }
        self.data["redemptions"].append(redemption)
        del self.data["redemptions"][:-200]
        self._changed()
        self._on_event("redeemed", dict(redemption))
        return redemption

    def resolve_redemption(self, redemption_id: str, status: str) -> dict[str, Any]:
        """Mark a redemption as fulfilled, or reject it and refund the points."""
        if status not in ("fulfilled", "rejected"):
            raise VokabelError("Unbekannter Status.")
        for redemption in self.data["redemptions"]:
            if redemption["id"] == redemption_id:
                break
        else:
            raise VokabelError("Einlösung nicht gefunden.")
        if redemption["status"] != "pending":
            raise VokabelError("Diese Einlösung ist schon erledigt.")
        redemption["status"] = status
        if status == "rejected":
            self._progress(redemption["user_id"])["points"] += redemption["cost"]
        self._changed()
        return redemption

    def redemptions(self, user_id: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """Return redemptions, newest first."""
        rows = [
            r for r in self.data["redemptions"] if user_id is None or r["user_id"] == user_id
        ]
        return rows[::-1][:limit]

    def adjust_points(self, user_id: str, delta: int) -> int:
        """Give or take points by hand."""
        progress = self._progress(user_id)
        progress["points"] = max(0, progress["points"] + delta)
        if delta > 0:
            progress["points_total"] += delta
        self._changed()
        return progress["points"]
