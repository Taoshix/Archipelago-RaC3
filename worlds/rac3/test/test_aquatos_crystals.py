"""Regression tests for the linked King Ameboid patches on the Aquatos main path."""
from struct import unpack
from unittest import TestCase
from unittest.mock import Mock

from worlds.rac3.client.rac3_interface import Rac3Interface
from worlds.rac3.constants.instruction import ORIGINAL_INSTRUCTIONS
from worlds.rac3.constants.region import RAC3REGION
from worlds.rac3.constants.version import RAC3VERSION


def branch_target(address: int, instruction: int) -> int:
    """Decode an unconditional MIPS branch relative to its delay slot."""
    assert instruction >> 16 == 0x1000
    offset = unpack("<h", instruction.to_bytes(4, "little")[:2])[0]
    return address + 4 + 4 * offset


class TestAquatosCrystals(TestCase):
    def setUp(self):
        self.game = Rac3Interface()
        self.game.planet = RAC3REGION.AQUATOS
        self.game.current_game = RAC3VERSION.US_ID
        self.game.write_batcher = {}
        self.game.pypine = Mock()

    def test_king_reward_branch(self):
        for version, crystal, reward in (
            (RAC3VERSION.US_ID, 0x003A1B34, 0x003A1DA0),
            (RAC3VERSION.US_GH_ID, 0x003A1B34, 0x003A1DA0),
            (RAC3VERSION.EU_ID, 0x003A387C, 0x003A3AE8),
            (RAC3VERSION.JP_ID, 0x003AC214, 0x003AC480),
        ):
            with self.subTest(version=version):
                self.game.current_game = version
                self.game.write_batcher.clear()
                self.game.pypine.read_bytes.return_value = ORIGINAL_INSTRUCTIONS[crystal]
                self.game.pypine.read_int32.return_value = ORIGINAL_INSTRUCTIONS[reward]
                self.game.patch_cycler()
                writes = self.game.write_batcher
                self.assertEqual([address for address, _ in writes], [crystal, reward])
                body = writes[crystal, self.game.DataType.BYTES]
                branch = writes[reward, self.game.DataType.INT32]
                # Check the wrapper entry, original reward call and return to the epilogue.
                self.assertEqual(branch_target(reward, branch), crystal + 12)
                words = unpack("<17I", body)
                self.assertEqual(words[11], ORIGINAL_INSTRUCTIONS[reward])
                self.assertEqual(branch_target(crystal + 15 * 4, words[15]), reward + 8)

                self.game.pypine.read_bytes.return_value = body
                self.game.pypine.read_int32.return_value = branch
                writes.clear()
                self.game.patch_cycler()
                self.assertFalse(writes)

    def test_unexpected_instructions_leave_both_sites_alone(self):
        crystal, reward = 0x003A1B34, 0x003A1DA0
        pine = self.game.pypine
        for bad_site in (crystal, reward):
            with self.subTest(bad_site=bad_site):
                pine.read_bytes.return_value = b"" if bad_site == crystal else ORIGINAL_INSTRUCTIONS[crystal]
                pine.read_int32.return_value = 0 if bad_site == reward else ORIGINAL_INSTRUCTIONS[reward]
                self.game.patch_cycler()
                self.assertFalse(self.game.write_batcher)

    def test_sewers_untouched(self):
        self.game.planet = RAC3REGION.AQUATOS_SEWERS
        self.assertNotIn(0x003A1B34, self.game.get_planet_patch_instructions())
        self.assertNotIn(0x003A1DA0, self.game.get_planet_patch_instructions())
