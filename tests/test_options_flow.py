import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo


class OptionsFlowCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._saved_modules = {name: sys.modules.get(name) for name in [
            "homeassistant",
            "homeassistant.config_entries",
            "homeassistant.const",
            "homeassistant.core",
            "homeassistant.util",
            "homeassistant.util.dt",
            "voluptuous",
            "custom_components.bwt_best_water_home.config_flow",
        ]}

        voluptuous = types.ModuleType("voluptuous")
        voluptuous.Optional = lambda key, default=None: key
        voluptuous.Schema = lambda schema: schema
        sys.modules["voluptuous"] = voluptuous

        homeassistant = types.ModuleType("homeassistant")
        config_entries = types.ModuleType("homeassistant.config_entries")
        const = types.ModuleType("homeassistant.const")
        core = types.ModuleType("homeassistant.core")
        util = types.ModuleType("homeassistant.util")
        util.dt = types.ModuleType("homeassistant.util.dt")
        util.dt.async_get_time_zone = AsyncMock(side_effect=ZoneInfo)

        class ConfigFlow:
            def __init__(self):
                self.context = {}
                self.hass = None

            def __init_subclass__(cls, **kwargs):
                super().__init_subclass__()

            def async_create_entry(self, *, title, data):
                return {"type": "create_entry", "title": title, "data": data}

            def async_show_form(self, *, step_id, data_schema, errors=None, description_placeholders=None):
                return {
                    "type": "form",
                    "step_id": step_id,
                    "data_schema": data_schema,
                    "errors": errors or {},
                    "description_placeholders": description_placeholders or {},
                }

            def async_abort(self, *, reason):
                return {"type": "abort", "reason": reason}

            async def async_set_unique_id(self, unique_id):
                self.unique_id = unique_id

            def _abort_if_unique_id_configured(self):
                return None

        class OptionsFlow:
            @property
            def config_entry(self):
                raise AssertionError("Home Assistant owns this read-only property")

            def async_create_entry(self, *, title, data):
                return {"type": "create_entry", "title": title, "data": data}

            def async_show_form(self, *, step_id, data_schema, errors=None):
                return {
                    "type": "form",
                    "step_id": step_id,
                    "data_schema": data_schema,
                    "errors": errors or {},
                }

        config_entries.ConfigFlow = ConfigFlow
        config_entries.OptionsFlow = OptionsFlow
        config_entries.SOURCE_REAUTH = "reauth"
        config_entries.SOURCE_RECONFIGURE = "reconfigure"
        const.CONF_ACCESS_TOKEN = "access_token"
        const.Platform = types.SimpleNamespace(SENSOR="sensor", BUTTON="button")
        core.callback = lambda func: func

        homeassistant.config_entries = config_entries
        homeassistant.const = const
        homeassistant.core = core
        sys.modules["homeassistant"] = homeassistant
        sys.modules["homeassistant.config_entries"] = config_entries
        sys.modules["homeassistant.const"] = const
        sys.modules["homeassistant.core"] = core
        sys.modules["homeassistant.util"] = util
        sys.modules["homeassistant.util.dt"] = util.dt
        sys.modules.pop("custom_components.bwt_best_water_home.config_flow", None)

    def tearDown(self):
        for name, module in self._saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def test_options_flow_does_not_assign_home_assistant_config_entry_property(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(options={}, data={})

        options_flow = config_flow.BwtConfigFlow.async_get_options_flow(entry)

        self.assertIs(options_flow._config_entry, entry)

    async def test_options_flow_uses_serializable_schema_types(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(options={}, data={})
        options_flow = config_flow.BwtConfigFlow.async_get_options_flow(entry)

        result = await options_flow.async_step_init()

        self.assertIs(result["data_schema"]["cron_schedule"], str)

    async def test_options_flow_rejects_invalid_cron_schedule_without_raising(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(options={}, data={})
        options_flow = config_flow.BwtConfigFlow.async_get_options_flow(entry)

        result = await options_flow.async_step_init({"time_zone": "Europe/Brussels", "cron_schedule": "not cron"})

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["errors"], {"cron_schedule": "invalid_cron"})

    async def test_auth_forms_do_not_expose_access_token_fallback(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(entry_id="entry-1", data={}, options={})

        class ConfigEntries:
            def async_get_entry(self, entry_id):
                self_outer.assertEqual(entry_id, "entry-1")
                return entry

        class Hass:
            config = types.SimpleNamespace(time_zone="Europe/Brussels")
            config_entries = ConfigEntries()

        self_outer = self
        flow = config_flow.BwtConfigFlow()
        flow.hass = Hass()
        flow.context = {"entry_id": "entry-1"}

        user_form = await flow.async_step_user()
        reauth_form = await flow.async_step_reauth(entry.data)
        reconfigure_form = await flow.async_step_reconfigure()

        self.assertNotIn("access_token", user_form["data_schema"])
        self.assertNotIn("access_token", reauth_form["data_schema"])
        self.assertNotIn("access_token", reconfigure_form["data_schema"])
        self.assertNotIn("time_zone", reconfigure_form["data_schema"])

    async def test_reauth_flow_updates_existing_entry_token_and_reloads(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            title="Softener",
            data={"access_token": "old-token", "customer_id": "customer-1", "product_instance_id": "product-1", "time_zone": "Europe/Brussels"},
            options={},
        )
        updated = []
        reloaded = []

        class ConfigEntries:
            def async_get_entry(self, entry_id):
                self_outer.assertEqual(entry_id, "entry-1")
                return entry

            def async_update_entry(self, target_entry, *, data):
                updated.append((target_entry, data))

            async def async_reload(self, entry_id):
                reloaded.append(entry_id)

        class Hass:
            config_entries = ConfigEntries()

            async def async_add_executor_job(self, func, *args):
                return func(*args)

        class Client:
            def __init__(self, token, transport):
                self_outer.assertEqual(token, "new-token")

            async def get_customer_id(self):
                return "customer-1"

            async def get_products(self, customer_id):
                self_outer.assertEqual(customer_id, "customer-1")
                return [types.SimpleNamespace(product_instance_id="product-1", name="Softener", shadow_type="SkylineShadow")]

        self_outer = self
        config_flow.BwtBestWaterHomeClient = Client
        config_flow.ExecutorTransport = lambda hass: object()
        config_flow.extract_authorization_code = lambda pasted, expected_state=None: "auth-code"
        config_flow.exchange_bwt_authorization_code_sync = lambda *, code, code_verifier: {
            "access_token": "new-token",
            "refresh_token": "new-refresh-token",
            "expires_in": 3600,
        }

        flow = config_flow.BwtConfigFlow()
        flow.hass = Hass()
        flow.context = {"entry_id": "entry-1"}

        result = await flow.async_step_reauth(entry.data)
        self.assertEqual(result["type"], "form")
        result = await flow.async_step_reauth_confirm({"callback_url": "com.bwt.home.app://signin?code=auth-code&state=x"})

        self.assertEqual(result, {"type": "abort", "reason": "reauth_successful"})
        self.assertEqual(len(updated), 1)
        self.assertIs(updated[0][0], entry)
        updated_data = updated[0][1]
        self.assertEqual(updated_data["access_token"], "new-token")
        self.assertEqual(updated_data["refresh_token"], "new-refresh-token")
        self.assertEqual(updated_data["expires_in"], 3600)
        self.assertIn("expires_at", updated_data)
        self.assertEqual(updated_data["customer_id"], "customer-1")
        self.assertEqual(updated_data["product_instance_id"], "product-1")
        self.assertEqual(reloaded, ["entry-1"])

    async def test_reconfigure_flow_updates_existing_entry_credentials_and_reload(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")
        entry = types.SimpleNamespace(
            entry_id="entry-1",
            title="Old Softener",
            data={"access_token": "old-token", "customer_id": "old-customer", "product_instance_id": "old-product", "time_zone": "Europe/Brussels"},
            options={},
        )
        updated = []
        reloaded = []

        class ConfigEntries:
            def async_get_entry(self, entry_id):
                self_outer.assertEqual(entry_id, "entry-1")
                return entry

            def async_update_entry(self, target_entry, *, title=None, data=None):
                updated.append((target_entry, title, data))

            async def async_reload(self, entry_id):
                reloaded.append(entry_id)

        class Hass:
            config_entries = ConfigEntries()

            async def async_add_executor_job(self, func, *args):
                return func(*args)

        class Client:
            def __init__(self, token, transport):
                self_outer.assertEqual(token, "new-token")

            async def get_customer_id(self):
                return "new-customer"

            async def get_products(self, customer_id):
                self_outer.assertEqual(customer_id, "new-customer")
                return [types.SimpleNamespace(product_instance_id="new-product", name="New Softener", shadow_type="SkylineShadow")]

        self_outer = self
        config_flow.BwtBestWaterHomeClient = Client
        config_flow.ExecutorTransport = lambda hass: object()
        config_flow.extract_authorization_code = lambda pasted, expected_state=None: "auth-code"
        config_flow.exchange_bwt_authorization_code_sync = lambda *, code, code_verifier: {
            "access_token": "new-token",
            "refresh_token": "new-refresh-token",
            "expires_in": 3600,
        }

        flow = config_flow.BwtConfigFlow()
        flow.hass = Hass()
        flow.context = {"entry_id": "entry-1"}

        result = await flow.async_step_reconfigure()
        self.assertEqual(result["type"], "form")
        result = await flow.async_step_reconfigure({"callback_url": "com.bwt.home.app://signin?code=auth-code&state=x"})

        self.assertEqual(result, {"type": "abort", "reason": "reconfigure_successful"})
        self.assertEqual(len(updated), 1)
        target_entry, title, data = updated[0]
        self.assertIs(target_entry, entry)
        self.assertEqual(title, "New Softener")
        self.assertEqual(data["access_token"], "new-token")
        self.assertEqual(data["refresh_token"], "new-refresh-token")
        self.assertEqual(data["expires_in"], 3600)
        self.assertIn("expires_at", data)
        self.assertEqual(data["customer_id"], "new-customer")
        self.assertEqual(data["product_instance_id"], "new-product")
        self.assertEqual(data["shadow_type"], "SkylineShadow")
        self.assertEqual(data["time_zone"], "Europe/Brussels")
        self.assertEqual(reloaded, ["entry-1"])

    async def test_user_flow_saves_device_type(self):
        config_flow = importlib.import_module("custom_components.bwt_best_water_home.config_flow")

        class Hass:
            config = types.SimpleNamespace(time_zone="Europe/Brussels")

            async def async_add_executor_job(self, func, *args):
                return func(*args)

        class Client:
            def __init__(self, token, transport):
                pass

            async def get_customer_id(self):
                return "customer-1"

            async def get_products(self, customer_id):
                return [types.SimpleNamespace(product_instance_id="product-1", name="Softener", shadow_type="SkylineShadow")]

        config_flow.BwtBestWaterHomeClient = Client
        config_flow.ExecutorTransport = lambda hass: object()
        config_flow.extract_authorization_code = lambda pasted, expected_state=None: "auth-code"
        config_flow.exchange_bwt_authorization_code_sync = lambda *, code, code_verifier: {"access_token": "token", "expires_in": 3600}

        flow = config_flow.BwtConfigFlow()
        flow.hass = Hass()
        result = await flow.async_step_user({"callback_url": "com.bwt.home.app://signin?code=auth-code&state=x"})

        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["shadow_type"], "SkylineShadow")


if __name__ == "__main__":
    unittest.main()
