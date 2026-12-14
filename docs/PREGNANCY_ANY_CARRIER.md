# A pregnancy for any couple, and a man who carries the baby (owner items #8 and #9): step 0

> **Status: proved on retail; re-prove on B200.** Every address below is the RETAIL Virtual Families 2.exe's. The B200
> core executable is a different build: the B200 tests in `tests/test_pregnancy_any_carrier.py` (they skip without
> `VF2_B200_CORE_EXE`) must pass on the main PC before any finding is used for B200.

Research and tests only. Nothing in the game, the exe build or the patcher changes in this step. It answers one
question: can the game's own pregnancy code carry a baby for any villager (a man, or either partner of a same-sex
couple) without breaking? For Virtual Families 2 the answer is **NOT SAFE as it stands**. The pregnancy itself works
for any carrier, but the baby's parent records name the carrier as the mother (below). The coming "pregnant" effect
(Custom Events host v4, effect 21) **stays disabled for a man carrying until the father/mother swap is proven live**
on B200. A woman carrying, in either kind of couple, needs no swap.

## How the game makes a baby (retail)

- **The conception step** (CVillagerPlans::ProcessCurrentPlan, from 0x49F5A1) takes the mother from GetMatriarch
  0x498D40 and the father from GetPatriarch 0x498DB0. Each is the first villager in slot order who is active, at
  home, alive, has a career, and is of that sex; with nobody of that sex the answer is null. The step checks that the
  villager running it is a woman (0x49F5D1), rolls ChanceOfPregnancy (0x49F5FA), then calls CVillager::Impregnate
  0x495360 at 0x49F620 with ecx = the mother. It passes the constant name "Joey" (0x4E39B0) and the father's head
  and body. This is retail's only Impregnate call.
- **Impregnate** stores the carrier's age as the conception time (+0x6B18), how many babies (+0x6B1C) and the
  partner's head and body (+0x6AF0, +0x6AEC). It spawns the babies (SpawnPeepFull 0x49ACC0, twins 0x49AD30), adds
  them to the Family Tree (AddOffspring 0x490360), hides them (+0x1BB84 = 0), and writes their places to
  theGameState's reserved list +0x25AB0 / +0x25AB4 / +0x25AB8 (0x4954C3..0x4954CF, 0x495582, 0x4955EF).
- **The delivery** (0x49BC47..0x49BED1, in the physiology pass) runs for a living villager whose +0x6B18 is set,
  once the term is up. It shows the babies in the reserved list, clears the list and the pregnancy, and sets the
  wait before the next baby (gs+0x25AE0).

## What step 0 proved

| Retail address | Finding | Test |
| --- | --- | --- |
| 0x495360 Impregnate, 0x49BC47..0x49BED1 delivery | No instruction of either reads any villager's sex (+0x6A58). | `test_impregnate_and_the_delivery_never_read_a_sex` (a memory watch on every sex field) |
| 0x495381 / 0x49538D (Impregnate), 0x49BC6D / 0x49BC79 (delivery) | GetMatriarch / GetPatriarch are called, and each answer is null-checked before use. Impregnate uses them only for fertility, the twin bonus (+0x6B40). The delivery uses them only for the next baby's wait (gs+0x25AE0). | `test_retail_accessors_answer_null_for_a_missing_sex`, and the two-men and two-women cases running whole |
| 0x4903BA (AddOffspring) | The only other sex read while a baby is made: the new baby's own sex, copied into its Family Tree entry. | the same memory-watch test |
| Impregnate on a man | Returns 1. His pregnancy field is set, +0x6B1C is 1, the reserved list is (baby, -1, -1), and the baby waits hidden. The delivery shows the baby and clears everything. Nothing is delivered before term. | `test_any_carrier_conceives_and_delivers`, `test_retail_nothing_is_delivered_before_term` |
| Two men, two women | The same, with the real accessors answering null for the missing sex. | the same tests, `[two men]` and `[two women]` |

From the research (disassembly, not run here):

- 0x498E5A counts the Matriarch's expected babies. A man's pregnancy is not counted. This only affects wording.
  0x49AB30 is null-checked.
- Sex is read together with the pregnancy at:
  - 0x4A74C0 / 0x4A7770 / 0x4A8310 / 0x4A8450: the rest behavior 0x175, and voice 0x82C by sex;
  - 0x496600: StartEmbrace's refusals, before conception;
  - 0x43D5A7: a drop on a pregnant villager gives message 0x772, worded by sex (cosmetic; check the pronoun
    live);
  - 0x43C2A0 / 0x43C4BB: the drop's same-sex check.

  None of them is in the delivery.

**On B200:** the exe build links VF2ResolveMissingMatriarch / VF2ResolveMissingPatriarch into the accessors' null
path (work/patch_mobile_furniture_pack.py, "VF2ResolveMissing"). For a married same-sex pair they can answer the
other spouse instead of null. Both readers only use the answer for the twin bonus and the next baby's wait, so either
answer is safe. `test_b200_accessors_for_a_same_sex_couple` checks that B200's answer is null or one of the couple.

## NOT SAFE: the baby's parent records

Impregnate gives SpawnPeepFull these arguments (0x49546E..0x4954B7):

- parent 1 = the name it was given ("Joey"), with the PARTNER's head and body;
- parent 2 = the CARRIER's own name, head and body.

