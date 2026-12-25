"""Constants for the Vokabeltrainer integration."""

from __future__ import annotations

DOMAIN = "vokabeltrainer"
VERSION = "0.2.0"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

PANEL_URL_PATH = "vokabeln"
PANEL_COMPONENT = "vokabeltrainer-panel"
STATIC_URL = "/vokabeltrainer_static"

CONF_LEARNERS = "learners"
CONF_STT_ENTITY = "stt_entity"
CONF_TTS_ENTITY = "tts_entity"
CONF_NOTIFY_ENTITY = "notify_entity"
CONF_FOREIGN_LANGUAGE = "foreign_language"

DEFAULT_FOREIGN_LANGUAGE = "en-GB"
NATIVE_LANGUAGE = "de-DE"
FOREIGN_LANGUAGES = ["en-GB", "en-US"]

SIGNAL_UPDATED = f"{DOMAIN}_updated"

EVENT_SESSION_FINISHED = f"{DOMAIN}_session_finished"
EVENT_GOAL_REACHED = f"{DOMAIN}_daily_goal_reached"
EVENT_REWARD_REDEEMED = f"{DOMAIN}_reward_redeemed"

# Leitner boxes: days until a word in box N is asked again. A word that was
# right five times in a row counts as mastered and then comes back rarely.
BOX_INTERVALS = [0, 1, 2, 4, 7, 14, 30, 60, 120]
MAX_BOX = len(BOX_INTERVALS) - 1
MASTERED_BOX = 5

POINTS_CORRECT = 10
POINTS_REPEAT = 3
POINTS_EXTRA = 2
POINTS_MASTERED = 20
POINTS_GOAL = 30
POINTS_STREAK_STEP = 5
POINTS_SESSION_DONE = 5
POINTS_SESSION_PERFECT = 20

DEFAULT_SETTINGS = {
    "daily_goal": 15,
    "session_size": 10,
    "direction": "mixed",
    "new_per_day": 5,
    "speak_examples": True,
}
DIRECTIONS = ["mixed", "de_en", "en_de"]
HISTORY_DAYS = 90
