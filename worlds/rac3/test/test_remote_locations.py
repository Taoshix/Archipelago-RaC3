"""Regression tests for live /send_location and !collect checks."""
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from CommonClient import process_server_cmd
from worlds.rac3.client.callbacks import handle_checked_locations
from worlds.rac3.client.client import CommonContext, Rac3Context
from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.data.location import RAC3_LOCATION_DATA_TABLE
from worlds.rac3.constants.locations.general import RAC3LOCATION
from worlds.rac3.constants.progress_flag import RAC3PROGRESSFLAG
from worlds.rac3.constants.version import RAC3VERSION


class TestRemoteLocations(IsolatedAsyncioTestCase):
    def setUp(self):
        self.game = Rac3Interface()
        self.game.current_game = RAC3VERSION.US_ID
        self.game.checked_locations = set()
        self.game.pypine = Mock()
        self.game.pypine.read_int8.return_value = 0
        self.ctx = Rac3Context.__new__(Rac3Context)
        self.ctx.game_interface = self.game
        self.ctx.team = 0
        self.ctx.slot = 1
        self.ctx.uuid = "test"
        self.ctx.slot_data = {}
        self.ctx.main_menu = False
        self.ctx.server_locations = set()
        self.ctx.checked_locations = set()
        self.ctx.locations_checked = set()
        self.ctx.missing_locations = set()
        self.ctx.pending_locations = set()
        self.ctx.check_locations = AsyncMock()

    async def room_update(self, *locations: str) -> None:
        codes = [RAC3_LOCATION_DATA_TABLE[name].AP_CODE for name in locations]
        self.ctx.server_locations.update(codes)
        # Skip Universal Tracker's UI update when it is installed.
        with patch.object(CommonContext, "on_package"):
            await process_server_cmd(self.ctx, {"cmd": "RoomUpdate", "checked_locations": codes})

    async def test_collect_does_not_complete_prerequisites(self):
        rewards = {RAC3LOCATION.BLACKWATER_CITY_COMPLETE, RAC3LOCATION.SKIDD_CAPTURED,
                   RAC3LOCATION.PHOENIX_GRAND_PRIZE}
        await self.room_update(*rewards)
        await handle_checked_locations(self.ctx)
        self.assertEqual(self.game.checked_locations, rewards)
        self.game.pypine.batch_write.assert_not_called()
        self.ctx.check_locations.assert_not_awaited()

    async def test_restore_once_after_planet_change(self):
        self.game.between_planets = True
        await self.room_update(RAC3LOCATION.AQUATOS_BASE)
        await handle_checked_locations(self.ctx)
        self.assertFalse(self.game.checked_locations)
        self.game.between_planets = False
        await handle_checked_locations(self.ctx)
        await self.room_update(RAC3LOCATION.AQUATOS_BASE)
        await handle_checked_locations(self.ctx)
        self.game.pypine.batch_write.assert_called_once()
        writes = {address: value[0] for _, address, value in self.game.pypine.batch_write.call_args.args[0]}
        address, bit = RAC3PROGRESSFLAG.AQUATOS_SEWER_SHORTCUT_BUTTON
        self.assertEqual(writes[address], 1 << bit)
        self.assertEqual(self.game.checked_locations, {RAC3LOCATION.AQUATOS_BASE})
        self.ctx.check_locations.assert_not_awaited()

    async def test_retry_failed_restore(self):
        await self.room_update(RAC3LOCATION.AQUATOS_BASE)
        self.game.pypine.batch_write.side_effect = [TimeoutError, None]
        with self.assertRaises(TimeoutError):
            await handle_checked_locations(self.ctx)
        self.assertFalse(self.game.checked_locations)
        await handle_checked_locations(self.ctx)
        self.assertEqual(self.game.checked_locations, {RAC3LOCATION.AQUATOS_BASE})
        self.assertEqual(self.game.pypine.batch_write.call_count, 2)

    async def test_other_slot_cannot_restore_checks(self):
        self.ctx.save_file_identity = ("seed", 0, 1)
        self.ctx.connected_identity = ("seed", 0, 2)
        await self.room_update(RAC3LOCATION.AQUATOS_BASE)
        await handle_checked_locations(self.ctx)
        self.assertFalse(self.game.checked_locations)
        self.game.pypine.batch_write.assert_not_called()
