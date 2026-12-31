# Smart TV Guide

A Vietnamese TV guide for Home Assistant that switches your TV to your favorite programmes when they start, and tells you by speaker and phone. No automation needed, everything is set up from the UI.

[Tiếng Việt](README.vi.md)

> **About this project:** I'm a hobbyist and can't code. The ideas come from needs in my own home, and all the code was written by [Claude](https://claude.ai) (Anthropic's AI). Please keep that in mind when using it. Bug reports, suggestions and fixes are very welcome.

## Features

- Today's and tomorrow's schedule for the channels you pick: VTV, HTV, SCTV, QPVN, local stations and more
- Favorite programmes by name: pick from the list or type any name, film names included
- Limit each favorite to certain channels and hours, or skip it when the title contains certain words
- For each favorite, choose any of: switch the TV, read on speakers, notify phones
- Can act only when someone is home, and switch the TV only when someone is near it, waiting a few minutes if needed
- Keeps the last schedule when the internet is down

Reminders are in Vietnamese.

## Installation

**HACS:** ⋮ → Custom repositories → add `https://github.com/haigaru/ha-smart-tv-guide`, type **Integration** → download → restart Home Assistant.

**Manual:** copy `custom_components/smart_tv_guide` into Home Assistant's `custom_components` folder and restart.

Then go to **Settings → Devices & services → Add integration → Smart TV Guide**. To add a favorite, open the integration and choose **Add favorite programme**.

## TV

The TV's source list must contain the channel names, for example `VTV1`. If your TV only knows channel numbers, [Smart TV Sources](https://github.com/haigaru/ha-smart-tv-sources) can add them as sources. **Source to open first** is for TV apps such as TiviMate: it is opened before the channel is picked.

## Speakers

Pick your speakers and a TTS engine. If you already have your own announcement script, pick it as the **Reading script** instead. It receives two variables: `message` (the text) and `loa` (the list of speakers).

## Entities

| Entity | Meaning |
|---|---|
| Now (sensor, one per channel) | What is on, with `title`, `description`, `start` and `stop` |
| Next (sensor, one per channel) | What is on next, with the same attributes |
| Calendar (one per channel) | The channel's schedule |
| Favorites (calendar) | Upcoming favorites on all channels |

## Limits

- The schedule comes from [epg.io.vn](https://epg.io.vn), a third-party service. If it is wrong, late or down, so are the reminders.
- Sometimes the source gives no film name, only "Phim truyện". A favorite set by film name is missed on those days.
- If two favorites start at the same time, the one added first gets the TV.
- If Home Assistant is off when a programme starts, that programme is skipped.
