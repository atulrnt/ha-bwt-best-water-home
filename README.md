# BWT Best Water Home for Home Assistant

[![HACS](https://github.com/atulrnt/ha-bwt-best-water-home/actions/workflows/hacs.yml/badge.svg)](https://github.com/atulrnt/ha-bwt-best-water-home/actions/workflows/hacs.yml) [![Hassfest](https://github.com/atulrnt/ha-bwt-best-water-home/actions/workflows/hassfest.yml/badge.svg)](https://github.com/atulrnt/ha-bwt-best-water-home/actions/workflows/hassfest.yml)

Home Assistant custom integration for BWT Best Water Home / AIDU-backed water softeners such as **BWT My Perla Optimum**.

![Demo: connecting a BWT account, the softener device and its sensors, and daily water use in the Energy dashboard](docs/images/demo.gif)

This is an unofficial interoperability project. It does not include BWT application code or BWT-owned brand assets.

It has been tested in Belgium with a My Perla Optimum. There is no guarantee that it works in other countries or with other water softeners.

## Disclaimer

This project is not affiliated with, endorsed by, sponsored by, or supported by BWT. BWT and related product names are trademarks of their respective owners. Use this integration at your own risk; cloud APIs may change, rate-limit, or stop working at any time.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open your Home Assistant instance and open this repository.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=atulrnt&repository=ha-bwt-best-water-home&category=integration)

The button opens the Marketplace on Home Assistant 2026.11 or newer, and HACS on older versions. To add the repository by hand:

**Home Assistant 2026.11 or newer (Marketplace)**

1. Go to **Settings → Marketplace** and select **Add from link**. Home Assistant asks you to connect a GitHub account if you have not done so yet.
2. Enter `https://github.com/atulrnt/ha-bwt-best-water-home` and select **Add**.
3. Open **BWT Best Water Home** in the list and select **Install**.
4. Restart Home Assistant if it asks you to.

**Home Assistant 2024.8 to 2026.10 (HACS)**

1. In HACS, open the three-dot menu and select **Custom repositories**.
2. Enter `https://github.com/atulrnt/ha-bwt-best-water-home`, choose the type **Integration** and select **Add**.
3. Open **BWT Best Water Home** and select **Download**.
4. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Setup

1. Go to **Settings → Devices & services → Add integration** and choose **BWT Best Water Home**.
2. Open the **BWT login** link in a normal browser and log in.
3. The browser may then show an error, because BWT redirects to its mobile app. This is expected. Copy the final URL from the address bar; it contains `code=`.
4. Paste that URL in Home Assistant, set your time zone (for example `Europe/Brussels`) and submit.
5. Open the new device and press **Force data polling** to get the first values. Otherwise they arrive at the next scheduled poll.

You log in on BWT's own page, so Home Assistant never sees your BWT password.

## Sensors

| Name | Unit | Content |
| --- | --- | --- |
| **Water total** | m³ | Running total of completed days, for the Energy dashboard |
| **Water total (hourly)** * | L | Running total including today's usage so far, for hourly tracking in the Energy dashboard |
| **Daily water consumption** | L | Last completed day |
| **Daily salt consumption** | g | Last completed day |
| **Status** * | | `Ok`, `Warning`, `Error`, `Offline` or `NotSet`, with open notifications in the attributes |
| **Last routine maintenance**, **Last expert maintenance** * | | Dates |
| **Water hardness in**, **Water hardness out**, **Softening capacity**, **Regeneration start time**, **Water pressure setting** * | | Diagnostic: settings chosen at installation, not live measurements |
| **Last successful refresh** | | Diagnostic: when data last came in |

\* Only for devices that the BWT cloud reports as `SkylineShadow`, such as the tested My Perla Optimum.

The **Force data polling** button fetches fresh data immediately.

Entity IDs depend on your device name and on the version you first installed, so look them up on the device page.

BWT does not expose the salt level, remaining capacity, last regeneration or live pressure for these devices.

## Energy dashboard

In the Energy dashboard settings, add **one** water source per softener. Adding both totals counts the water twice.

- **Water total** suits daily tracking and works with the default schedule. It counts each day once it is over, so a day's water appears on the day after.
- **Water total (hourly)** shows today's usage hour by hour. Set the polling schedule to `55 * * * *`. Usage is recorded at the time of the poll, so polling just before the hour ends puts it in the right hour. After a missed poll, the usage appears together at the next one.

> [!WARNING]
> **Switching an existing Energy dashboard from Water total to Water total (hourly) hides your past water usage and cost there.** The new sensor starts without history, and Home Assistant does not carry it over. The old history stays in **Water total**, so do not delete that sensor or its statistics. Selecting it again brings the history back.

## Polling schedule

The integration polls the BWT cloud on a cron schedule. Change it in **Settings → Devices & services → BWT Best Water Home → Configure**.

The default is `0 2 * * *`: once a day at 02:00 in the time zone set there. This keeps requests to BWT low and is enough for **Water total** and the daily sensors.

For **Water total (hourly)**, or to see status alerts within about an hour, use `55 * * * *`. Avoid polling more often, because BWT may limit requests or end the session. Any standard five-field cron expression works.

Home Assistant does not contact BWT when it starts. Until the next poll, the sensors show the values saved before the restart. If a poll fails, they keep their last values and the next poll still runs.

## Privacy and security

- Credentials and OAuth tokens are stored only in the Home Assistant config entry for this integration.
- The integration sends requests only to the configured BWT/AIDU cloud endpoints needed for device discovery, token refresh, and statistics polling.
- The integration does not collect telemetry and does not send data to this repository or its maintainer.
- When reporting bugs, redact access tokens, refresh tokens, authorization codes, account IDs, customer IDs, serial numbers, callback URLs, and raw API responses.

## Accuracy warning

BWT softener consumption may not equal whole-house water consumption. It may only count softened-water branches and it is cloud/bucket based. For billing-grade or whole-house Energy data, a dedicated main water meter reader is still better.

## Development

See the [API reference](docs/API.md) for the BWT cloud endpoints, login, consumption
queries, additional device fields, and API limits.

Run tests with stdlib unittest:

```bash
python3 -m unittest discover tests
```

Syntax check:

```bash
python3 -m compileall -q custom_components tests
```

`tests_ha/` runs the integration inside a real Home Assistant, with a fake BWT cloud. CI runs it on the minimum version from `hacs.json` (Python 3.12) and on a recent one (Python 3.14). Use one virtual environment per version:

```bash
pip install -r tests_ha/requirements-current.txt   # or requirements-minimum.txt
pytest tests_ha
```
