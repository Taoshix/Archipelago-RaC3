"""Regression tests for the weapon vendor's Test Weapon in VR Arena option."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.data.item import RAC3_ITEM_DATA_TABLE
from worlds.rac3.constants.data.location import RAC3_LOCATION_DATA_TABLE
from worlds.rac3.constants.data.position import RAC3POSITIONDATA
from worlds.rac3.constants.items import RAC3ITEM
from worlds.rac3.constants.locations.vendors import RAC3VENDORLOCATION
from worlds.rac3.constants.region import RAC3REGION
from worlds.rac3.constants.version import RAC3VERSION


class TestWeaponDemo(TestCase):
    def setUp(self):
        self.game = Rac3Interface()
        self.game.planet = RAC3REGION.STARSHIP_PHOENIX
        self.game.current_game = RAC3VERSION.EU_ID
        self.game.options = SimpleNamespace(weapon_level_locations=False)
        self.game.player_pos = RAC3POSITIONDATA(0, 0, 0)
        self.game.pre_end = 100
        self.game.checked_locations = set()
        self.game.write_batcher = {}
        self.game.pypine = Mock()

    def test_only_patch_trial_purchase_store(self):
        for version, address in (
            (RAC3VERSION.US_ID, 0x0032CACC),
            (RAC3VERSION.US_GH_ID, 0x0032CACC),
            (RAC3VERSION.EU_ID, 0x0032D18C),
            (RAC3VERSION.JP_ID, 0x00336EDC),
        ):
            with self.subTest(version=version):
                self.game.current_game = version
                self.game.pypine.read_int32.side_effect = lambda addr: 0xA0430000 if addr == address else 0
                self.game.patch_cycler()
                key = (address, self.game.DataType.INT32)
                self.assertEqual(self.game.write_batcher.pop(key), 0)
                self.game.pypine.read_int32.side_effect = None
                self.game.pypine.read_int32.return_value = 0xA0830000
                self.game.patch_cycler()
                self.assertNotIn(key, self.game.write_batcher)

    def test_connect_during_trial_then_buy(self):
        n60 = RAC3_ITEM_DATA_TABLE[RAC3ITEM.N60_STORM]
        demo = RAC3_LOCATION_DATA_TABLE[RAC3VENDORLOCATION.FLORANA_N60].AP_CODE
        other = RAC3_LOCATION_DATA_TABLE[RAC3VENDORLOCATION.FLORANA_WHIP].AP_CODE
        self.game.weapon_demo = n60.ID
        self.game._write8(n60.UNLOCK_ADDRESS_2, 1)
        self.game._write8(RAC3_ITEM_DATA_TABLE[RAC3ITEM.PLASMA_WHIP].UNLOCK_ADDRESS_2, 1)
        self.assertFalse(self.game.is_location_checked(demo))
        self.assertEqual(self.game.get_checked_location_codes([demo, other]), [other])
        self.assertNotIn(RAC3VENDORLOCATION.FLORANA_N60, self.game.checked_locations)
        self.game.weapon_demo = 0
        self.game._write8(n60.UNLOCK_ADDRESS_2, 0)
        self.assertFalse(self.game.is_location_checked(demo))
        self.game._write8(n60.UNLOCK_ADDRESS_2, 1)
        self.assertEqual(self.game.get_checked_location_codes([demo]), [demo])
