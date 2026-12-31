from datetime import datetime, time

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.smart_tv_guide.const import API_URL, DOMAIN
from custom_components.smart_tv_guide.guide import Favorite, choices, parse_programmes

D = "2026-12-31"


def row(start, stop, title, desc="", day=D):
    return {
        "start": f"{day}T{start}:00+07:00",
        "stop": f"{day}T{stop}:00+07:00",
        "title": title,
        "description": desc,
        "thumbnail": "https://x/1.png",
    }


VTV1 = [
    row("17:30", "18:00", "Chuyển động 24h", "Chuyển động 24h (tối) 31/12/2026"),
    row("18:00", "19:00", "Việt Nam hôm nay", "Việt Nam hôm nay 31/12/2026"),
    row("19:00", "19:40", "Thời sự", "Thời sự 19h 31/12/2026"),
    row("22:00", "22:30", "Chuyển động cuối ngày"),
]
VTV3 = [
    row("19:00", "19:55", "Thời sự", "Thời sự (V3) 31/12/2026"),
    row("20:00", "20:50", "Phim truyện (20h00)", "Tình khúc bản Gió - Tập 7/24"),
    row("20:55", "21:55", "Gia đình Haha", "Tập 3"),
]


def programme(title, desc="", at="20:00"):
    return parse_programmes("vtv3hd", [row(at, "23:59", title, desc)])[0]


def test_text():
    film = programme("Phim truyện (20h00)", "Tình khúc bản Gió - Tập 7/24")
    assert film.spoken == "Phim truyện, Tình khúc bản Gió - Tập 7"
    assert film.name == "Phim truyện (20h00): Tình khúc bản Gió - Tập 7/24"
    news = programme("Thời sự", "Thời sự 19h 31/12/2026")
    assert (news.spoken, news.name) == ("Thời sự", "Thời sự 19h 31/12/2026")


def test_series_and_choices():
    def series(title, desc):
        return programme(title, desc).series

    assert series("Phim truyện (20h00)", "Tình khúc bản Gió - Tập 7/24") == "Tình khúc bản Gió"
    assert series("Khám phá thế giới", "Cuộc sống 2.0.Tập 3") == "Cuộc sống 2.0"
    assert series("Phim truyện", "Bộ ba lão làng - Tập  21") == "Bộ ba lão làng"
    assert series("Vận may gọi tên ai", "Vận may gọi tên ai ? Tập 18 Mùa 2") is None
    assert series("Học tập và thực hành", "Sáng mãi niềm tin") is None
    assert series("Gia đình Haha", "Tập 3") is None
    rows = [
        row("20:00", "20:50", "Phim truyện", "Lụa - Tập 1"),
        row("21:00", "21:50", "PHIM TRUYỆN", "Lụa - Tập 2/9"),
    ]
    found = choices([*parse_programmes("a", rows), *parse_programmes("b", rows[:1])], {"a": "VTV1"})
    assert found == {
        "Lụa": "Lụa (VTV1 20:00, 21:00; b 20:00)",
        "Phim truyện": "Phim truyện (VTV1, b)",
    }


def test_parse_bad_rows():
    good = row("20:00", "21:00", "A")
    bad = [{}, {**good, "start": None}, {**good, "title": None}, {**good, "stop": good["start"]}]
    assert [p.title for p in parse_programmes("x", [*bad, good, good])] == ["A"]


def test_match():
    haha = programme("Gia đình Haha")
    assert Favorite(("gia đình haha",)).matches(haha)
    assert not Favorite(("gia đình haha",), exclude=("HAHA",)).matches(haha)
    assert not Favorite(("haha",), channels=("vtv1hd",)).matches(haha)
    assert not Favorite(("Chuyển động 24h",)).matches(programme("Chuyển động cuối ngày"))
    assert not Favorite(("haha",), after=time(17), before=time(20)).matches(haha)
    night = Favorite(("haha",), after=time(22), before=time(1))
    assert not night.matches(haha)
    assert night.matches(programme("Haha", at="23:00")) and night.matches(programme("Haha", at="00:30"))