CVillager::Init stores them as the baby's father and mother fields (0x495F51..0x495F8E: bio +0x34 / +0x4E names,
+0x68 / +0x6C the father's head and body, +0x70 / +0x74 the mother's). docs/vf2-save-format.md (CVillagerBio)
records that DrawDetailVillagerParents shows those fields and draws the parents' heads. So for a man carrying, the
baby's Details name HIM as its Mother and draw him there. This is the bug the Virtual Villagers patcher fixed with
its parents-by-sex swap.

`test_the_babys_mother_fields_are_the_carriers` documents today's behavior. Retail runs Init's own copy on the
arguments Impregnate passed. B200 checks the arguments by the meaning of Init's parameters, because Init's copy is
not pinned on B200.

- **A man carrying:** mother = the man, father = "Joey" with the woman's looks. This is the bug.
- **A woman carrying, in a same-sex couple:** mother = her, father = "Joey" with her partner's looks. This is already
  right, so no swap is needed. The same holds for a woman carrying in an opposite-sex couple, as today.

The fix (the main PC's, exe side, Custom Events host v4): swap the father and mother name and looks on the hidden
babies right after Impregnate, for a man carrying only. First the main PC pins DrawDetailVillagerParents and the
Impregnate store sites on B200, and confirms which sheet it draws for each parent. Until that swap is proven live,
effect 21 refuses a man carrying.

## One pregnancy per house

theGameState keeps ONE reserved list. Impregnate overwrites it without checking it (0x4954C3..0x4954CF). The
delivery shows whatever the list holds, whoever is delivering. So when a second villager conceives while someone in
the house is still expecting:

- the list holds only the second pregnancy's babies;
- the first carrier's delivery shows the SECOND carrier's babies, and the second carrier's delivery finds the list
  empty;
- the first carrier's own babies stay hidden for good. They are still children in the Family Tree, and FindEmptySlot
  0x499550 gives their place to the next newcomer.

`test_a_second_pregnancy_in_the_house_hides_the_first_baby_for_good` shows this on retail (and on B200). It documents
today's game behavior: the corruption the guard must prevent. **Any new way to start a pregnancy must require that
nobody living in the house is expecting (+0x6B18 is 0).** The reserved places alone are not the test: a mother who
died expecting leaves them set for good (only the delivery, which runs for the living, clears them), and a guard on
them would stop every later baby in the house (laptop2/fix-revive-second-pregnancy).

### Can an existing path start a second pregnancy today?

Checked for every path that reaches Impregnate:

- **The game's own step** has no check of the house. Only the Matriarch can be the mother. The refusals before the
  step look at the couple only: StartEmbrace's refusals, the drop's checks, and TryToMakeBaby's same-sex skip
  (VF2SkipSameSexTryToMakeBaby). This step did not prove whether a drop of the husband onto his expecting wife can
  still reach the step; that is a live check.
- **Force Successful Pregnancy and the next-pregnancy store rows** add no Impregnate call:
  - VF2ChanceOfPregnancyForced replaces the roll in the same step. It refuses a same-sex marriage, and the cheat
    (mask 0x4) answers yes.
  - VF2ImpregnateAndClearForce passes the call on and clears the one-shots.
  - VF2ApplyForcedBirthCount sets the babies' count inside Impregnate.

  None of these chooses who conceives, so none can start a second pregnancy.
- **Custom Events (b200customevents, host v3)** has no pregnancy effect today.
- **b200revive CAN, through the stock accessor.** A spouse who died childless comes back WITH THEIR CAREER after the
  partner remarried (docs/revive.md). They live in the house as a family member. Example: Ben's late wife Cat comes
  back while his wife Ana is expecting, in a place before Ana's. GetMatriarch then answers Cat (the first woman at
  home with a career), and the step starts a second pregnancy. Ana's baby is then lost as above. (If Cat's place
  comes after Ana's, the Matriarch is Ana again, already expecting, and Impregnate runs on her a second time.) This
  is a save-corrupting bug in today's code.
  - `test_retail_the_step_chooses_a_second_woman_while_another_expects` runs the game's own step on that house.

  **Fixed** in its own PR (laptop2/fix-revive-second-pregnancy, B213), in the exe build. On B200, TryToMakeBaby has
  its own Impregnate call (runtime/b200_skin_sites.py ms_conceive), so it is a second route, not only a refusal
  before the step. Both routes now ask VF2SomeoneExpecting: ProcessCurrentPlan's Impregnate wrapper answers false,
  and TryToMakeBaby's entry trampoline leaves. The tests are in tests/test_pregnancy_any_carrier.py. This branch
  carries the same file, so it merges cleanly after that PR. The guard's emulated tests need VF2_REVIVE_EXE.

## What the main PC must run on B200

1. `VF2_B200_CORE_EXE=<core exe> python -m pytest tests/test_pregnancy_any_carrier.py`: every B200 case must pass.
   Note what `test_b200_accessors_for_a_same_sex_couple` gets: null, or the other spouse.
2. The one-pregnancy guard's tests (laptop2/fix-revive-second-pregnancy) run with VF2_REVIVE_EXE, an executable
   built from that branch.
3. Pin DrawDetailVillagerParents and the Impregnate store sites on B200. Confirm live that a man carrying shows as the
   Mother, then prove the swap live before effect 21 allows a man carrying.
4. Live: a man carrying walks and works as usual, the delivery happens at term, and the baby appears. Also check the
   wording of message 0x772 for a man, and whether a drop of the husband onto his expecting wife is refused.
