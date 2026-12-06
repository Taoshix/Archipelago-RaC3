"""Runtime patches for the Ranger mission availability check."""

from collections.abc import Callable
from dataclasses import dataclass
from struct import pack

from worlds.rac3.constants.instruction import RAC3INSTRUCTION
from worlds.rac3.constants.progress_flag import RAC3PROGRESSFLAG
from worlds.rac3.constants.region import RAC3REGION
from worlds.rac3.constants.version import RAC3VERSION


RANGER_AVAILABILITY_BRANCH_OFFSET = 0x0C
RANGER_AVAILABILITY_BRANCH = 0x5443000F  # bnel v0,v1,availability + 0x4C
RANGER_AVAILABILITY_DELAY_SLOT = 0x90A30053  # lbu v1,0x53(a1)


@dataclass(frozen=True)
class RangerMissionPatch:
    code_address: int
    first_descriptor: int
    descriptor_mask: int
    availability_addresses: dict[str, int]
    story_flag: tuple[int, int] | None = None

    def availability_address(self, game_id: str) -> int | None:
        version = RAC3VERSION.US_ID if game_id == RAC3VERSION.US_GH_ID else game_id
        return self.availability_addresses.get(version)

    def code_cave(self, availability_address: int, address_convert: Callable[[int], int]) -> bytes:
        allow_branch = 0x03E00008  # jr ra
        allow_delay_slot = 0x24020001  # li v0,1
        story_check = b""
        if self.story_flag is not None:
            flag, bit = self.story_flag
            address = address_convert(flag)
            high = (address + 0x8000) >> 16
            low = address & 0xFFFF
            allow_branch = 0x08000000 | ((self.code_address + RAC3INSTRUCTION.RANGER_MISSION_HOOK_SIZE) >> 2)
            allow_delay_slot = 0x3C040000 | high  # lui a0,flag_hi
            story_check = pack(
                "<6I",
                0x90860000 | low,        # lbu a2,flag_lo(a0)
                0x30C60000 | (1 << bit), # andi a2,a2,flag_bit
                0x10C0FFF9,             # beq a2,zero,vanilla_with_descriptor
                0x00000000,             # nop
                0x03E00008,             # jr ra
                0x24020001,             # li v0,1
            )

        # The hook's delay slot loads the selected descriptor from the mission Moby's pVars.
        return pack(
            "<16I",
            0x240600FF,                                         # li a2,0xFF
            0x1066000C,                                         # beq v1,a2,vanilla_without_descriptor
            0x24640000 | ((-self.first_descriptor) & 0xFFFF),    # addiu a0,v1,-first_descriptor
            0x2C860000 | self.descriptor_mask.bit_length(),      # sltiu a2,a0,descriptor_count
            0x10C00007,                                         # beq a2,zero,vanilla_with_descriptor
            0x24060000 | self.descriptor_mask,                   # li a2,descriptor_mask
            0x00863006,                                         # srlv a2,a2,a0
            0x30C60001,                                         # andi a2,a2,1
            0x10C00003,                                         # beq a2,zero,vanilla_with_descriptor
            0x00000000,                                         # nop
            allow_branch,
            allow_delay_slot,
            0x08000000 | ((availability_address + 0x4C) >> 2),   # vanilla_with_descriptor
            0x00000000,                                         # nop
            0x08000000 | ((availability_address + 0x14) >> 2),   # vanilla_without_descriptor
            0x00000000,                                         # nop
        ) + story_check


RANGER_MISSION_PATCHES: dict[str, RangerMissionPatch] = {
    RAC3REGION.MARCADIA: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_MISSION_HOOKS, 0x02, 0x1F,
        {RAC3VERSION.US_ID: 0x0032F518, RAC3VERSION.EU_ID: 0x0032FDF8, RAC3VERSION.JP_ID: 0x00339940},
    ),
    RAC3REGION.BLACKWATER_CITY: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_MISSION_HOOKS + RAC3INSTRUCTION.RANGER_MISSION_HOOK_SIZE, 0x0B, 0x07,
        {RAC3VERSION.US_ID: 0x0032A060, RAC3VERSION.EU_ID: 0x0032A5A8, RAC3VERSION.JP_ID: 0x00334460},
    ),
    RAC3REGION.ARIDIA: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_MISSION_HOOKS + 2 * RAC3INSTRUCTION.RANGER_MISSION_HOOK_SIZE, 0x13, 0x1F,
        {RAC3VERSION.US_ID: 0x0032C3F0, RAC3VERSION.EU_ID: 0x0032C9D8, RAC3VERSION.JP_ID: 0x00336870},
    ),
    RAC3REGION.METROPOLIS_RANGERS: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_MISSION_HOOKS + 3 * RAC3INSTRUCTION.RANGER_MISSION_HOOK_SIZE, 0x1C, 0x1F,
        {RAC3VERSION.US_ID: 0x00328538, RAC3VERSION.EU_ID: 0x00328B08, RAC3VERSION.JP_ID: 0x00332920},
    ),
    RAC3REGION.TYHRRANOSIS_RANGERS: RangerMissionPatch(
        # Descriptor 0x23 has no named mission and keeps its vanilla prerequisite.
        RAC3INSTRUCTION.RANGER_MISSION_HOOKS + 4 * RAC3INSTRUCTION.RANGER_MISSION_HOOK_SIZE, 0x21, 0x1B,
        {RAC3VERSION.US_ID: 0x0032A550, RAC3VERSION.EU_ID: 0x0032AAE8, RAC3VERSION.JP_ID: 0x003349D0},
    ),
    RAC3REGION.TYHRRANOSIS: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_STORY_MISSION_HOOKS, 0x07, 0x0F,
        {RAC3VERSION.US_ID: 0x0032BB50, RAC3VERSION.EU_ID: 0x0032BEF8, RAC3VERSION.JP_ID: 0x00335E30},
        story_flag=RAC3PROGRESSFLAG.TYHRRANOSIS_RANGER_DROPSHIP_SPAWNS,
    ),
    RAC3REGION.METROPOLIS: RangerMissionPatch(
        RAC3INSTRUCTION.RANGER_STORY_MISSION_HOOKS + RAC3INSTRUCTION.RANGER_STORY_MISSION_HOOK_SIZE, 0x0E, 0x1F,
        {RAC3VERSION.US_ID: 0x00336788, RAC3VERSION.EU_ID: 0x00336C60, RAC3VERSION.JP_ID: 0x00340B70},
        story_flag=RAC3PROGRESSFLAG.METROPOLIS_DEFEATED_KLUNK,
    ),
}