class Clock:
    def __init__(self, hass, freezer):
        self.hass, self.freezer = hass, freezer

    async def __call__(self, at):
        self.freezer.move_to(datetime.fromisoformat(f"{D}T{at}+07:00"))
        async_fire_time_changed(self.hass, dt_util.utcnow())
        await self.hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def clock(hass, freezer):
    await hass.config.async_set_time_zone("Asia/Ho_Chi_Minh")
    freezer.move_to(f"{D}T17:45:00+07:00")
    return Clock(hass, freezer)


def mock_api(aioclient_mock, **kwargs):
    names = [{"id": "vtv1hd", "name": "VTV1"}, {"id": "vtv3hd", "name": "VTV3"}]
    aioclient_mock.get(f"{API_URL}/channels", json={"data": names}, **kwargs)
    for channel, rows in (("vtv1hd", VTV1), ("vtv3hd", VTV3)):
        aioclient_mock.get(
            f"{API_URL}/guide", params={"channel": channel, "date": D}, json={"data": rows}, **kwargs
        )
        aioclient_mock.get(
            f"{API_URL}/guide", params={"channel": channel, "date": "2027-01-01"}, status=404
        )


OPTIONS = {
    "channels": ["vtv1hd", "vtv3hd"],
    "tv": "media_player.tv",
    "pre_source": "TiviMate",
    "people": ["device_tracker.a", "device_tracker.b"],
    "presence": ["binary_sensor.kitchen"],
    "wait_minutes": 10,
    "speakers": ["media_player.loa"],
    "tts_script": "script.tts_doc",
    "phones": ["mobile_app_phone"],
}


async def setup(hass, options=OPTIONS):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form", result
    result = await hass.config_entries.flow.async_configure(result["flow_id"], options)
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()
    return result["result"]


async def add(hass, entry, **data):
    flow = hass.config_entries.subentries
    result = await flow.async_init((entry.entry_id, "favorite"), context={"source": "user"})
    result = await flow.async_configure(
        result["flow_id"],
        {"after": "17:00:00", "before": "23:00:00", "actions": ["tv", "speaker", "phone"], **data},
    )
    await hass.async_block_till_done()
    return result


