import asyncio
import datetime as dt
import unittest

from custom_components.bwt_best_water_home.api import BwtApiError, BwtBestWaterHomeClient


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def post_json(self, url, payload, headers):
        self.calls.append((url, payload, headers))
        return self.responses.pop(0)


def _products(shadow):
    return {"data": {"userProfile": {"myProducts": {"items": [
        {"productInstanceId": "other", "productShadow": {"__typename": "PerlaShadow"}},
        {"productInstanceId": "sky-1", "productShadow": shadow},
    ]}}}}


# Shape of a real My Perla Optimum reply (reported as SkylineShadow).
REAL_SHADOW = {
    "__typename": "SkylineShadow",
    "configuration": {
        "correctedCapacity_l": 2992, "hourStartRegeneration": 2, "minuteStartRegeneration": 0,
        "inletWaterHardness": 21, "outletWaterHardness": 5, "pressureProportional_bar": 3,
        "totalCapacityOfTank_l": 15, "volumeResin_l": 13, "waterHardnessUnit": "FrenchHardness",
    },
    "lastExpertMaintenance": "2026-12-08T13:49:43.034Z",
    "lastRoutineMaintenance": "2026-12-08T13:49:43.034Z",
    "standbyModeActive": False,
    "openNotifications": None,
    "overallState": {
        "sourceEventName": "OK", "productStatus": "Ok",
        "eventDisplayTranslation": {"displayTitle": "Everything is okay!", "displayDescription": "Everything is okay!"},
    },
}


class SkylineStatusTests(unittest.IsolatedAsyncioTestCase):
    async def test_parses_real_skyline_shadow(self):
        transport = FakeTransport([_products(REAL_SHADOW)])
        status = await BwtBestWaterHomeClient("token", transport=transport).get_skyline_status("cust-1", "sky-1")

        self.assertEqual(transport.calls[0][2]["ctx-current-customer-id"], "cust-1")
        self.assertEqual(status.product_status, "Ok")
        self.assertEqual(status.state_title, "Everything is okay!")
        self.assertEqual(status.open_notifications, ())
        self.assertEqual(status.hardness_in, 21)
        self.assertEqual(status.hardness_out, 5)
        self.assertEqual(status.hardness_unit, "FrenchHardness")
        self.assertEqual(status.capacity_l, 2992)
        self.assertEqual(status.regeneration_start, "02:00")
        self.assertEqual(status.pressure_bar, 3)
        self.assertEqual(status.last_routine_maintenance, dt.datetime(2026, 12, 8, 13, 49, 43, 34000, tzinfo=dt.UTC))
        self.assertFalse(status.standby_mode_active)

    async def test_notifications_newest_first_with_fallback_name(self):
        shadow = {**REAL_SHADOW, "openNotifications": [
            {"sourceEventName": "Old", "occurrence": "2026-12-01T00:00:00Z", "event": None},
            {"sourceEventName": "SaltLow", "occurrence": "2026-12-07T00:00:00Z", "event": {"displayTitle": "Refill salt"}},
        ]}
        transport = FakeTransport([_products(shadow)])
        status = await BwtBestWaterHomeClient("token", transport=transport).get_skyline_status("cust-1", "sky-1")

        self.assertEqual(status.open_notifications, ("Refill salt", "Old"))

    async def test_empty_shadow_gives_empty_status(self):
        transport = FakeTransport([_products({"__typename": "SkylineShadow"})])
        status = await BwtBestWaterHomeClient("token", transport=transport).get_skyline_status("cust-1", "sky-1")

        self.assertIsNone(status.product_status)
        self.assertIsNone(status.regeneration_start)

    async def test_other_shadow_or_unknown_product_returns_none(self):
        transport = FakeTransport([_products(REAL_SHADOW), _products(REAL_SHADOW)])
        client = BwtBestWaterHomeClient("token", transport=transport)

        self.assertIsNone(await client.get_skyline_status("cust-1", "other"))
        self.assertIsNone(await client.get_skyline_status("cust-1", "missing"))


class RuntimeStatusTests(unittest.IsolatedAsyncioTestCase):
    async def _refresh(self, status_result, shadow_type="SkylineShadow"):
        from custom_components.bwt_best_water_home import BwtRuntime

        product = type("P", (), {"product_instance_id": "sky-1", "name": "Perla", "shadow_type": shadow_type})()

        class Client:
            async def get_products(self, customer_id):
                return [product]

            async def get_device_stats(self, customer_id, product, *, time_zone):
                return "stats"

            async def get_skyline_status(self, customer_id, product_instance_id):
                if isinstance(status_result, Exception):
                    raise status_result
                return status_result

        runtime = BwtRuntime.__new__(BwtRuntime)
        runtime.client = Client()
        runtime.customer_id = "cust-1"
        runtime.product_id = "sky-1"
        runtime.time_zone = "UTC"
        runtime.last_status = "old"
        runtime.last_status_success = None
        runtime._ready = asyncio.Event()
        await runtime.async_refresh()
        return runtime

    async def test_status_is_stored(self):
        runtime = await self._refresh("status")
        self.assertEqual(runtime.last_stats, "stats")
        self.assertEqual(runtime.last_status, "status")
        self.assertIsNotNone(runtime.last_status_success)

    async def test_status_not_requested_for_other_shadow(self):
        runtime = await self._refresh("status", shadow_type="PerlaShadow")
        self.assertIsNone(runtime.last_status)

    async def test_status_failures_keep_water_stats_and_previous_status(self):
        for failure in (BwtApiError("schema changed"), AttributeError("unexpected shape")):
            with self.assertLogs("custom_components.bwt_best_water_home", "WARNING"):
                runtime = await self._refresh(failure)
            self.assertEqual(runtime.last_stats, "stats")
            self.assertEqual(runtime.last_status, "old")
            self.assertIsNotNone(runtime.last_success)
            self.assertIsNone(runtime.last_status_success)

    async def test_status_auth_error_is_treated_like_other_status_failures(self):
        from custom_components.bwt_best_water_home.api import BwtAuthError

        with self.assertLogs("custom_components.bwt_best_water_home", "WARNING"):
            runtime = await self._refresh(BwtAuthError("status rejected"))
        self.assertEqual(runtime.last_stats, "stats")
        self.assertEqual(runtime.last_status, "old")
        self.assertIsNotNone(runtime.last_success)
        self.assertEqual(runtime.shadow_type, "SkylineShadow")

    async def test_failed_stats_keep_previous_data(self):
        from custom_components.bwt_best_water_home import BwtRuntime

        class Client:
            async def get_products(self, customer_id):
                raise BwtApiError("BWT down")

        runtime = BwtRuntime.__new__(BwtRuntime)
        runtime.client = Client()
        runtime.customer_id = "cust-1"
        runtime.last_stats, runtime.last_status, runtime.last_success = "stats", "status", "earlier"
        with self.assertRaises(BwtApiError):
            await runtime.async_refresh()
        self.assertEqual((runtime.last_stats, runtime.last_status, runtime.last_success), ("stats", "status", "earlier"))


if __name__ == "__main__":
    unittest.main()
