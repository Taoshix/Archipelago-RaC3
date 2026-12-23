"""Regression tests for trophy awards bypassed by direct collection flag writes."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.data.location import RAC3_LOCATION_DATA_TABLE, TITANIUM_BOLT_LOCATIONS
from worlds.rac3.constants.data.position import RAC3POSITIONDATA
from worlds.rac3.constants.game_state import RAC3GAMESTATE
from worlds.rac3.constants.items import RAC3ITEM
from worlds.rac3.constants.locations.trophies import RAC3TROPHY
from worlds.rac3.constants.status import RAC3STATUS
from worlds.rac3.constants.version import RAC3VERSION


class TestTrophyFailsafes(TestCase):
    def setUp(self):
        self.game = Rac3Interface()
        self.game.current_game = RAC3VERSION.US_ID
        self.game.game_state_value = RAC3GAMESTATE.UNPAUSED
        self.game.checked_locations = set()
        self.game.pre_end = 100
        self.game.player_pos = RAC3POSITIONDATA(0, 0, 0)
        self.game.options = SimpleNamespace(weapon_level_locations=False, titanium_bolts=True)
        self.game.UnlockItem = {RAC3ITEM.TITANIUM_BOLT: 0}
        self.game.pypine = Mock()
        self.memory = {}
        self.game.pypine.batch_read_int8.side_effect = (
            lambda addresses: [self.memory.get(address, 0) for address in addresses]
        )
        self.bolts = {location.CHECK_ADDRESS[0].ADDRESS for location in TITANIUM_BOLT_LOCATIONS}
        self.assertEqual(len(self.bolts), 40)

    def test_restored_flags_award_both_without_trophy_locations(self):
        self.game.skillpoints = 30
        self.memory.update(dict.fromkeys(self.bolts, 1))
        self.game.get_checked_location_codes([])
        self.assertEqual(self.game.write_batcher, {
            (RAC3STATUS.SKILL_MASTER_TROPHY, self.game.DataType.INT8): 1,
            (RAC3STATUS.TITANIUM_COLLECTOR_TROPHY, self.game.DataType.INT8): 1,
        })
        self.game.pypine.batch_read_int8.assert_called_once()

    def test_items_and_partial_progress_do_not_award_trophies(self):
        self.game.skillpoints = 29
        self.game.UnlockItem[RAC3ITEM.TITANIUM_BOLT] = 40
        self.memory.update(dict.fromkeys(self.bolts, 1))
        del self.memory[self.bolts.pop()]
        self.game.get_checked_location_codes([])
        self.assertFalse(self.game.write_batcher)

    def test_discarded_award_retries_before_reporting_location(self):
        self.game.skillpoints = 30
        code = RAC3_LOCATION_DATA_TABLE[RAC3TROPHY.PHOENIX_SKILL_MASTER].AP_CODE
        for _ in range(2):
            self.assertEqual(self.game.get_checked_location_codes([code]), [])
            self.assertEqual(self.game.write_batcher, {(RAC3STATUS.SKILL_MASTER_TROPHY, self.game.DataType.INT8): 1})
            self.game.discard_pending_writes()

        self.memory[RAC3STATUS.SKILL_MASTER_TROPHY] = 1
        self.assertEqual(self.game.get_checked_location_codes([code]), [code])
        self.assertFalse(self.game.write_batcher)

    def test_wait_for_stable_gameplay(self):
        self.game.skillpoints = 30
        self.memory.update(dict.fromkeys(self.bolts, 1))
        self.game.between_planets = True
        self.game.get_checked_location_codes([])
        self.game.between_planets = False
        self.game.is_reloading = 1
        self.game.get_checked_location_codes([])
        self.game.is_reloading = 0
        self.game.game_state_value = RAC3GAMESTATE.PLANET_CHANGE
        self.game.get_checked_location_codes([])
        self.assertFalse(self.game.write_batcher)
