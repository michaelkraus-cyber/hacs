"""Tests of the Home Assistant side."""

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.vokabeltrainer.const import DOMAIN

WORDS = [{"de": "das Haus", "en": "house"}, {"de": "gehen", "en": "(to) go"}]


@pytest.fixture
async def entry(hass: HomeAssistant, hass_admin_user):
    hass.states.async_set("person.kind", "home", {"user_id": hass_admin_user.id,
                                                   "friendly_name": "Kind"})
    hass.states.async_set("notify.eltern", "unknown")
    config_entry = MockConfigEntry(
        domain=DOMAIN, title="Vokabeltrainer", data={},
        options={"learners": ["person.kind"], "foreign_language": "en-GB",
                 "stt_entity": "stt.home_assistant_cloud",
                 "notify_entity": "notify.eltern"},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    yield config_entry
    await hass.config_entries.async_unload(config_entry.entry_id)


async def test_config_flow(hass: HomeAssistant):
    hass.states.async_set("stt.home_assistant_cloud", "unknown")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"foreign_language": "en-US"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"foreign_language": "en-US"}
    await hass.async_block_till_done()
    assert "vokabeln" in hass.data["frontend_panels"]

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"foreign_language": "en-GB",
                            "stt_entity": "stt.home_assistant_cloud"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["stt_entity"] == "stt.home_assistant_cloud"

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.ABORT
    await hass.config_entries.async_unload(entry.entry_id)


async def test_learning_round_over_websocket(hass, entry, hass_ws_client, hass_admin_user):
    notify = async_mock_service(hass, "notify", "send_message")
    events = []
    hass.bus.async_listen(f"{DOMAIN}_daily_goal_reached", events.append)
    response = await hass.services.async_call(
        DOMAIN, "add_words", {"lesson": "Unit 1", "words": WORDS},
        blocking=True, return_response=True)
    assert response["added"] == 2 and response["lesson_created"]

    client = await hass_ws_client(hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"vokabeltrainer/{kind}", **data})
        message = await client.receive_json()
        assert message["success"], message
        return message["result"]

    await call("admin/settings/save", daily_goal=2, direction="de_en")
    overview = await call("overview")
    assert overview["stats"]["due"] == 2 and overview["is_admin"]
    assert overview["speech"]["stt_entity"] == "stt.home_assistant_cloud"
    assert overview["lessons"][0]["name"] == "Unit 1"
    assert hass.states.get("sensor.vokabeltrainer_kind_fallige_vokabeln").state == "2"

    session = await call("session/start")
    answers = {"das Haus": "the house", "gehen": "go"}
    for card in session["cards"]:
        result = await call("session/answer", session_id=session["session_id"],
                            word_id=card["word_id"], text=answers[card["prompt"]])
        assert result["correct"]
    summary = await call("session/finish", session_id=session["session_id"])
    assert summary["correct"] == 2 and summary["perfect"]
    await hass.async_block_till_done()

    assert hass.states.get("sensor.vokabeltrainer_kind_fallige_vokabeln").state == "0"
    assert hass.states.get("sensor.vokabeltrainer_kind_punkte").state == "55"
    assert hass.states.get("sensor.vokabeltrainer_kind_serie").state == "1"
    assert len(events) == 1 and events[0].data["name"] == hass_admin_user.name
    assert "Tagesziel" in notify[0].data["message"]

    reward = await call("admin/reward/save", name="Kino", cost=50, icon="🎬")
    redemption = await call("reward/redeem", reward_id=reward["id"])
    await hass.async_block_till_done()
    assert "Kino" in notify[-1].data["message"]
    admin = await call("admin/get")
    assert admin["redemptions"][0]["user_name"] == hass_admin_user.name
    assert admin["learners"][0]["stats"]["points"] == 5
    assert admin["lessons"][0]["words"][0].keys() == {"id", "de", "en", "example"}
    await call("admin/redemption/resolve", redemption_id=redemption["id"], status="rejected")
    assert (await call("overview"))["stats"]["points"] == 55

    await client.send_json_auto_id({"type": "vokabeltrainer/reward/redeem", "reward_id": "x"})
    message = await client.receive_json()
    assert not message["success"] and message["error"]["message"] == "Belohnung nicht gefunden."


async def test_children_cannot_use_admin_commands(hass, entry, hass_ws_client,
                                                  hass_read_only_access_token,
                                                  hass_read_only_user):
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "vokabeltrainer/overview"})
    message = await client.receive_json()
    assert message["success"] and not message["result"]["is_admin"]
    await client.send_json_auto_id({"type": "vokabeltrainer/admin/get"})
    message = await client.receive_json()
    assert not message["success"] and message["error"]["code"] == "unauthorized"

    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "add_words", {"lesson": "X", "words": WORDS}, blocking=True,
            context=Context(user_id=hass_read_only_user.id))


async def test_data_survives_a_reload(hass, entry, hass_storage):
    await hass.services.async_call(DOMAIN, "add_words", {"lesson": "Unit 1", "words": WORDS,
                                                         "active": False}, blocking=True)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert "vokabeln" not in hass.data["frontend_panels"]
    assert len(hass_storage[DOMAIN]["data"]["words"]) == 2
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    response = await hass.services.async_call(
        DOMAIN, "get_lessons", {"lesson": "unit 1"}, blocking=True, return_response=True)
    assert response == {"lessons": [{"name": "Unit 1", "active": False, "word_count": 2,
                                     "words": WORDS}]}
    await hass.services.async_call(DOMAIN, "set_lesson_active",
                                   {"lesson": "Unit 1", "active": True}, blocking=True)
    assert hass.states.get("sensor.vokabeltrainer_kind_fallige_vokabeln").state == "2"