async def test_flow(hass, clock, aioclient_mock, caplog):
    mock_api(aioclient_mock)
    say = async_mock_service(hass, "script", "turn_on")
    push = async_mock_service(hass, "notify", "mobile_app_phone")
    tune = async_mock_service(hass, "media_player", "select_source")

    def tv(state, source=None):
        hass.states.async_set(
            "media_player.tv", state, {"source": source, "source_list": ["VTV1", "VTV3", "TiviMate"]}
        )

    def sources():
        return [c.data["source"] for c in tune]

    tv("off")
    hass.states.async_set("device_tracker.a", "not_home")
    hass.states.async_set("device_tracker.b", "home")
    hass.states.async_set("binary_sensor.kitchen", "on")
    entry = await setup(hass)
    assert (await add(hass, entry, keywords=[" "]))["errors"] == {"keywords": "keyword_required"}
    await add(hass, entry, keywords=["Việt Nam hôm nay", "Thời sự", "Chuyển động 24h"], channels=["vtv1hd"])
    await add(hass, entry, keywords=["phim truyện"])
    await add(hass, entry, keywords=["gia đình haha"], actions=["phone"])
    flow = hass.config_entries.subentries
    form = await flow.async_init((entry.entry_id, "favorite"), context={"source": "user"})
    options = form["data_schema"].schema["keywords"].config["options"]
    assert options[0]["label"] == "Tình khúc bản Gió (VTV3 20:00)"
    # sửa mục chỉ theo VTV1: không gợi ý phim của VTV3
    news = next(k for k, s in entry.subentries.items() if s.data.get("channels") == ["vtv1hd"])
    form = await flow.async_init(
        (entry.entry_id, "favorite"), context={"source": "reconfigure", "subentry_id": news}
    )
    options = form["data_schema"].schema["keywords"].config["options"]
    assert {o["label"][-6:] for o in options} == {"(VTV1)"}
    # đang chiếu dở lúc khởi động thì không nhắc
    assert not say and not push and not tune
    ids = {s.entity_id: s for s in hass.states.async_all() if "lich_truyen_hinh" in s.entity_id}
    print(*(f"{k} = {v.state} {dict(v.attributes)}" for k, v in ids.items()), sep="\n")
    assert len(ids) == 7

    await clock("18:00:00")
    assert sources() == ["TiviMate", "VTV1"]
    assert say[-1].data["variables"] == {
        "message": "Đến giờ chiếu Việt Nam hôm nay, trên kênh VTV1.",
        "loa": ["media_player.loa"],
    }
    assert push[-1].data["title"] == "📺 VTV1 · 18:00"
    tv("on", "VTV1")
    await clock("19:00:00")  # liền sau, cùng kênh: nhắc nhưng không bấm lại; VTV3 không tính
    assert len(tune) == 2 and len(say) == 2 and len(push) == 2

    hass.states.async_set("binary_sensor.kitchen", "off")
    await clock("20:00:00")  # chưa có ai: loa đọc ngay, TV chờ
    assert "Tình khúc bản Gió - Tập 7, trên kênh VTV3" in say[-1].data["variables"]["message"]
    assert len(tune) == 2
    await clock("20:04:00")
    hass.states.async_set("binary_sensor.kitchen", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sources()[2:] == ["TiviMate", "VTV3"]
    hass.states.async_set("binary_sensor.kitchen", "off")
    hass.states.async_set("binary_sensor.kitchen", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(tune) == 4

    await clock("20:55:00")  # chỉ báo điện thoại
    assert len(push) == 4 and len(say) == 3 and len(tune) == 4
    assert push[-1].data["message"] == "Gia đình Haha: Tập 3"

    fav = next(i for i in ids if i.startswith("calendar.") and "favor" in i)
    window = {"start_date_time": f"{D} 17:00:00", "end_date_time": f"{D} 23:59:00"}
    got = await hass.services.async_call(
        "calendar", "get_events", {"entity_id": fav, **window}, blocking=True, return_response=True
    )
    assert len(got[fav]["events"]) == 5
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


async def test_wait_expires_and_nobody_home(hass, clock, aioclient_mock):
    mock_api(aioclient_mock)
    say = async_mock_service(hass, "script", "turn_on")
    tune = async_mock_service(hass, "media_player", "select_source")
    async_mock_service(hass, "notify", "mobile_app_phone")
    hass.states.async_set("device_tracker.a", "home")
    hass.states.async_set("binary_sensor.kitchen", "off")
    entry = await setup(hass)
    await add(hass, entry, keywords=["thời sự"], channels=["vtv1hd"])
    await add(hass, entry, keywords=["phim truyện"])
    await clock("18:00:00")
    await clock("19:00:00")
    assert len(say) == 1
    await clock("19:10:01")
    hass.states.async_set("binary_sensor.kitchen", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not tune
    hass.states.async_set("device_tracker.a", "not_home")
    for at in ("19:40:00", "19:55:00", "20:00:00"):
        await clock(at)
    assert len(say) == 1 and not tune


async def test_offline(hass, clock, aioclient_mock):
    mock_api(aioclient_mock)
    entry = await setup(hass)
    sensor = next(s.entity_id for s in hass.states.async_all("sensor"))
    before = hass.states.get(sensor).state
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API_URL}/channels", exc=TimeoutError)
    aioclient_mock.get(f"{API_URL}/guide", exc=TimeoutError)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(sensor).state == before == "Chuyển động 24h (tối) 31/12/2026"
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"channels": ["vtv1hd"], "wait_minutes": 0}
    )
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()
    assert "tv" not in entry.options


async def test_one_channel_failing_does_not_block(hass, clock, aioclient_mock):
    mock_api(aioclient_mock)

    async def broken(call):
        raise HomeAssistantError("hỏng")

    hass.services.async_register("notify", "mobile_app_phone", broken)
    say = async_mock_service(hass, "script", "turn_on")
    entry = await setup(hass, {**OPTIONS, "people": [], "presence": [], "tv": "media_player.none"})
    await add(hass, entry, keywords=["Việt Nam hôm nay"])
    await clock("18:00:00")
    assert len(say) == 1
