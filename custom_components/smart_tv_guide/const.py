"""Hằng số của Smart TV Guide."""

from datetime import timedelta

DOMAIN = "smart_tv_guide"

API_URL = "https://epg.io.vn/api/v1"
UPDATE_INTERVAL = timedelta(hours=6)
RETRY_INTERVAL = timedelta(minutes=15)
# Chương trình đã bắt đầu quá mức này thì không nhắc nữa (vd. máy bị treo).
MAX_LATE = timedelta(minutes=2)

SUBENTRY_FAVORITE = "favorite"

CONF_CHANNELS = "channels"
CONF_TV = "tv"
CONF_PRE_SOURCE = "pre_source"
CONF_PEOPLE = "people"
CONF_PRESENCE = "presence"
CONF_WAIT = "wait_minutes"
CONF_SPEAKERS = "speakers"
CONF_TTS_SCRIPT = "tts_script"
CONF_TTS_ENGINE = "tts_engine"
CONF_PHONES = "phones"

CONF_KEYWORDS = "keywords"
CONF_EXCLUDE = "exclude"
CONF_AFTER = "after"
CONF_BEFORE = "before"
CONF_ACTIONS = "actions"

ACTION_TV = "tv"
ACTION_SPEAKER = "speaker"
ACTION_PHONE = "phone"
ACTIONS = [ACTION_TV, ACTION_SPEAKER, ACTION_PHONE]
