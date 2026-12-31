"""Regression tests for already-owned gadgets during planet loads."""
from unittest import TestCase
from unittest.mock import Mock

from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.action_type import RAC3ACTIONTYPE
from worlds.rac3.constants.data.item import gadget_data
from worlds.rac3.constants.game_state import RAC3GAMESTATE
from worlds.rac3.constants.items import RAC3ITEM
from worlds.rac3.constants.locations.general import RAC3LOCATION
from worlds.rac3.constants.region import RAC3REGION
from worlds.rac3.constants.status import RAC3STATUS
from worlds.rac3.constants.version import RAC3VERSION


class TestGadgetRespawn(TestCase):
    def setUp(self):
        self.game = Rac3Interface()
        self.game.current_game = RAC3VERSION.US_ID
        self.game.planet = RAC3REGION.DAXX
        self.game.game_state_value = RAC3GAMESTATE.UNPAUSED
        self.game.new_planet = False
        self.game.pypine = Mock()
        self.game.checked_locations = set()
        self.game.UnlockItem = dict.fromkeys(gadget_data, 1)

    def cycle(self, tick: int, item: str = RAC3ITEM.CHARGE_BOOTS) -> int | None:
        self.game.write_batcher.clear()
        self.game.pypine.read_int32.return_value = tick
        self.game.gadget_cycler()
        address = self.game.address_convert(gadget_data[item].UNLOCK_ADDRESS)
        return self.game.write_batcher.get((address, self.game.DataType.INT8))

    def test_daxx_load_without_observing_a_null_player_pointer(self):
        # A real load reported UNPAUSED for over two seconds at a single game tick.
        for version, frames in ((RAC3VERSION.US_ID, 45), (RAC3VERSION.JP_ID, 45), (RAC3VERSION.EU_ID, 38)):
            with self.subTest(version=version):
                self.game.current_game = version
                self.game.new_planet = True
                self.assertEqual(self.cycle(485128), 0)
                self.game.new_planet = False
                for _ in range(50):
                    self.assertEqual(self.cycle(485128), 0)
                self.game.pypine.read_int32.assert_called_with(self.game.address_convert(RAC3STATUS.GAME_TICK))
                self.assertEqual(self.cycle(485128 + frames - 1), 0)
                self.assertEqual(self.cycle(485128 + frames), 1)
                self.game.pypine.read_int32.reset_mock()
                self.assertEqual(self.cycle(485128 + frames + 1), 1)
                self.game.pypine.read_int32.assert_not_called()

    def test_transition_and_respawn_signals_restart_grace(self):
        for attr, value in (("between_planets", True), ("game_state_value", RAC3GAMESTATE.PLANET_CHANGE),
                            ("is_reloading", 1), ("self_respawning", True),
                            ("action_type", RAC3ACTIONTYPE.PLAYER_MOVEMENT_LOCKED)):
            with self.subTest(signal=attr):
                previous = getattr(self.game, attr)
                setattr(self.game, attr, value)
                self.assertEqual(self.cycle(100), 0)
                self.assertEqual(self.cycle(160), 0)
                setattr(self.game, attr, previous)
                self.assertEqual(self.cycle(161), 0)
                self.assertEqual(self.cycle(205), 1)

    def test_only_mask_ownership_for_unchecked_pickups_on_this_planet(self):
        for planet, item, location in (
            (RAC3REGION.DAXX, RAC3ITEM.CHARGE_BOOTS, RAC3LOCATION.DAXX_CHARGE_BOOTS),
            (RAC3REGION.MARCADIA, RAC3ITEM.REFRACTOR, RAC3LOCATION.MARCADIA_REFRACTOR),
            (RAC3REGION.CRASH_SITE, RAC3ITEM.NANO_PAK, RAC3LOCATION.CRASH_SITE_NANO_PAK),
            (RAC3REGION.QWARKS_HIDEOUT, RAC3ITEM.PDA, RAC3LOCATION.HIDEOUT_PDA),
        ):
            with self.subTest(planet=planet):
                self.game.planet = planet
                self.game.new_planet = True
                self.assertEqual(self.cycle(100, item), 0)
                self.assertEqual(len(self.game.write_batcher), 1)
                self.game.checked_locations.add(location)
                self.assertIsNone(self.cycle(101, item))
                self.game.new_planet = False
                self.assertEqual(self.cycle(146, item), 1)

    def test_starport_keeps_both_unlocks_clear_until_both_rewards_are_checked(self):
        self.game.planet = RAC3REGION.ZELDRIN_STARPORT
        self.game.new_planet = True
        self.game.checked_locations.add(RAC3LOCATION.ZELDRIN_STARPORT_BOLT_GRABBER)
        self.assertEqual(self.cycle(100, RAC3ITEM.BOX_BREAKER), 0)
        self.assertEqual(self.game._read8(gadget_data[RAC3ITEM.BOLT_GRABBER].UNLOCK_ADDRESS), 0)
        self.game.checked_locations.add(RAC3LOCATION.ZELDRIN_STARPORT_BOX_BREAKER)
        self.assertIsNone(self.cycle(101, RAC3ITEM.BOX_BREAKER))
        self.assertFalse(self.game.write_batcher)

    def test_pda_vendor_still_holds_back_ownership_after_landing(self):
        self.game.planet = RAC3REGION.QWARKS_HIDEOUT
        self.game.new_planet = True
        self.assertEqual(self.cycle(100, RAC3ITEM.PDA), 0)
        self.game.new_planet = False
        self.game.near_pda_vendor = Mock(side_effect=[True, False])
        self.assertEqual(self.cycle(145, RAC3ITEM.PDA), 0)
        self.assertEqual(self.cycle(146, RAC3ITEM.PDA), 1)

    def test_unowned_gadget_stays_locked_after_grace(self):
        self.game.UnlockItem[RAC3ITEM.CHARGE_BOOTS] = 0
        self.game.new_planet = True
        self.assertIsNone(self.cycle(100))
        self.game.new_planet = False
        self.assertEqual(self.cycle(145), 0)
