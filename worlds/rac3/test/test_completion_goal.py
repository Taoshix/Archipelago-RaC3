"""Percentage goals must count each location even when several share an access rule."""
from dataclasses import replace

from BaseClasses import CollectionState
from worlds.rac3.constants.event import RAC3EVENT
from worlds.rac3.constants.items import RAC3ITEM
from worlds.rac3.locations import get_completion_location_names
from worlds.rac3.options.lock_cc_options import LockCommandCenter
from worlds.rac3.options.sewer_options import SewerCrystals
from worlds.rac3.rules import ReachableLocations
from worlds.rac3.test.base import RAC3TestBase


class TestCompletionGoal(RAC3TestBase):
    options = {
        "goal_completion": 65,
        "lock_command_center": LockCommandCenter.option_true,
        "sewer_crystals": SewerCrystals.option_all,
        "sewer_limitation": 101,
    }

    def test_completion_matches_individual_checks(self):
        for locked in (True, False):
            with self.subTest(locked=locked):
                if not locked:
                    self.options = {**type(self).options, "lock_command_center": LockCommandCenter.option_false}
                    self.world_setup(seed=42)
                names = get_completion_location_names(
                    (loc.name for loc in self.world.get_locations() if loc.address), locked,
                )
                rule = self.world.get_location(RAC3EVENT.COMPLETION[0]).access_rule
                self.assertIsInstance(rule, ReachableLocations.Resolved)
                self.assertEqual(set(rule.location_dependencies()), names)
                self.assertEqual(rule.count, (65 * len(names) + 99) // 100)
                self.assertEqual(sum(weight for _, weight in rule.checks), len(names))
                self.assertLess(len(rule.checks), len(names))

                def check(state: CollectionState) -> None:
                    reachable = sum(state.can_reach_location(name, self.player) for name in names)
                    for required in (1, max(1, reachable - 1), max(1, reachable), reachable + 1, rule.count, len(names)):
                        self.assertEqual(replace(rule, count=required)(state), reachable >= required, required)

                state = CollectionState(self.multiworld)
                check(state)
                state.collect(self.world.create_item(RAC3ITEM.AQUATOS))
                check(state)
                state.collect(self.world.create_item(RAC3ITEM.MAP_O_MATIC))
                check(state)
                boots = self.world.create_item(RAC3ITEM.GRAV_BOOTS)
                state.collect(boots)
                previous = state.copy()
                state.remove(boots)
                check(state)
                check(previous)
                check(self.multiworld.get_all_state())
