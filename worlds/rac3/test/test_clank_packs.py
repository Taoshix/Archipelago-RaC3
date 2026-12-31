"""Progressive Clank packs must agree between generation, access rules and the client."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.data.item import RAC3_ITEM_DATA_TABLE, gadget_data
from worlds.rac3.constants.data.shortcut import RAC3_SHORTCUT_DATA_TABLE
from worlds.rac3.constants.event import RAC3EVENT
from worlds.rac3.constants.game_state import RAC3GAMESTATE
from worlds.rac3.constants.items import RAC3ITEM
from worlds.rac3.constants.locations.general import RAC3LOCATION
from worlds.rac3.constants.locations.tbolts import RAC3TBOLT
from worlds.rac3.constants.locations.trophies import RAC3TROPHY
from worlds.rac3.constants.options import RAC3OPTION
from worlds.rac3.constants.region import RAC3REGION
from worlds.rac3.constants.shortcuts import RAC3SHORTCUTS
from worlds.rac3.constants.status import RAC3STATUS
from worlds.rac3.constants.version import RAC3VERSION
from worlds.rac3.options.clank_options import ClankOptions
from worlds.rac3.test.base import RAC3TestBase


class TestReversedPacks(RAC3TestBase):
    options = {"clank_options": "reversed_progressive"}

    def test_pool_and_slot_data(self) -> None:
        for ngplus in (0, 1):
            with self.subTest(ngplus=ngplus):
                self.options = {**self.options, "ngplus_items": ngplus}
                self.world_setup(seed=42)
                self.assertEqual(self.world.fill_slot_data()[RAC3OPTION.CLANK_OPTIONS],
                                 ClankOptions.option_reversed_progressive)
                packs = [item.name for item in self.multiworld.get_items()
                         if item.name in (RAC3ITEM.CLANK, RAC3ITEM.HELI_PACK, RAC3ITEM.THRUSTER_PACK,
                                          RAC3ITEM.PROGRESSIVE_PACK)]
                self.assertEqual(packs, [RAC3ITEM.PROGRESSIVE_PACK] * 2)

    def test_starting_packs(self) -> None:
        self.options = {**self.options, "start_inventory": {RAC3ITEM.HELI_PACK: 1},
                        "start_inventory_from_pool": {RAC3ITEM.CLANK: 1}}
        self.world_setup(seed=42)
        self.assertEqual(self.world.options.start_inventory.value.get(RAC3ITEM.PROGRESSIVE_PACK), 1)
        self.assertEqual(self.world.options.start_inventory_from_pool.value.get(RAC3ITEM.PROGRESSIVE_PACK), 2)
        self.assertNotIn(RAC3ITEM.HELI_PACK, self.world.options.start_inventory.value)
        self.assertNotIn(RAC3ITEM.CLANK, self.world.options.start_inventory_from_pool.value)

    def test_jump_and_glide(self) -> None:
        for mode, count in (("shuffled_progressive", 1), ("reversed_progressive", 2)):
            with self.subTest(mode=mode):
                self.options = {"clank_options": mode}
                self.world_setup(seed=42)
                state = self.multiworld.state.copy()
                for item in (RAC3ITEM.HYPERSHOT, RAC3ITEM.WARP_PAD):
                    state.collect(self.world.create_item(item), prevent_sweep=True)
                for copies in range(3):
                    boots = state.copy()
                    boots.collect(self.world.create_item(RAC3ITEM.CHARGE_BOOTS), prevent_sweep=True)
                    jump = self.world.get_location(RAC3TBOLT.ZELDRIN_STARPORT_2).access_rule
                    self.assertEqual(jump(state), copies >= 1)
                    for name in (RAC3TBOLT.DAXX_TAXI, RAC3TROPHY.TYHRRANOSIS_AL):
                        rule = self.world.get_location(name).access_rule
                        self.assertEqual(rule(state), copies >= count, name)
                        self.assertEqual(rule(boots), copies >= count, name)
                    for name in (RAC3LOCATION.FLORANA_DEFEAT_QWARK, RAC3EVENT.FLORANA_QWARK[0],
                                 RAC3LOCATION.HIDEOUT_FIND_QWARK, RAC3EVENT.HIDEOUT_COMPLETE[0]):
                        rule = self.world.get_location(name).access_rule
                        self.assertEqual(rule(state), copies >= count, name)
                        self.assertTrue(rule(boots), name)
                    path = self.world.get_location(RAC3TBOLT.FLORANA_PATH_OF_DEATH).access_rule
                    self.assertEqual(path(state), copies >= count)
                    self.assertEqual(path(boots), copies >= 1)
                    state.collect(self.world.create_item(RAC3ITEM.PROGRESSIVE_PACK), prevent_sweep=True)

    def test_no_veldin_skip(self) -> None:
        self.options = {**self.options, "shortcuts": {RAC3SHORTCUTS.VELDIN_SKIP: 0}}
        self.world_setup(seed=42)
        state = self.multiworld.state.copy()
        state.sweep_for_advancements()
        self.assertTrue(state.can_reach_region(RAC3REGION.STARSHIP_PHOENIX, self.world.player))

    def test_no_veldin_skip_with_boots_placed_late(self) -> None:
        self.options = {**self.options, "shortcuts": {RAC3SHORTCUTS.VELDIN_SKIP: 0}}
        with patch.object(type(self.world), "pre_fill", lambda world: None):
            self.world_setup(seed=42)
        boots = self.get_item_by_name(RAC3ITEM.CHARGE_BOOTS)
        self.multiworld.itempool.remove(boots)
        self.world.get_location(RAC3TBOLT.DAXX_TAXI).place_locked_item(boots)
        self.world.pre_fill()
        state = self.multiworld.state.copy()
        state.sweep_for_advancements()
        self.assertTrue(state.has(RAC3ITEM.PROGRESSIVE_PACK, self.world.player, 2))
        self.assertTrue(state.can_reach_region(RAC3REGION.STARSHIP_PHOENIX, self.world.player))


class TestClankClient(TestCase):
    def make_client(self, mode: int, version: str = RAC3VERSION.US_ID) -> Rac3Interface:
        game = Rac3Interface()
        game.options = SimpleNamespace(clank_options=mode, shortcuts={})
        game.current_game = version
        game.planet = RAC3REGION.DAXX
        game.game_state_value = RAC3GAMESTATE.UNPAUSED
        game.new_planet = False
        game.pypine = Mock()
        game.pypine.read_int8.return_value = game.pypine.read_int32.return_value = 0
        game.UnlockItem = dict.fromkeys(RAC3_ITEM_DATA_TABLE, 0)
        game.checked_locations = set()
        game.write_batcher.clear()
        return game

    def receive(self, game: Rac3Interface, name: str) -> None:
        game.item_received(RAC3_ITEM_DATA_TABLE[name].AP_CODE, None, None, 0)
        game.gadget_cycler()
        game.clank_cycler()

    def test_both_orders(self) -> None:
        for version in (RAC3VERSION.US_ID, RAC3VERSION.EU_ID, RAC3VERSION.JP_ID):
            for mode, first, second in (
                (ClankOptions.option_reversed_progressive, RAC3ITEM.THRUSTER_PACK, RAC3ITEM.HELI_PACK),
                (ClankOptions.option_shuffled_progressive, RAC3ITEM.HELI_PACK, RAC3ITEM.THRUSTER_PACK),
            ):
                with self.subTest(mode=mode, version=version):
                    game = self.make_client(mode, version)
                    self.receive(game, RAC3ITEM.PROGRESSIVE_PACK)
                    self.assertEqual(game._read8(RAC3STATUS.NO_CLANK), 0)
                    self.assertEqual(game._read8(gadget_data[first].UNLOCK_ADDRESS), 1)
                    self.assertEqual(game._read8(gadget_data[second].UNLOCK_ADDRESS), 0)
                    self.assertEqual(game._read32(RAC3STATUS.PENDING_PACK), gadget_data[first].ID)
                    self.assertEqual(game._read8(RAC3STATUS.PREFER_THRUSTER_PACK), int(first == RAC3ITEM.THRUSTER_PACK))
                    for address in (RAC3STATUS.ACTIVE_PACK, RAC3STATUS.SELECTED_PACK, RAC3STATUS.STORED_PACK,
                                    RAC3STATUS.PENDING_PACK):
                        game._write32(address, gadget_data[second].ID)
                    game._write32(RAC3STATUS.PACK_STATE, 2)
                    game.clank_cycler()
                    for address in (RAC3STATUS.SELECTED_PACK, RAC3STATUS.STORED_PACK, RAC3STATUS.PENDING_PACK):
                        self.assertEqual(game._read32(address), gadget_data[first].ID)
                    self.assertEqual(game._read32(RAC3STATUS.RESTORE_PACK), 1)
                    self.receive(game, RAC3ITEM.PROGRESSIVE_PACK)
                    self.assertEqual(game._read8(gadget_data[first].UNLOCK_ADDRESS), 1)
                    self.assertEqual(game._read8(gadget_data[second].UNLOCK_ADDRESS), 1)
                    self.assertEqual(game._read32(RAC3STATUS.PENDING_PACK), gadget_data[second].ID)
                    self.receive(game, RAC3ITEM.PROGRESSIVE_PACK)
                    self.assertEqual(game.UnlockItem[RAC3ITEM.PROGRESSIVE_PACK], 2)

    def test_special_cases(self) -> None:
        game = self.make_client(ClankOptions.option_reversed_progressive)
        game.clank_cycler()
        self.assertEqual(game._read8(RAC3STATUS.NO_CLANK), 1)
        self.receive(game, RAC3ITEM.PROGRESSIVE_PACK)
        game._write32(RAC3STATUS.PENDING_PACK, 4)
        game._write32(RAC3STATUS.PACK_STATE, 2)
        game._write32(RAC3STATUS.ACTIVE_PACK, gadget_data[RAC3ITEM.HELI_PACK].ID)
        game.klunk_fight = True
        game.clank_cycler()
        self.assertEqual(game._read8(RAC3STATUS.NO_CLANK), 1)
        self.assertEqual(game._read32(RAC3STATUS.PENDING_PACK), 4)
        self.assertEqual(game._read32(RAC3STATUS.RESTORE_PACK), 0)

    def test_thruster_alone_does_not_open_glide_shortcuts(self) -> None:
        for mode, first, second in (
            (ClankOptions.option_reversed_progressive, RAC3ITEM.PROGRESSIVE_PACK, RAC3ITEM.PROGRESSIVE_PACK),
            (ClankOptions.option_shuffled_independently, RAC3ITEM.THRUSTER_PACK, RAC3ITEM.HELI_PACK),
        ):
            for name in (RAC3SHORTCUTS.FLORANA_BRIDGE, RAC3SHORTCUTS.DAXX_TELEPORTER, RAC3SHORTCUTS.HIDEOUT_TAXI):
                with self.subTest(mode=mode, shortcut=name):
                    game = self.make_client(mode)
                    game.UnlockItem[RAC3ITEM.HYPERSHOT] = game.UnlockItem[RAC3ITEM.WARP_PAD] = 1
                    self.receive(game, first)
                    game.planet = RAC3_SHORTCUT_DATA_TABLE[name].PLANET
                    game.options.shortcuts = {name: 1}
                    game._write_bits = Mock()
                    game.shortcut_cycler()
                    game._write_bits.assert_not_called()
                    game.UnlockItem[RAC3ITEM.CHARGE_BOOTS] = 1
                    game.shortcut_cycler()
                    self.assertEqual(game._write_bits.called, name != RAC3SHORTCUTS.DAXX_TELEPORTER)
                    game.UnlockItem[RAC3ITEM.CHARGE_BOOTS] = 0
                    self.receive(game, second)
                    game._write_bits.reset_mock()
                    game.shortcut_cycler()
                    game._write_bits.assert_called()
