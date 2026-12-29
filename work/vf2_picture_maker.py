"""Picture Studio (Tools tab -> "Picture Studio..."): the family in a save, and family members you make yourself,
drawn exactly as Virtual Families 2 draws them, saved as PNG pictures with a clear (transparent) background.

The Fish and Plant Tycoon Fix Patcher's Picture Studio (src/picture_studio.py), made for this game:

* "From my save": the save folder and the family (read only); everyone the save holds, by where they are (at
  home, left home, gone: only in the Family Tree), and the outfits in the tool tray. Everyone can be shown in every
  way the game draws people (ALL_VIEWS: in the house in any body frame and head turn, on the Details screen, on an
  event screen, as the main screen's portrait, in the Family Tree as a parent or as a child, and their outfit as
  the tool tray shows it), at home or not (the owner, 2026-12-07: "we should always be able to choose all the
  posings"); the list says where the game draws them now, and that is the way first shown. A way that cannot be
  drawn for an entry (a person's way for a tool-tray outfit) stays in the list, grayed with its reason (why_not).
* "Make your own": any sex, age, head (hairstyle) and outfit, in any of those ways.
* "Everything" (the Virtual Villagers patcher's name): every picture the game has (vf2_game_pictures and the
  vf2_art_*.py modules), the same pictures as the Virtual Families 1 patcher's Every picture tab: every picture file
  whole and every cell the game cuts from it, and the pictures the game assembles (bars and meters at their levels,
  buttons in their states, dialogs, the house, weather and night, pets and animations, screens, fonts), by category,
  with the count of pictures beside each line; Find and Show (used, unused, not checked, the patcher's); "(unused)"
  says why the game never shows it. Save PNG, Save all of this (the picked one's group), Save all (a category, or
  every category), Save all in this group, Save all shown, each in a folder per category.
* Both people tabs: in the house, any item a family member can carry (every cell of carrying.png and
  collectables_small.png, the ones the game never shows too, each labeled), in any body position (which sets the
  frame and direction, as CVillager::StartWaiting does), facing any direction (CVillager+1BB90), alive or as the
  ghost the game draws when one dies. On every view, any skin tone of the patcher's Skin Tones (Default/Base Game and the
  ten, offered whether or not the patch is in the game; From my save starts at the tone its file keeps), and the
  held babies' own tone, drawn as vf2skin_b200.dll draws them (vf2_skin_art.Toner). "Pictures": as the game
  folder has them, or the stock game's (where My pictures put the player's own over a game picture, the original
  it keeps). Make your own also draws an outfit as the tool tray shows it, at every age below 14.
* PNGs: clear, cut to the drawn pixels with a small margin (or none), at the game's size, 2x or 4x (crisp) or any
  width and height (smooth). The waifu2x 2x / 4x sizes (the picture kit's waifu2x.py) and Upscaled Art 4x (the
  picture kit's studio.py) are built but not offered (OFFER_UPSCALING; the owner, 2026-12-09: "hold on the upscale work until I say so").

* "My pictures" (vf2_my_pictures_tab, vf2_my_pictures): yours in place of one of the game's pictures -- from a
  picture file, text in the game's fonts or another tab's picture, fitted to its size -- kept in the patcher's own
  "My Pictures" folder and put into a modded game folder (its original kept, and put back) only when asked.

The pictures come from the game folder chosen in the window (the patcher's modded game, or the original); a
modded game with the patcher's expansion outfits is drawn with them (vf2_people_pictures). No game art ships with
the patcher. Nothing is written but the PNGs the player saves and, on My pictures, the pictures kept and the ones
put into (or back in) a modded game folder: the save is only read.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import vf2_genealogy as gen
import vf2_game_pictures as gp
import vf2_long_paths as lp
import vf2_people_pictures as pp
import vf2_picture_image as pi
import vf2_save_reader as reader
import vf2_sex_changes
import vf2_skin_tones as skin
import vf2_upscaled_art as upscaled
import scroll_both
from vf2_scrollbars import fit_window, horizontal_bar, open_page_window, window_page

TITLE = "Picture Studio"
# waifu2x sizes (the owner, 2026-12-08: "implement the waifu2x upscaling on the picture studio too!!!!!!!!"): redrawn
# smooth and sharp by waifu2x (the picture kit's waifu2x.py), the transparent background kept.
WAIFU2X_SIZES = {"w2x2": 2, "w2x4": 4}
# Upscaled Art 4x (the owner, 2026-12-09: "make sure picture studio can have the upscaled art too"): drawn from the
# patcher's bundled 4x game art (the picture kit's studio.py, vf2_upscaled_art), only while that art is there.
UPSCALED_ART_SIZE = upscaled.SIZE_KEY
# Neither is offered for now (the owner, 2026-12-09: "hold on the upscale work until I say so").
OFFER_UPSCALING = False
PREVIEW = 300                          # the preview area's side, in pixels
WIDTH, HEIGHT = 1220, 820             # the Virtual Villagers patcher's Picture Studio (vv_picture_studio.py:222-224)
MIN_WIDTH, MIN_HEIGHT = 780, 520

HOUSE, DETAILS, EVENT, MAIN, TREE, TREE_CHILD, TRAY = ("house", "details", "event", "main", "tree", "tree_child",
                                                        "tray")
VIEW_NAMES = {
    HOUSE: "In the house",
    DETAILS: "Details screen",
    EVENT: "Event screen",
    MAIN: "Main screen portrait",
    TREE: "Family Tree, as a parent",
    TREE_CHILD: "Family Tree, as a child",
    TRAY: "Tool tray",
}
# Every way the game draws a person (every caller of its person draws, runtime/b200_skin_sites.py), offered for
# everyone the save holds and in Make your own, as the Virtual Villagers patcher's Picture Studio offers every pose
# for every villager: the house (CVillagerManager::DrawVillager; the main menu's family too), the Details screen
# (CVillager::DrawDetailVillager; Adoption and the marriage proposal too), an event pop-up's portrait
# (CVillager::DrawEventVillager at 1.0), the main screen's portrait (the same draw at 1.2, facing you), the Family
# Tree's parents (CFamilyTreeScene::DrawPeep at 1.0) and children (at 0.6), and the tool tray's outfit picture.
PERSON_VIEWS = (HOUSE, DETAILS, EVENT, MAIN, TREE, TREE_CHILD)
ALL_VIEWS = PERSON_VIEWS + (TRAY,)
TREE_VIEWS = (TREE, TREE_CHILD)
UNAVAILABLE = "not available"           # added to a view's name in the list when it cannot be drawn for the pick
DEFAULT_FRAME = pp.EVENT_FRAME          # standing, facing out (the event screens' own frame)
DEFAULT_TURN = 5                        # the face looking straight out
AGES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 19, 20, 25, 30, 35, 40, 44, 45, 50, 55, 60,
        70]                             # every year below 14 (each is drawn a little bigger), then the looks
GROUPS = ("At home", "Left home", "Died", "In the Family Tree", "Tool tray")
SAVED_TONE = "saved"                    # From my save: the tone the Skin Tones file keeps
SAME_TONE = "same"                      # the babies: the family member's own tone


# ------------------------------------------------------------------ what the save holds


@dataclass(frozen=True)
class SavedItem:
    """One entry of From my save. `views`: every way offered (ALL_VIEWS: always all of them, the ones that cannot
    be drawn for this entry grayed with why_not's reason); `drawn_in`: the ways the game draws them now (the
    list's "In the game" column, the first picked when they are clicked, and the way Save all draws them)."""
    id: str
    label: str
    group: str
    views: tuple
    person: pp.Person | None = None
    tray: pp.TrayOutfit | None = None
    detail: str = ""
    tone: int = 0                       # the skin tone the Skin Tones file keeps for them (0: none, Default/Base Game)
    baby_tone: tuple = ()               # the tones it keeps for the babies she is expecting, one each in the order the
                                        # game draws them (0: the game's own art)
    drawn_in: tuple = ()


def why_not(item: SavedItem, view: str) -> str:
    """"" when `item` can be drawn `view`, else the short reason the choice is grayed out (never drawn some other
    way instead). Every family member has every way: the game draws every age from the same cells (only smaller
    below 14, the head old from 45). A tool-tray outfit is a picture of an outfit, not of a person."""
    if view not in VIEW_NAMES:
        return "the game draws no one this way"
    if item.person is None and view != TRAY:
        return ("an outfit in the tool tray is not a family member (no sex, age or head to draw); Make your own "
                "draws any outfit on anyone")
    if item.person is None and item.tray is None:
        return "nothing to draw"
    return ""


def view_label(item: SavedItem | None, view: str) -> str:
    """A view's name in the Drawn as list: grayed (marked not available) when why_not has a reason."""
    if item is not None and why_not(item, view):
        return f"{VIEW_NAMES[view]} ({UNAVAILABLE})"
    if item is not None and item.drawn_in and view not in item.drawn_in:
        return f"{VIEW_NAMES[view]} - {NOT_DRAWN_SO}"
    return VIEW_NAMES[view]


NOT_DRAWN_SO = "not drawn so for them in this save"


def tray_of(person: pp.Person) -> pp.TrayOutfit:
    """A family member's outfit as the tool tray shows an outfit (its picture: their body row)."""
    return pp.TrayOutfit(0, person.sex, person.body, False)


HOUSE_ONLY = ("frame", "turn", "babies", "carrying", "position", "direction", "shadow", "ghost", "baby_skin")


def gray_reasons(view: str, options: dict, unavailable: bool = False, keys=None) -> dict:
    """{choice key: why it is grayed out} for `view`: the house's choices only in the house; a body position with
    a frame of its own sets the frame (and, unless the game picks a walking direction at random, the direction);
    the Details screen's head turn and the event screen's head only there; no age in the Family Tree; the outfit
    picture is the outfit alone. A view that cannot be drawn for the pick (`unavailable`) grays every choice but
    the view. `keys`: only these choices (the window's)."""
    out: dict = {}
    every = set(keys) if keys is not None else set(HOUSE_ONLY) | {"age", "head", "big_turn", "facing", "skin",
                                                                   "sex", "body"}
    if unavailable:
        return {k: "this view cannot be drawn for them" for k in every if k != "view"}

    def put(key: str, why: str) -> None:
        if key in every and key not in out:
            out[key] = why

    if view == TRAY:
        for key in ("age", "head", "turn", "big_turn", "facing", "skin"):
            put(key, "the outfit picture is the outfit alone")
    if view in TREE_VIEWS:
        put("age", "the Family Tree draws no age (always the young head)")
    if view != HOUSE:
        for key in HOUSE_ONLY:
            put(key, "only the house draws it")
    elif options.get("position") is not None:
        anim, direction = pp.body_positions()[int(options["position"])]
        if anim >= 0:
            put("frame", "the body position sets it")
        if direction != -2:
            put("direction", "the body position sets it")
    if view != DETAILS:
        put("big_turn", "only the Details screen has it")
    if view == MAIN:
        put("facing", "the main screen's portrait always faces you")
    elif view != EVENT:
        put("facing", "only the event screen has it")
    return out


def grayed_text(reasons: dict, names: dict) -> str:
    """The line under the choices naming each grayed-out choice with its reason."""
    if not reasons:
        return ""
    order = [k for k in names if k in reasons] + [k for k in reasons if k not in names]
    parts = [f"{names.get(k, k).rstrip(':')} ({reasons[k]})" for k in order]
    return "Grayed out: " + "; ".join(parts) + "."


def away_note(item: SavedItem, view: str) -> list[str]:
    """What is said when someone is drawn a way the game no longer draws them (left home, died, earlier
    generations: only in the Family Tree now)."""
    if item.person is None or not item.drawn_in or view in item.drawn_in:
        return []
    if view == TRAY:
        return ["Not drawn so for them in this save: their outfit, as the tool tray shows an outfit."]
    if set(item.drawn_in) <= set(TREE_VIEWS) and view not in TREE_VIEWS:
        return ["The game draws them now only in the Family Tree: drawn here as it draws a family member at home, "
                "with the sex, head, outfit and age the save keeps."]
    if view in TREE_VIEWS:
        place = "a parent" if view == TREE else "a child"
        return [f"Not drawn so for them in this save: the Family Tree as {place}, with the head and outfit the "
                "save keeps."]
    return []


def describe(person: pp.Person) -> str:
    years = person.age // pp.YEAR
    parts = [f"{pp.SEXES[person.sex]}, {years} year{'' if years == 1 else 's'} old ({pp.stage(person.age)})",
             f"head {person.head:02d} ({pp.hairstyle_name(person.sex, person.head)})",
             f"outfit {person.body:02d} ({pp.tier(person.body)})"]
    if person.babies:
        parts.append(f"expecting {person.babies} bab{'y' if person.babies == 1 else 'ies'}")
    return "; ".join(parts) + "."


NOT_CHECKED = "not checked against the game"


def notes(view: str, person: pp.Person | None, patched: bool, tray: pp.TrayOutfit | None = None,
          carrying: str | None = None, options: dict | None = None, tones: tuple = (0, 0),
          problems: list | None = None) -> list[str]:
    """What the picture does not show of the game's screen, and what has not been checked against the running
    game's own drawing (said in the window and in the README). `options`: the house's choices (position,
    direction, ghost); `tones`: the skin tone and the babies' (0 the game's own); `problems`: why a picture was
    drawn in the game's own skin."""
    out = []
    options = options or {}
    if view == HOUSE and person is not None:
        position = options.get("position")
        if position is not None and not pp.waiting_frame(int(position), DEFAULT_FRAME, None)[2]:
            out.append(f"Body position {position} has no frame of its own (nothing in the game waits in it): "
                       f"drawn in the body frame picked ({NOT_CHECKED}).")
        elif position is not None:
            out.append(f"Body position {position} sets the body frame and direction, as the game does.")
        if options.get("ghost"):
            out.append("Drawn as the game draws a ghost when it appears (three quarters solid, no shadow); it "
                       "fades as it rises.")
    if view != TRAY and person is not None and tones[0]:
        out.append(f"Skin tone {skin.tone_name(tones[0])}: drawn as the patcher's Skin Tones draws it.")
    held = pp.baby_tones(tones[1], person.babies) if view == HOUSE and person is not None and person.babies else ()
    if held and any(t != tones[0] for t in held):
        names = [skin.tone_name(t) if t else skin.GAME_OWN_LABEL for t in held]
        said = names[0] if len(set(names)) == 1 else ", ".join(names)
        out.append(f"The babies she is expecting: {said}.")
    for problem in problems or ():
        out.append(f"Drawn in the game's own skin: {problem}")
    item = pp.carried_item(carrying)
    if item is not None:
        if view == HOUSE:
            out.append(f"Carrying: {item.name}. {item.reason}")
        else:
            out.append(f"Carrying {item.name}: not drawn here; the game draws carried items only in the house.")
    if view == DETAILS and person is not None:
        out.append("Adoption and the marriage proposal draw people the same way.")
    if view == MAIN and person is not None:
        out.append("The main screen's portrait: the event portrait drawn 1.2 times as big, facing you.")
    if view == TREE_CHILD and person is not None:
        out.append("The Family Tree draws a generation's children at 60% (its two parents at full size).")
    if view in TREE_VIEWS:
        out.append("The Family Tree's own frame round the portrait is not drawn.")
    if view == HOUSE:
        out.append("Drawn as the house shows them at its normal zoom, standing on the floor.")
    if person is not None and person.body in pp.EXPANSION_BODIES and patched and view not in TREE_VIEWS:
        out.append("The patcher's expansion outfit is placed as the patcher's own code places it "
                   f"({NOT_CHECKED} while it runs).")
    if tray is not None and tray.picture >= pp.ROWS:
        out.append(f"An expansion outfit's tray picture is drawn as the game's own code draws row 49 ({NOT_CHECKED}).")
    return out


def kept_tones(folder: Path, slot: int, data: bytes, save) -> tuple[dict, tuple]:
    """({villager slot: tone 1-10}, the expecting mother's babies' tones) the patcher's Skin Tones file keeps for this
    save ("Virtual Families 2 Patcher Data\\Skin Tones\\<save>.dat", vf2_skin_tones), each found as
    vf2skin_b200.dll finds it: its villager slot, sex and stored name (SlotPerson); the babies one each, in the order
    the game reserved their slots, which is the order it draws their bundles (BabyTone). Default/Base Game, no tone
    yet, or no file: not in it (0). Read only."""
    try:
        _path, _raw, file, _problem = skin.choose_file(Path(folder), slot, data, save)
    except (OSError, ValueError, skin.SkinToneError):
        return {}, ()
    if file is None:
        return {}, ()

    def tone_of(record) -> int:
        stored = skin._stored_name(data, record.slot)
        entry = next((e for e in file.entries if e.slot == record.slot and e.gender == record.gender
                      and e.stored_name == stored), None)
        return entry.tone if entry is not None and 1 <= entry.tone <= skin.TONE_COUNT else 0

    found = {v.slot: tone_of(v) for v in save.villagers if v.active}
    babies = tuple(tone_of(v) for v in save.unborn())       # the reserved slots in order (the game fills them so)
    return {k: v for k, v in found.items() if v}, babies


def _tone_file(folder: Path, slot: int, data: bytes, save):
    try:
        return skin.choose_file(Path(folder), slot, data, save)[2]
    except (OSError, ValueError, skin.SkinToneError):
        return None


def tree_tones(folder: Path, slot: int, data: bytes, save) -> dict[str, int]:
    """{Family Tree seat ("g<generation>.p1", ".p2", ".c<k>"): tone 1-10} of every Family Tree entry the Skin Tones
    file holds, each found as vf2skin_b200.dll's TreePerson finds it: the person in the house the entry names (its
    villager slot, while the name and sex are theirs), else the entry holding this generation and place with the
    same name and sex, else the same person (name, sex, head and body) one generation over on the other side (an
    heir: a child of one generation, a parent of the next). Read only."""
    file = _tone_file(folder, slot, data, save)
    if file is None:
        return {}
    base = reader.gs_to_file(reader.GS_FAMILY_TREE)
    names_len = 25                                       # SKIN_VILLAGER_NAME_LEN: NameEquals compares 25 bytes

    def raw_name(at: int) -> bytes:
        name = data[at:at + names_len]
        end = name.find(b"\0")
        return bytes(name if end < 0 else name[:end])

    def is_peep(entry, peep, name: bytes) -> bool:
        return peep.present and entry.gender == peep.gender and entry.stored_name == name

    def slot_person(villager: int):
        record = save.villagers[villager]
        stored = skin._stored_name(data, villager)
        return next((e for e in file.entries if e.slot == villager and e.gender == record.gender
                     and e.stored_name == stored), None)

    out: dict[str, int] = {}
    for index, rec in enumerate(save.family_tree.generations):
        g = index + 1
        at = base + 4 + index * reader.FAMILY_RECORD_SIZE
        places = [(rec.parent1, at + 0x04, "p1"), (rec.parent2, at + 0xDC, "p2")]
        places += [(peep, at + 0x1B8 + k * reader.PEEP_RECORD_SIZE, f"c{k}") for k, peep in enumerate(rec.children)]
        for p, (peep, peep_at, seat) in enumerate(places):
            if not peep.present:
                continue
            name = raw_name(peep_at)
            entry = None
            if 0 <= peep.slot < len(save.villagers) and save.villagers[peep.slot].active:
                held = slot_person(peep.slot)
                if held is not None and is_peep(held, peep, name):
                    entry = held
            if entry is None:
                entry = next((e for e in file.entries if any(e.gen[j] == g and e.place[j] == p for j in range(2))
                              and is_peep(e, peep, name)), None)
            if entry is None:
                entry = next((e for e in file.entries if is_peep(e, peep, name) and e.head == peep.head
                              and e.body == peep.body and any(e.gen[j] and e.gen[j] in (g - 1, g + 1)
                                                              and (e.place[j] < 2) != (p < 2) for j in range(2))),
                             None)
            if entry is not None and 1 <= entry.tone <= skin.TONE_COUNT:
                out[f"g{g}.{seat}"] = entry.tone
    return out


UNKNOWN_AGE = 400                       # 20 years: a Family Tree entry whose age the save does not keep


def tree_view(seat: str) -> str:
    """The Family Tree view the game draws someone in: a generation's child ("g<n>.c<k>") at 60%, else (a parent,
    or a place not known) at full size."""
    return TREE_CHILD if ".c" in (seat or "") else TREE


def saved_items(folder: Path, slot: int) -> list[SavedItem]:
    """Everyone the save names, in family words, and the tool tray's outfits. Read only. A family member whose sex
    changed (Change sex: the slot's Sex Changes file, vf2_sex_changes) is one person, as on the Family Tree."""
    path = gen.save_path(folder, slot)
    data = lp.long_path(path).read_bytes()
    save = reader.parse_family_save(data)
    tones, baby_tone = kept_tones(folder, slot, data, save)
    seats = tree_tones(folder, slot, data, save)
    family = gen.build_family(save, slot, data=data, sidecar=gen._sidecar(Path(folder), slot),
                              sex_changed=vf2_sex_changes.changed_names(folder, slot))
    items: list[SavedItem] = []
    seen_slots: set[int] = set()
    for person in sorted(family.people.values(), key=lambda p: (p.generation, p.birth_record or 0, p.id)):
        if person.upcoming:
            continue                                   # a baby on the way is drawn only in its mother's arms
        record = save.villagers[person.slot] if person.slot is not None and 0 <= person.slot < len(save.villagers) \
            else None
        if record is not None and record.active:
            seen_slots.add(person.slot)
            babies = record.babies_expected if record.pregnancy_mark and 1 <= record.babies_expected <= 3 else 0
            drawn = pp.Person(sex=1 if record.gender else 0, head=record.head, body=record.body,
                              age=max(0, record.age_units), babies=babies)
            name = record.name or person.name or "(no name)"
            tree = tree_view(person.seat)
            if record.health > 0 and not record.left_home:
                group, drawn_in = "At home", (HOUSE, DETAILS, EVENT, MAIN, tree)
            elif record.left_home:
                group, drawn_in = "Left home", (tree,)
            else:
                group, drawn_in = "Died", (tree,)
            tone = tones.get(person.slot, 0)
            detail = describe(drawn) + (f" Skin tone: {skin.tone_name(tone)} (the Skin Tones file)." if tone else "")
            items.append(SavedItem(f"slot{person.slot}", name, group, ALL_VIEWS, drawn, detail=detail, tone=tone,
                                   baby_tone=baby_tone[:babies] if babies else (), drawn_in=drawn_in))
            continue
        if person.head is None or person.body is None or person.sex not in ("Male", "Female"):
            continue
        drawn = pp.Person(sex=pp.FEMALE if person.sex == "Female" else pp.MALE, head=person.head, body=person.body,
                          age=person.age if person.age is not None else UNKNOWN_AGE)
        why = "died" if person.gone == "died" else ("left home" if person.gone == "left" or person.left_home
                                                    else "no longer in the house")
        tone = seats.get(person.seat, 0)
        kept = f" Skin tone: {skin.tone_name(tone)} (the Skin Tones file)." if tone else ""
        age = (f" {drawn.age // pp.YEAR} years old ({pp.stage(drawn.age)})." if person.age is not None else
               f" The save does not keep their age: drawn at {UNKNOWN_AGE // pp.YEAR} years outside the Family Tree.")
        items.append(SavedItem(f"tree{person.id}", person.name or "(no name)", "In the Family Tree", ALL_VIEWS, drawn,
                               detail=f"{pp.SEXES[drawn.sex]}; {why}. The game draws them now only in the Family "
                                      f"Tree.{age}{kept}", tone=tone, drawn_in=(tree_view(person.seat),)))
    sidecar = None
    with contextlib.suppress(OSError):
        sidecar = lp.long_path(pp.outfit_sidecar_path(folder, slot)).read_bytes()
    for outfit in pp.tray_outfits(data, sidecar):
        sex = pp.SEXES[outfit.sex]
        whose = ("its own picture (the patcher's Outfit Pictures)" if outfit.own
                 else f"the last {sex.lower()} outfit bought, as the original game shows every {sex.lower()} outfit")
        items.append(SavedItem(f"tray{outfit.place}", f"{sex} Outfit, tray place {outfit.place + 1}", "Tool tray",
                               ALL_VIEWS, tray=outfit, drawn_in=(TRAY,),
                               detail=f"Outfit {outfit.picture:02d} ({pp.outfit_name(outfit.sex, outfit.picture)}): "
                                      f"{whose}."))
    order = {group: n for n, group in enumerate(GROUPS)}
    return sorted(items, key=lambda it: order.get(it.group, len(order)))     # stable: family order within a group


def render_item(art: pp.GameArt, item: SavedItem, view: str, *, frame: int = DEFAULT_FRAME,
                turn: int = DEFAULT_TURN, big_turn: int = 1, facing_you: bool = True, shadow: bool = True,
                patched: bool | None = None, carrying: str | None = None, position: int | None = None,
                direction: int | None = None, ghost: bool = False, skin_tone=SAVED_TONE, baby_skin=SAVED_TONE,
                problems: list | None = None) -> pi.Image:
    """The picture of one saved item, in one of its views. `skin_tone` and `baby_skin`: a tone 1-10, 0 for the
    game's own art, SAVED_TONE for the one the Skin Tones file keeps (the babies: as the game draws them). A view
    `item` cannot be drawn in (why_not) is refused with its reason, never drawn some other way."""
    reason = why_not(item, view)
    if reason:
        raise pi.PictureError(f"{VIEW_NAMES.get(view, view)} is not available: {reason}.")
    tone = item.tone if skin_tone == SAVED_TONE else int(skin_tone or 0)
    baby = item.baby_tone if baby_skin == SAVED_TONE else (tone if baby_skin == SAME_TONE else int(baby_skin or 0))
    tray = item.tray if item.tray is not None or view != TRAY else tray_of(item.person)
    return pp.render(art, plan_for(item.person, view, frame=frame, turn=turn, big_turn=big_turn,
                                   facing_you=facing_you, shadow=shadow,
                                   patched=art.patched if patched is None else patched, tray=tray,
                                   carrying=carrying, position=position, direction=direction, ghost=ghost),
                     tone=tone if item.person is not None and view != TRAY else 0, baby_tone=baby, problems=problems)


def plan_for(person: pp.Person | None, view: str, *, frame: int = DEFAULT_FRAME, turn: int = DEFAULT_TURN,
             big_turn: int = 1, facing_you: bool = True, shadow: bool = True, patched: bool = False,
             tray: pp.TrayOutfit | None = None, carrying: str | None = None, position: int | None = None,
             direction: int | None = None, ghost: bool = False) -> list:
    """The layers of one picture. `carrying` is a carried item's key (pp.carried_items), `position` the body
    position (None: the one the game waits in for `frame`; a position picked sets the frame and direction, as
    CVillager::StartWaiting does), `direction` the way the family member faces (None: as the frame faces) and
    `ghost` the ghost the game draws when one dies; they matter only in the house."""
    if view == TRAY:
        return pp.tray_outfit_plan(tray.sex, tray.picture)
    if view == HOUSE:
        if position is None:
            where = pp.default_position(frame)
        else:
            where = int(position)
            frame, direction, _own = pp.waiting_frame(where, frame, direction)
        return pp.house_plan(person, frame, turn, shadow=shadow, patched=patched,
                             carried=pp.carried_item(carrying), position=where, direction=direction, ghost=ghost)
    if view == DETAILS:
        return pp.details_plan(person, big_turn, patched=patched)
    if view == EVENT:
        return pp.event_plan(person, facing_you=facing_you, patched=patched)
    if view == MAIN:
        return pp.event_plan(person, facing_you=True, scale=pp.MAIN_SCREEN_SCALE, patched=patched)
    if view == TREE_CHILD:
        return pp.tree_plan(person, scale=pp.TREE_CHILD_SCALE)
    if view == TREE:
        return pp.tree_plan(person)
    raise pi.PictureError(f"The game draws no one as {view!r}.")


# ------------------------------------------------------------------ Make your own


@dataclass(frozen=True)
class Choice:
    key: object
    label: str
    patcher: bool = False


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    options: tuple
    default: object = None


def custom_fields(patched: bool) -> list[Field]:
    """What Make your own offers: the game's every head, outfit and age, in every way it draws people; the
    patcher's expansion outfits only when the game folder has them."""
    bodies = [Choice(b, f"Outfit {b:02d}: {pp.tier(b)}") for b in range(pp.ROWS)]
    if patched:
        bodies += [Choice(b, f"Outfit {b:02d}: Holiday outfit {b - 49}", patcher=True) for b in pp.EXPANSION_BODIES]
    return [
        Field("sex", "Sex", (Choice(pp.FEMALE, "Female"), Choice(pp.MALE, "Male")), pp.FEMALE),
        Field("age", "Age", tuple(Choice(y * pp.YEAR, f"{y} year{'' if y == 1 else 's'} ({pp.stage(y * pp.YEAR)})")
                                  for y in AGES), 25 * pp.YEAR),
        Field("head", "Head and hairstyle", tuple(Choice(h, f"Head {h:02d}") for h in range(pp.ROWS)), 0),
        Field("body", "Outfit", tuple(bodies), 0),
        Field("view", "Drawn as", tuple(Choice(v, VIEW_NAMES[v]) for v in ALL_VIEWS), HOUSE),
        Field("frame", "Body frame (in the house)", tuple(Choice(f, pp.FRAME_NAMES[f]) for f in range(56)),
              DEFAULT_FRAME),
        Field("turn", "Head turn (in the house)", tuple(Choice(t, pp.HEAD_NAMES[t]) for t in range(12)),
              DEFAULT_TURN),
        Field("big_turn", "Head turn (Details screen)", tuple(Choice(t, pp.HEAD_NAMES[12 + t]) for t in range(3)), 1),
        Field("facing", "Head (event screen)", (Choice(True, "Facing you"), Choice(False, "Turned")), True),
        Field("babies", "Babies on the way (in the house)",
              tuple(Choice(n, "None" if n == 0 else str(n)) for n in range(4)), 0),
        Field("carrying", "Carrying (in the house)", carrying_choices(), None),
        Field("position", "Body position (in the house)", position_choices(), None),
        Field("direction", "Direction (in the house)", direction_choices(), None),
        Field("shadow", "Shadow (in the house)", (Choice(True, "Shown"), Choice(False, "Not shown")), True),
        Field("ghost", "Ghost (in the house)", GHOST_CHOICES, False),
        Field("skin", "Skin tone", tone_choices(), 0),
        Field("baby_skin", "Baby's skin tone (in the house)", baby_tone_choices(), SAME_TONE),
    ]


GHOST_CHOICES = (Choice(False, "Alive"), Choice(True, "Ghost (as the game draws one when they die)"))


def direction_choices() -> tuple:
    """"As the body frame faces", then the eight directions (CVillager+1BB90)."""
    return (Choice(None, "As the body frame faces"),) + tuple(Choice(d, pp.direction_name(d))
                                                               for d in range(pp.DIRECTIONS))


def tone_choices(saved: bool = False) -> tuple:
    """Default/Base Game and the ten tones of the patcher's Skin Tones, offered whether or not the patch is on; From my
    save first the tone the Skin Tones file keeps."""
    out = (Choice(0, skin.GAME_OWN_LABEL),) + tuple(Choice(n, skin.tone_name(n), patcher=True)
                                                    for n in range(1, skin.TONE_COUNT + 1))
    return ((Choice(SAVED_TONE, "As the Skin Tones file has it"),) if saved else ()) + out


def baby_tone_choices(saved: bool = False) -> tuple:
    """The babies an expecting mother holds: as the game draws them (From my save: the tone the Skin Tones file
    keeps for them, else the game's own art), or the same as hers (Make your own), or any tone."""
    first = Choice(SAVED_TONE, "As the game draws them") if saved else Choice(SAME_TONE, "Same as the skin tone")
    return (first,) + tone_choices()


def carrying_choices() -> tuple:
    """Nothing, then every carried-item picture the game has, in sheet order, each named with its group; the ones
    the game never puts in a family member's hands say so."""
    return (Choice(None, "Nothing"),) + tuple(Choice(item.key, f"{item.group}: {item.label}")
                                              for item in pp.carried_items())


def position_choices() -> tuple:
    """"As the game waits in this frame", then body positions 0-23 with the frame each waits in and how much lower
    a carried item goes."""
    out = [Choice(None, "As the game waits in this frame")]
    for position, (frame, _direction) in enumerate(pp.body_positions()):
        where = pp.FRAME_NAMES[frame] if 0 <= frame < len(pp.FRAME_NAMES) else "no frame of its own"
        if 0 <= frame < 8:
            where = f"walking frame {frame + 1}, any direction"
        drop = pp.carry_drop(position)
        out.append(Choice(position, f"Position {position}: {where}" + (f"; item {drop} lower" if drop else "")))
    return tuple(out)


def spec_tones(spec: dict) -> tuple[int, int]:
    """(the person's tone, the held babies') of a Make your own choice, 0 for the game's own art."""
    tone = int(spec.get("skin", 0) or 0)
    baby = spec.get("baby_skin", SAME_TONE)
    return tone, tone if baby in (SAME_TONE, None) else int(baby or 0)


def person_from_spec(spec: dict) -> pp.Person:
    sex = pp.FEMALE if spec.get("sex", pp.FEMALE) else pp.MALE
    return pp.Person(sex=sex, head=int(spec.get("head", 0)), body=int(spec.get("body", 0)),
                     age=int(spec.get("age", 25 * pp.YEAR)), babies=int(spec.get("babies", 0) or 0))


def render_custom(art: pp.GameArt, spec: dict, patched: bool | None = None, problems: list | None = None) -> pi.Image:
    person = person_from_spec(spec)
    view = spec.get("view", HOUSE)
    tray = pp.TrayOutfit(0, person.sex, person.body, False) if view == TRAY else None
    tone, baby = spec_tones(spec)
    return pp.render(art, plan_for(person, view, frame=int(spec.get("frame", DEFAULT_FRAME)),
                                   turn=int(spec.get("turn", DEFAULT_TURN)), big_turn=int(spec.get("big_turn", 1)),
                                   facing_you=bool(spec.get("facing", True)), shadow=bool(spec.get("shadow", True)),
                                   patched=art.patched if patched is None else patched, tray=tray,
                                   carrying=spec.get("carrying"), position=spec.get("position"),
                                   direction=spec.get("direction"), ghost=bool(spec.get("ghost", False))),
                     tone=0 if view == TRAY else tone, baby_tone=baby, problems=problems)


def custom_name(spec: dict) -> str:
    person = person_from_spec(spec)
    view = VIEW_NAMES.get(spec.get("view", HOUSE), "")
    if spec.get("view", HOUSE) == TRAY:
        return f"{pp.SEXES[person.sex]} Outfit {person.body:02d} - {view}"
    item = pp.carried_item(spec.get("carrying")) if spec.get("view", HOUSE) == HOUSE else None
    holding = f", carrying {item.name}" if item is not None else ""
    ghost = ", ghost" if spec.get("view", HOUSE) == HOUSE and spec.get("ghost") else ""
    tone, _baby = spec_tones(spec)
    toned = f", {skin.tone_name(tone)}" if tone and spec.get("view", HOUSE) != TRAY else ""
    return (f"{pp.SEXES[person.sex]}, {person.age // pp.YEAR} years, head {person.head:02d}, outfit "
            f"{person.body:02d}{holding}{ghost}{toned} - {view}")


# ------------------------------------------------------------------ export choices


# Everything: which pictures the list shows (the same choices as the Virtual Families 1 patcher).
EVERYTHING_TAB = "Everything"           # the tab, as the Virtual Villagers patcher's (vv_picture_studio_everything.py)
ALL_CATEGORIES = "Every category"
SHOW_CHOICES = ("Every picture", "Only pictures the game shows", "Only unused pictures",
                "Only pictures not checked against the game", "Only the patcher's own pictures")
CATEGORY_RANK = {c: k for k, c in enumerate(gp.CATEGORY_ORDER)}


def shown(arts: list, show: str) -> list:
    """The pictures the Show choice keeps."""
    if show == SHOW_CHOICES[1]:
        return [a for a in arts if a.used and not a.patcher]
    if show == SHOW_CHOICES[2]:
        return [a for a in arts if not a.used]
    if show == SHOW_CHOICES[3]:
        return [a for a in arts if not a.checked]
    if show == SHOW_CHOICES[4]:
        return [a for a in arts if a.patcher]
    return list(arts)


def quick_shrink(image: pi.Image, side: int) -> pi.Image:
    """Every k-th pixel of every k-th row, k the smallest whole step that fits `side` (the preview only; the
    saved PNGs are never shrunk this way)."""
    k = -(-max(image.width, image.height) // side)
    w, h = -(-image.width // k), -(-image.height // k)
    out = pi.Image(w, h)
    stride = image.width * 4
    for y in range(h):
        row = image.data[y * k * stride:(y * k + 1) * stride]
        line = bytearray(w * 4)
        for c in range(4):
            line[c::4] = row[c::4 * k][:w]
        out.data[y * w * 4:(y + 1) * w * 4] = line
    return out


def art_folder(target: Path, art) -> Path:
    """Where Save all puts a picture: a folder for each part of its category."""
    folder = Path(target)
    for part in art.category.split("/"):
        folder = folder / pi.safe_file_name(part)
    return folder


def save_arts(files, arts, target: Path, options: dict, progress=None) -> tuple[int, list[str], int]:
    """Every picture in `arts` drawn and saved as a PNG under `target` (a folder per category); returns (saved,
    the ones not saved with why, how many were blank). `progress(done, total)` returning False stops it."""
    saved, failed, blank = 0, [], 0
    total = len(arts)
    saver = Saver(options)
    last_sheet = None
    for k, art in enumerate(arts):
        if progress is not None and not progress(k, total):
            break
        if not art.layers:
            failed.append(f"{art.category}/{art.title}: the game folder has no such picture")
            continue
        sheets = {getattr(layer, "file", None) for layer in art.layers}
        if last_sheet is not None and not (sheets & last_sheet):
            files.forget()                         # the big sheets are let go once their cells are saved
        last_sheet = sheets
        try:
            with upscaled.drawing(bool(options.get("upscaled_art"))):
                image = gp.draw(files, art)
            if image.bbox() is None:
                blank += 1
            folder = art_folder(target, art)
            folder.mkdir(parents=True, exist_ok=True)
            saver.add(image, pi.unique_path(folder, pi.safe_file_name(art.title)), f"{art.category}/{art.title}")
            saved += 1
        except (OSError, pi.PictureError, ValueError, KeyError) as exc:
            failed.append(f"{art.category}/{art.title}: {exc}")
    late = saver.finish()
    saved -= len(late)
    failed += late
    if progress is not None:
        progress(total, total)
    return saved, failed, blank


def export_options(size: str, width: str = "", height: str = "", margin: bool = True) -> dict:
    """The options for vf2_picture_image.export from the window's choices: "1x" / "2x" / "4x", or "custom" with
    a width and/or height in pixels."""
    options: dict = {"margin": pi.MARGIN if margin else 0}
    if size == "custom":
        def number(text: str) -> int:
            text = str(text or "").strip()
            if not text:
                return 0
            if not text.isdigit() or int(text) <= 0:
                raise pi.PictureError("A width or height is a whole number of pixels, 1 or more.")
            return int(text)
        options["size"] = (number(width), number(height))
    elif size in WAIFU2X_SIZES:
        options["waifu2x"] = WAIFU2X_SIZES[size]
    elif size == UPSCALED_ART_SIZE:
        options["upscaled_art"] = True             # drawn 4x (the margin too)
        options["margin"] *= upscaled.kit_studio.UPSCALE
    else:
        options["scale"] = dict(pi.SIZES).get(size, 1)
    return options


class Saver:
    """Saves the pictures of a "Save all": at once, or with waifu2x all together at the end (one waifu2x start-up
    for the lot; it takes about 20 seconds). The Fish and Plant Tycoon Fix Patcher's Picture Studio's way."""

    def __init__(self, options: dict) -> None:
        self.options = dict(options)
        self.options.pop("upscaled_art", None)          # already drawn 4x
        self.factor = self.options.pop("waifu2x", 0)
        self.queue: list[tuple[pi.Image, Path, str]] = []

    def add(self, image: pi.Image, path: Path, label: str) -> None:
        if not self.factor:
            pi.save_png(image, path, **self.options)
            return
        taken = {q[1] for q in self.queue}
        n, stem = 2, path.stem
        while path in taken:                            # not written yet, so unique_path cannot see it
            path = path.with_name(f"{stem} ({n}){path.suffix}")
            n += 1
        margin = max(0, int(self.options.get("margin", pi.MARGIN)))
        self.queue.append((image.cropped(margin) if self.options.get("crop", True) else image.copy(), path, label))

    def finish(self) -> list[str]:
        """Writes the queued pictures; the ones that failed, as "label: reason"."""
        if not self.queue:
            return []
        from picture_kit import waifu2x as kit_waifu2x
        try:
            big = kit_waifu2x.upscale_many({str(i): q[0] for i, q in enumerate(self.queue)}, self.factor)
        except pi.PictureError as exc:
            return [f"{label}: {exc}" for _, _, label in self.queue]
        failed = []
        for i, (_, path, label) in enumerate(self.queue):
            try:
                pi.save_png(big[str(i)], path, margin=0, crop=False)
            except (OSError, pi.PictureError) as exc:
                failed.append(f"{label}: {exc}")
        return failed


# ------------------------------------------------------------------ where the pictures are read from
# The Virtual Villagers patcher's way (vv_picture_image.py picture_source and build_cache, :903-1142, and its
# Everything tab's, vv_pictures_assets.py:509-830): the pictures are copied once from the game folder (only read)
# into "Picture Studio Pictures" beside the patcher, and read from there. The art source stays one object,
# pp.GameArt(folder, look), with `folder` the copy: an HD source can be one more folder later, never a second
# renderer.

NOT_A_GAME_FOLDER = ("{folder} is not a Virtual Families 2 game folder: its Images folder does not have every "
                     "picture the game draws family members with.")
NONE_FOUND = ("The pictures come from your own copy of Virtual Families 2, and none was found yet: click \"Find "
              "game...\" and pick its game folder (the one with the Images folder).")
NOT_COPIED = "The pictures could not be copied: {why} They are read from the game folder while this window is open."
EVERYTHING_KIND = " (Everything)"
# The two files beside the exe the Everything tab draws (vf2_art_house.LSMAP, vf2_art_sheets: icon.bmp).
EVERYTHING_ROOT_FILES = ("Assets/lsmap.dat", "icon.bmp")


@dataclass(frozen=True)
class Source:
    """Where the pictures are read from: `folder` is the copy in Picture Studio Pictures (made from `copied_from`),
    or the game folder itself when no copy could be made (`problem` says why), or None."""
    folder: Path | None
    copied_from: str = ""
    problem: str = ""


def is_game_folder(folder) -> bool:
    """A Virtual Families 2 game folder: its Images has every picture the game draws family members with."""
    return folder is not None and pp.GameArt(folder).present()


def _files_under(folder: Path, sub: str) -> list[str]:
    """Every file under folder/sub, as paths relative to `folder` with "/" (only read)."""
    root = Path(folder).joinpath(*sub.split("/"))
    out = []
    if root.is_dir():
        for dirpath, _dirs, names in lp.walk(root):                # never into a link (a junction loops)
            for name in names:
                out.append((Path(dirpath) / name).relative_to(folder).as_posix())
    return sorted(out, key=str.casefold)


def people_required() -> list[str]:
    return [f"Images/{name}" for name in pp.required_files()]


def people_files(folder: Path) -> list[str]:
    """What the people tabs and the Text tab read from a game folder, beyond people_required(): the game's four
    font pictures, the patcher's expansion outfit frames, and My pictures' record with the originals it keeps (for
    "Stock game")."""
    import vf2_game_text as T
    import vf2_my_pictures as mine
    names = people_required() + [f"Images/{name}.png" for name in T.FONT_NAMES]
    names += _files_under(folder, "Images/VillagerBodies") + _files_under(folder, "Images/VillagerDetailBodies")
    names.append(mine.RECORD)
    names += [f"{mine.ORIGINALS}/{name}" for name in list(names)]
    return names


def everything_files(folder: Path) -> list[str]:
    """What the Everything tab reads from a game folder: every file of its Images, and the two beside the exe."""
    return _files_under(folder, "Images") + list(EVERYTHING_ROOT_FILES)


def people_copy() -> Path:
    return pi.cache_root() / pi.GAME_TITLE


def everything_copy() -> Path:
    return pi.cache_root() / pi.EVERYTHING / pi.GAME_TITLE


def picture_source(game_folder: Path | None, rebuild: bool = False, everything: bool = False) -> Source:
    """The pictures (VV's picture_source): the copy, when it is whole and was made from this game folder (or no
    game folder is given, or it is not one); else copied now from the game folder; else read from the game folder
    itself, with why. `rebuild`: copied again (Find game..., and after My pictures wrote into the folder).
    `everything`: the Everything tab's copy (every file of Images)."""
    target, kind = (everything_copy(), EVERYTHING_KIND) if everything else (people_copy(), "")
    required = people_required()
    existing = pi.PictureCopy(target, required, kind)
    if is_game_folder(game_folder):
        if existing.ok and not rebuild and pi.same_folder(existing.built_from, game_folder):
            return Source(target, existing.built_from)
        names = everything_files(game_folder) if everything else people_files(game_folder)
        built, why = pi.build_copy(game_folder, names, target, required, kind)
        if built:
            return Source(target, str(game_folder))
        return Source(game_folder, "", NOT_COPIED.format(why=why))
    if existing.ok:
        return Source(target, existing.built_from)
    return Source(game_folder)


# ------------------------------------------------------------------ the window


def open_picture_maker(app, folders: list[Path], game_folder: str = "") -> "PictureMaker":
    """Open (or raise) Picture Studio beside the patcher window `app` (a VF2PatcherGUI). It does not hold the patcher:
    the patcher stays usable while it is open, as the Virtual Villagers patcher's Picture Studio (owner,
    2026-12-11)."""
    existing = getattr(app, "_picture_maker", None)
    if existing is not None:
        with contextlib.suppress(tk.TclError):
            if existing.window.winfo_exists():
                existing.window.deiconify()
                existing.window.lift()
                existing.text_tab.follow_patcher(app)
                return existing
    maker = PictureMaker(getattr(app, "root", app), folders, game_folder)
    maker.text_tab.follow_patcher(app)            # the Text tab's name limit: the patcher's Unicode rows
    app._picture_maker = maker
    return maker


class PictureMaker:
    def __init__(self, master: tk.Misc, folders: list[Path], game_folder: str = "") -> None:
        self.folders = list(folders)
        self.window = tk.Toplevel(master)
        self.window.title(TITLE)
        with contextlib.suppress(tk.TclError):
            self.window.transient(master)
        screen_w, screen_h = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        width, height = min(WIDTH, screen_w - 60), min(HEIGHT, screen_h - 110)
        self.window.geometry(f"{width}x{height}")
        self.window.minsize(min(MIN_WIDTH, width), min(MIN_HEIGHT, height))
        self.window.resizable(True, True)
        self.window.bind("<Escape>", lambda _e: self.close())
        self.folder_var = tk.StringVar(master=self.window)
        self.slot_var = tk.StringVar(master=self.window)
        self.game_var = tk.StringVar(master=self.window, value=game_folder)
        self.status_var = tk.StringVar(master=self.window)
        self.size_var = tk.StringVar(master=self.window, value="1x")
        self.width_var = tk.StringVar(master=self.window)
        self.height_var = tk.StringVar(master=self.window)
        self.margin_var = tk.BooleanVar(master=self.window, value=True)
        self.patched_var = tk.BooleanVar(master=self.window, value=True)
        self.art = pp.GameArt(None)
        self.game_folder: Path | None = None          # the game folder chosen (only read, but by My pictures)
        self.source = Source(None)                    # where the people's pictures are read from
        self.everything = Source(None)                # where the Everything tab's are
        self.copy_failed: dict[str, str] = {}         # game folder -> why its pictures could not be copied
        self.everything_failed: dict[str, str] = {}
        self.everything_rebuild = False               # Find game...: the Everything tab copies again when shown
        self.items: list[SavedItem] = []
        self.item_nodes: dict[str, SavedItem] = {}
        self.group_nodes: dict[str, str] = {}
        self.slots: list[int] = []
        self.shown: dict[str, pi.Image] = {}
        self.custom_boxes: dict[str, dict] = {}
        self.carrying_options = carrying_choices()
        self.position_options = position_choices()
        self.direction_options = direction_choices()
        self.saved_tone_options = tone_choices(saved=True)
        self.saved_baby_options = baby_tone_choices(saved=True)
        self.problems: list[str] = []
        self.quiet = False                            # tests: messages are kept, not shown
        self.last_message = ""
        self.asked: list[str] = []                    # tests: the Yes/No questions asked while quiet
        self.answer = True                            # tests: the reply to them
        self._build()
        self.game_var.trace_add("write", lambda *_a: self._game_changed())
        self._load_folders()
        self._game_changed()
        # Wider where the controls need it: at a larger Windows display scaling the Options row's last controls
        # (px, Small clear margin) were left off its right end.
        fit_window(self.window, width, height, self.page)

    # ---- layout
    def _build(self) -> None:
        # A page at least as big as its controls need: a window smaller than that (a small screen, a larger Windows
        # display scaling) scrolls to the rest instead of cutting a control off.
        outer = self.page = window_page(self.window, padding=12)
        top = ttk.Frame(outer)
        top.pack(fill="x")
        ttk.Label(top, text="Save folder:").pack(side="left")
        self.folder_box = ttk.Combobox(top, textvariable=self.folder_var, state="readonly", width=34)
        self.folder_box.pack(side="left", padx=(4, 12))
        self.folder_box.bind("<<ComboboxSelected>>", lambda _e: self._load_slots())
        ttk.Button(top, text="Other...", command=self.browse_saves).pack(side="left", padx=(0, 12))
        ttk.Label(top, text="Family:").pack(side="left")
        self.slot_box = ttk.Combobox(top, textvariable=self.slot_var, state="readonly", width=34)
        self.slot_box.pack(side="left", padx=(4, 12))
        self.slot_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_save_list())
        ttk.Button(top, text="?", width=2, command=self.show_help).pack(side="right")
        # One row, as the Virtual Villagers patcher's top row (vv_picture_studio.py:258-273): the save, then the
        # game folder with "Find game..." (VF2 keeps the folder's own box, and "Other..." for a save folder).
        ttk.Label(top, text="Game folder:").pack(side="left")
        ttk.Entry(top, textvariable=self.game_var, width=24).pack(side="left", padx=(4, 6), fill="x", expand=True)
        self.find_button = ttk.Button(top, text="Find game...", command=self.find_game)
        self.find_button.pack(side="left", padx=(0, 8))
        self.status = ttk.Label(outer, textvariable=self.status_var, foreground="#245a9a", wraplength=600,
                                justify="left")
        self.status.pack(anchor="w", pady=(6, 0))
        outer.bind("<Configure>", lambda e: self.status.configure(wraplength=max(300, e.width - 30)))

        options = ttk.LabelFrame(outer, text="Options", padding=(10, 4))
        options.pack(fill="x", pady=(6, 0))
        self.patched_check = ttk.Checkbutton(options, text="Patched look", variable=self.patched_var,
                                             command=self._refresh_pictures)
        self.patched_check.pack(side="left", padx=(0, 18))
        ttk.Label(options, text="Pictures:").pack(side="left")
        self.look_box = ttk.Combobox(options, values=[label for _k, label in pp.LOOKS], state="readonly", width=28)
        self.look_box.current(0)
        self.look_box.pack(side="left", padx=(4, 18))
        self.look_box.bind("<<ComboboxSelected>>", lambda _e: self._game_changed())
        # The PNG sizes in their own box, as the Virtual Villagers patcher's "PNG pictures" (vv_picture_studio.py:
        # 276-285), with the waifu2x and Upscaled Art sizes when they are offered.
        sizes = ttk.LabelFrame(outer, text="PNG pictures", padding=(10, 4))
        sizes.pack(fill="x", pady=(6, 0))
        ttk.Label(sizes, text="Size:").pack(side="left")
        choices = [("Game size", "1x"), ("2x", "2x"), ("4x", "4x")]
        if OFFER_UPSCALING and upscaled.available():     # only while the patcher has the bundled 4x art
            choices.append((upscaled.SIZE_LABEL, UPSCALED_ART_SIZE))
        if OFFER_UPSCALING:
            choices += [("waifu2x 2x", "w2x2"), ("waifu2x 4x", "w2x4")]
        choices.append(("Custom:", "custom"))
        self.size_radios = {}
        for label, value in choices:
            self.size_radios[value] = ttk.Radiobutton(sizes, text=label, value=value, variable=self.size_var)
            self.size_radios[value].pack(side="left", padx=(4, 0))
        ttk.Entry(sizes, textvariable=self.width_var, width=6).pack(side="left", padx=(2, 0))
        ttk.Label(sizes, text="x").pack(side="left", padx=2)
        ttk.Entry(sizes, textvariable=self.height_var, width=6).pack(side="left")
        ttk.Label(sizes, text="px").pack(side="left", padx=(2, 12))
        ttk.Checkbutton(sizes, text="Small clear margin", variable=self.margin_var).pack(side="left")

        bottom = ttk.Frame(outer)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(bottom, text="Close", command=self.close).pack(side="right")
        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="both", expand=True, pady=(8, 0))
        self._build_save_tab()
        self._build_custom_tab()
        import vf2_text_tool                       # "Text", between Make your own and Everything (as VV's)
        vf2_text_tool.add_tab(self, self.notebook)
        self._build_all_tab()
        import vf2_my_pictures_tab
        vf2_my_pictures_tab.add_tab(self)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._tab_changed())
        self.my_pictures.watch_tabs()

    def _scrolled(self, parent) -> ttk.Frame:
        """A frame with scroll bars both ways, for a pane that may not fit a small window."""
        holder = ttk.Frame(parent)
        canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0,
                           background=ttk.Style(self.window).lookup("TFrame", "background") or "#f0f0f0")
        ybar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=canvas.yview)
        xbar = scroll_both.AlwaysScrollbar(holder, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas, padding=(10, 0))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all"),
                                                               width=inner.winfo_reqwidth()))
        holder.inner = inner
        return holder

    def _preview_pane(self, parent) -> dict:
        canvas = tk.Canvas(parent, width=PREVIEW, height=PREVIEW, highlightthickness=1,
                           highlightbackground="#c0c0c0",
                           background=ttk.Style(self.window).lookup("TFrame", "background") or "#f0f0f0")
        canvas.pack(anchor="n")
        info = ttk.Label(parent, text="", wraplength=PREVIEW, justify="left")
        info.pack(anchor="w", pady=(6, 0))
        return {"canvas": canvas, "info": info}

    def _build_save_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="From my save")
        right = self._scrolled(tab)
        right.pack(side="right", fill="y")             # first, so the list gives way when the window is small
        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        self.save_tree = ttk.Treeview(left, columns=("what",), show="tree headings", selectmode="browse")
        self.save_tree.heading("#0", text="In the save")
        self.save_tree.heading("what", text="In the game")
        self.save_tree.column("#0", width=260)
        self.save_tree.column("what", width=150, stretch=False)
        yscroll = scroll_both.AlwaysScrollbar(left, orient="vertical", command=self.save_tree.yview)
        xscroll = scroll_both.AlwaysScrollbar(left, orient="horizontal", command=self.save_tree.xview)
        self.save_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")
        self.save_tree.pack(side="left", fill="both", expand=True)
        pane = right.inner
        self.save_preview = self._preview_pane(pane)
        ways = ttk.Frame(pane, padding=(0, 6))
        ways.pack(fill="x")
        self.save_controls = {}
        rows = (("view", "Drawn as:", []),
                ("frame", "Body frame:", [pp.FRAME_NAMES[f] for f in range(56)]),
                ("turn", "Head turn:", pp.HEAD_NAMES[:12]),
                ("big_turn", "Big head turn:", pp.HEAD_NAMES[12:]),
                ("facing", "Event head:", ["Facing you", "Turned"]),
                ("shadow", "Shadow:", ["Shown", "Not shown"]),
                ("carrying", "Carrying:", [c.label for c in self.carrying_options]),
                ("position", "Body position:", [c.label for c in self.position_options]),
                ("direction", "Direction:", [c.label for c in self.direction_options]),
                ("ghost", "Ghost:", [c.label for c in GHOST_CHOICES]),
                ("skin", "Skin tone:", [c.label for c in self.saved_tone_options]),
                ("baby_skin", "Baby's skin tone:", [c.label for c in self.saved_baby_options]))
        for row, (key, label, values) in enumerate(rows):
            ttk.Label(ways, text=label).grid(row=row, column=0, sticky="w", pady=2)
            box = ttk.Combobox(ways, state="readonly",
                               width=44 if key in ("carrying", "position", "direction") else 30,
                               values=values)
            box.grid(row=row, column=1, sticky="w", padx=(4, 0), pady=2)
            box.bind("<<ComboboxSelected>>", lambda _e: self._show_saved())
            self.save_controls[key] = box
        self.save_controls["frame"].current(DEFAULT_FRAME)
        self.save_controls["turn"].current(DEFAULT_TURN)
        self.save_controls["big_turn"].current(1)
        self.save_controls["facing"].current(0)
        self.save_controls["shadow"].current(0)
        self.save_controls["carrying"].current(0)
        self.save_controls["position"].current(0)
        for key in ("direction", "ghost", "skin", "baby_skin"):
            self.save_controls[key].current(0)
        ttk.Label(ways, text="Everyone can be drawn every way the game draws people, whether they are at home, "
                             "left home or died. A save does not keep what anyone is carrying, their pose or a "
                             "ghost: pick them here. The game draws carried items only in the house. Skin tone "
                             "starts at the one the Skin Tones file keeps for them.", wraplength=320, justify="left", foreground="#555555").grid(
            row=len(rows), column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.save_names = {key: label for key, label, _values in rows}
        self.save_grayed = ttk.Label(ways, text="", wraplength=320, justify="left", foreground="#555555")
        self.save_grayed.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        # The three in one row, as the Virtual Villagers patcher's "Save PNG...", "Save all in this group..." and
        # "Save the whole village..." (vv_picture_studio.py:510-513).
        buttons = ttk.Frame(pane, padding=(0, 6))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Save PNG...", command=lambda: self.save_png("save")).pack(side="left")
        ttk.Button(buttons, text="Save all in this group...", command=self.save_all).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Save the whole family...", command=self.save_family).pack(side="left", padx=(6, 0))
        self.save_tree.bind("<<TreeviewSelect>>", lambda _e: self._picked_saved())

    def _build_custom_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="Make your own")
        right = ttk.Frame(tab, padding=(10, 0))
        right.pack(side="right", fill="y")             # first, so the choices give way when the window is small
        holder = self._scrolled(tab)
        holder.pack(side="left", fill="both", expand=True)
        self.custom_frame = holder.inner
        self.custom_preview = self._preview_pane(right)
        ttk.Button(right, text="Save PNG...", command=lambda: self.save_png("custom")).pack(anchor="w", pady=(6, 0))
        self._fill_custom()

    # ---- Everything
    def _build_all_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text=EVERYTHING_TAB)
        self.all_tab = tab
        self.catalogue: gp.Catalogue | None = None
        self.catalogue_files: gp.GameFiles | None = None
        self.catalogue_folder = None
        self.all_nodes: dict = {}
        self.all_groups: dict[str, str] = {}           # tree node -> category path
        self.all_pending: dict[str, list] = {}         # a group node's pictures not yet put in the tree
        self.search_var = tk.StringVar(master=self.window)
        self.show_var = tk.StringVar(master=self.window, value=SHOW_CHOICES[0])
        self.whole_var = tk.BooleanVar(master=self.window, value=False)
        self.all_count_var = tk.StringVar(master=self.window)
        self.category_var = tk.StringVar(master=self.window, value=ALL_CATEGORIES)
        self.cancel_saving = False
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Label(top, text="Find:").pack(side="left")
        search = ttk.Entry(top, textvariable=self.search_var, width=34)
        search.pack(side="left", padx=(4, 8))
        search.bind("<Return>", lambda _e: self._fill_all())
        ttk.Button(top, text="Find", command=self._fill_all).pack(side="left")
        ttk.Label(top, text="Show:").pack(side="left", padx=(12, 4))
        show = ttk.Combobox(top, textvariable=self.show_var, values=SHOW_CHOICES, state="readonly", width=34)
        show.pack(side="left")
        show.bind("<<ComboboxSelected>>", lambda _e: self._fill_all())
        ttk.Label(top, textvariable=self.all_count_var, foreground="#555555").pack(side="left", padx=(12, 0))
        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True, pady=(6, 0))
        right = self._scrolled(body)
        right.pack(side="right", fill="y")             # first, so the list gives way when the window is small
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        # As the Virtual Villagers patcher's Everything list (vv_picture_studio_everything.py:58-67): the count of
        # pictures beside each line, and a horizontal scroll bar for the long names.
        self.all_tree = ttk.Treeview(left, columns=("count",), show="tree headings", selectmode="browse", height=18)
        self.all_tree.heading("#0", text="What the game draws")
        self.all_tree.heading("count", text="Pictures")
        self.all_tree.column("#0", width=470)
        self.all_tree.column("count", width=70, stretch=False, anchor="e")
        scroll = scroll_both.AlwaysScrollbar(left, orient="vertical", command=self.all_tree.yview)
        self.all_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.all_tree.pack(side="left", fill="both", expand=True)
        self.all_hbar = horizontal_bar(self.all_tree)
        self.all_tree.bind("<<TreeviewOpen>>", lambda _e: self._open_group(self.all_tree.focus()))
        self.all_tree.bind("<<TreeviewSelect>>", lambda _e: self._show_all())
        pane = right.inner
        self.all_preview = self._preview_pane(pane)
        buttons = ttk.Frame(pane, padding=(0, 6))
        buttons.pack(fill="x")
        ttk.Checkbutton(buttons, text="Keep the picture's whole size (do not cut to the drawn pixels)",
                        variable=self.whole_var).pack(anchor="w")
        # The Virtual Villagers patcher's two rows (vv_picture_studio_everything.py:79-87), then VF2's own.
        row = ttk.Frame(buttons)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Save PNG...", command=lambda: self.save_png("all")).pack(side="left")
        ttk.Button(row, text="Save all of this...", command=self.save_this).pack(side="left", padx=(6, 0))
        many = ttk.Frame(buttons)
        many.pack(fill="x", pady=(6, 0))
        self.category_box = ttk.Combobox(many, textvariable=self.category_var, values=[ALL_CATEGORIES],
                                         state="readonly", width=26)
        self.category_box.pack(side="left")
        ttk.Button(many, text="Save all...", command=self.save_category).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Save all in this group...", command=lambda: self.save_every(group=True)).pack(
            anchor="w", pady=(6, 0))
        ttk.Button(buttons, text="Save all shown...", command=lambda: self.save_every(group=False)).pack(
            anchor="w", pady=(6, 0))
        self.all_progress = ttk.Label(buttons, text="", wraplength=PREVIEW, justify="left")
        self.all_progress.pack(anchor="w", pady=(6, 0))
        self.cancel_button = ttk.Button(buttons, text="Stop saving", command=self._stop_saving, state="disabled")
        self.cancel_button.pack(anchor="w", pady=(4, 0))

    def _tab_changed(self) -> None:
        with contextlib.suppress(tk.TclError):
            shown = self.notebook.index(self.notebook.select())
            if shown == self.notebook.index(self.all_tab):
                self._all_tab_shown()
            elif shown == self.notebook.index(self.text_tab.frame):
                self.text_tab.shown()

    def _catalogue_stale(self) -> bool:
        return self.catalogue is None or self.everything_rebuild or self.catalogue_folder != self.game_folder

    def _all_tab_shown(self) -> None:
        if self._catalogue_stale():
            self.window.configure(cursor="watch")
            self.window.update_idletasks()
            try:
                self._make_catalogue()
            finally:
                self.window.configure(cursor="")
            self._fill_all()

    def _make_catalogue(self) -> None:
        """The Everything tab's pictures: its own copy in Picture Studio Pictures (every file of the game folder's
        Images, copied the first time, as the Virtual Villagers patcher's Everything tab copies them), else the game
        folder itself."""
        folder = self.game_folder
        failed = self.everything_failed.get(str(folder)) if folder is not None else None
        if failed is not None and not self.everything_rebuild and is_game_folder(folder):
            self.everything = Source(folder, "", failed)
        else:
            self.everything = picture_source(folder, rebuild=self.everything_rebuild, everything=True)
            if self.everything.problem and folder is not None:
                self.everything_failed[str(folder)] = self.everything.problem
        self.everything_rebuild = False
        self.catalogue_files = gp.GameFiles(self.everything.folder)
        self.catalogue = gp.catalogue(self.catalogue_files)
        self.catalogue_folder = folder

    def ensure_catalogue(self) -> gp.Catalogue:
        """The catalogue of the chosen game folder (the tests, and the tab when it is first shown)."""
        if self._catalogue_stale():
            self._make_catalogue()
            self._fill_all()
        return self.catalogue

    def shown_arts(self) -> list:
        if self.catalogue is None:
            return []
        return shown(self.catalogue.find(self.search_var.get()), self.show_var.get())

    def _fill_all(self) -> None:
        tree = self.all_tree
        tree.delete(*tree.get_children())
        self.all_nodes, self.all_groups, self.all_pending = {}, {}, {}
        self.shown.pop("all", None)
        cat = self.catalogue
        info = self.all_preview["info"]
        self.all_preview["canvas"].delete("all")
        if cat is None:
            return
        if cat.problems and not cat.arts:
            info.configure(text=" ".join(cat.problems), foreground="#a01010")
            self.all_count_var.set("")
            return
        categories = list(dict.fromkeys(a.category.split("/")[0] for a in cat.arts))
        categories.sort(key=lambda c: CATEGORY_RANK.get(c, 99))
        self.category_box.configure(values=[ALL_CATEGORIES] + categories,
                                    width=max(26, min(40, max(len(c) for c in categories) + 2)) if categories else 26)
        if self.category_var.get() not in categories:
            self.category_var.set(ALL_CATEGORIES)
        arts = self.shown_arts()
        self.all_count_var.set(f"{len(arts)} of {len(cat.arts)} pictures")
        groups: dict[str, list] = {}
        counts: dict[str, int] = {}                    # category path -> pictures under it (shown)
        for art in arts:
            groups.setdefault(art.category, []).append(art)
            parts = art.category.split("/")
            for n in range(1, len(parts) + 1):
                path = "/".join(parts[:n])
                counts[path] = counts.get(path, 0) + 1
        nodes: dict[str, str] = {}

        def node_for(path: str) -> str:
            if path in nodes:
                return nodes[path]
            parent_path, _, name = path.rpartition("/")
            parent = node_for(parent_path) if parent_path else ""
            node = tree.insert(parent, "end", text=name, values=(str(counts.get(path, 0)),), open=False)
            nodes[path] = node
            self.all_groups[node] = path
            return node

        for path in sorted(groups, key=lambda p: (CATEGORY_RANK.get(p.split("/")[0], 99), p.split("/")[1:])):
            node = node_for(path)
            self.all_pending[node] = groups[path]
            tree.insert(node, "end", text="...")          # opened on demand: the tree stays quick
        text = "Pick a picture to see it as the game draws it." if arts else "Nothing matches."
        if cat.problems:
            text += " Not listed: " + " ".join(cat.problems)
        if self.everything.problem:
            text += " " + self.everything.problem
        info.configure(text=text, foreground="")

    def _open_group(self, node: str) -> None:
        arts = self.all_pending.pop(node, None)
        if arts is None:
            return
        tree = self.all_tree
        for child in tree.get_children(node):
            if tree.item(child, "text") == "..." and child not in self.all_groups:
                tree.delete(child)
        for art in arts:
            item = tree.insert(node, "end", text=art.title, values=("1",))
            self.all_nodes[item] = art

    def open_all_groups(self) -> None:
        """Every group opened (the tests)."""
        for node in list(self.all_pending):
            self._open_group(node)

    def selected_art(self):
        selection = self.all_tree.selection()
        return self.all_nodes.get(selection[0]) if selection else None

    def select_art(self, key: str) -> None:
        """Show the picture with this key (the tests)."""
        self.open_all_groups()
        for node, art in self.all_nodes.items():
            if art.key == key:
                self.all_tree.selection_set(node)
                self._show_all()
                return
        raise KeyError(key)

    def _show_all(self) -> None:
        art = self.selected_art()
        if art is None:
            return
        text = f"{art.title}. {art.note()}"
        if not art.layers:
            self.shown.pop("all", None)
            self._show(self.all_preview, None, f"{text} The game folder has no such picture to draw.")
            return
        try:
            self.window.configure(cursor="watch")
            self.window.update_idletasks()
            image = gp.draw(self.catalogue_files, art)
        except (OSError, pi.PictureError, ValueError, KeyError) as exc:
            self.shown.pop("all", None)
            self._show(self.all_preview, None, f"{art.title}: this cannot be drawn ({exc}).")
            return
        finally:
            with contextlib.suppress(tk.TclError):
                self.window.configure(cursor="")
        self.shown["all"] = image
        if image.bbox() is None:
            text += " Every pixel of this picture is see-through (it is blank in the game's file)."
        self._show(self.all_preview, image, text)

    def _stop_saving(self) -> None:
        self.cancel_saving = True

    def save_this(self, folder: str | None = None) -> Path | None:
        """"Save all of this...", as the Virtual Villagers patcher's (vv_picture_studio_everything.py:212-217): every
        picture of the thing picked. A Virtual Villagers entry is one thing with all its pictures (a creature's
        frames, a button's states); here each line is one picture, so "this" is every picture of the picked one's own
        group (a button's states, a bar's fill levels), as it is in the game folder (Find and Show aside)."""
        art = self.selected_art()
        if art is None or self.catalogue is None:
            self._tell("info", "Pick something in the list first.")
            return None
        arts = [a for a in self.catalogue.arts if a.category == art.category]
        return self._save_arts_in(arts, folder, art.category.replace("/", " - "))

    def save_category(self, folder: str | None = None, category: str | None = None) -> Path | None:
        """"Save all...", as the Virtual Villagers patcher's (vv_picture_studio_everything.py:219-226): every picture
        of the category chosen beside it (or of every category), each category in its own folder, in a new folder
        "Virtual Families 2 - <category>" (or "- Everything")."""
        category = category or self.category_var.get() or ALL_CATEGORIES
        arts = [] if self.catalogue is None else [
            a for a in self.catalogue.arts if category == ALL_CATEGORIES or a.category.split("/")[0] == category]
        if not arts:
            self._tell("info", "There is nothing to save for this game yet.")
            return None
        name = "Virtual Families 2 - " + (EVERYTHING_TAB if category == ALL_CATEGORIES else category)
        return self._save_arts_in(arts, folder, name)

    def save_every(self, group: bool, folder: str | None = None) -> Path | None:
        """Save every picture shown (or, with `group`, every picture in the picked group) as PNGs in folders
        named after their categories."""
        if self.catalogue is None:
            self._tell("info", "Choose the game folder first: the pictures come from it.")
            return None
        arts = self.shown_arts()
        title = "Every picture"
        if group:
            selection = self.all_tree.selection()
            if not selection:
                self._tell("info", "Pick a group (or a picture in it) first.")
                return None
            node = selection[0]
            path = self.all_groups.get(node) or self.all_nodes[node].category
            arts = [a for a in arts if a.category == path or a.category.startswith(path + "/")]
            title = path.replace("/", " - ")
        if not arts:
            self._tell("info", "There is nothing to save.")
            return None
        return self._save_arts_in(arts, folder, f"Virtual Families 2 pictures - {title}")

    def _save_arts_in(self, arts, folder: str | None, name: str) -> Path | None:
        """`arts` saved in a new folder `name` (" (2)" when taken) in the folder picked, a folder for each
        category."""
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        options["crop"] = not self.whole_var.get()
        if folder is None:
            folder = filedialog.askdirectory(parent=self.window, title="Save the pictures in...")
        if not folder:
            return None
        try:
            target = self._new_folder(Path(folder), name)
        except OSError as exc:
            self._tell("warning", f"The folder could not be made: {exc}")
            return None
        self.cancel_saving = False
        saved, failed, blank = save_arts(self.catalogue_files, arts, target, options, self._saving_progress)
        text = f"{saved} picture(s) saved in {target}, in a folder for each category."
        if blank:
            text += f"\n{blank} blank picture(s) (every pixel see-through) were saved as they are."
        if self.cancel_saving:
            text += "\nStopped before the end."
        if failed:
            text += "\nNot saved:\n" + "\n".join(failed[:10])
        self.cancel_saving = False
        self.cancel_button.configure(state="disabled")
        self.all_progress.configure(text="")
        self._tell("info", text)
        return target

    def _saving_progress(self, done: int, total: int) -> bool:
        """Shown while saving; False stops the saving."""
        if done % 20 == 0 or done == total:
            self.cancel_button.configure(state="normal")
            self.all_progress.configure(text=f"Saving {done} of {total}...")
            if not self.quiet:
                self.window.update()
        return not self.cancel_saving

    def close(self) -> None:
        self.text_tab.close()
        if self.window.winfo_exists():
            self.window.destroy()

    def show_help(self) -> tk.Toplevel:
        """The "?" guide, in the Virtual Villagers patcher's help window (vv_picture_studio.py show_help): the title,
        the lines in a read-only text with a scroll bar, Close; Esc closes it."""
        import vf2_how_to_use
        guide = vf2_how_to_use.guide("picture_maker")
        window = tk.Toplevel(self.window)
        window.title(f"How to use: {guide.title}")
        window.transient(self.window)
        # The window's page, both scroll bars always shown, and resizable (the owner, 2026-12-12); the text has its own.
        frame = window_page(window, padding=16)
        ttk.Label(frame, text=guide.title, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        ttk.Button(frame, text="Close", command=window.destroy).pack(side="bottom", anchor="e", pady=(6, 0))
        rows = max(10, min(30, (window.winfo_screenheight() - 200) // 17))
        body, text = scroll_both.scrolled(frame, tk.Text, width=82, height=rows, wrap="word", font=("Segoe UI", 9),
                                          relief="flat", borderwidth=0,
                                          background=ttk.Style(window).lookup("TFrame", "background") or "#f0f0f0")
        body.pack(fill="both", expand=True)
        text.insert("1.0", "\n\n".join(guide.lines))
        text.configure(state="disabled")
        window.help_text = text
        window.bind("<Escape>", lambda _e: window.destroy())
        open_page_window(window, frame)
        return window

    # ---- the game folder and its pictures
    def find_game(self, chosen: str | None = None) -> str:
        """"Find game...": pick a game folder; its pictures are copied into Picture Studio Pictures (the game folder
        is only read), as the Virtual Villagers patcher's find_game (vv_picture_studio.py:748-775): a folder that is
        not the game's is refused, and a copy that cannot be made is said (the pictures are then read from the game
        folder). Returns "" or what was said."""
        if chosen is None:
            chosen = filedialog.askdirectory(parent=self.window, title="Choose your Virtual Families 2 game folder")
        if not chosen:
            return ""
        folder = Path(chosen)
        if folder.name.lower() == "images":
            folder = folder.parent
        if not is_game_folder(folder):
            result = NOT_A_GAME_FOLDER.format(folder=folder)
            self._tell("warning", result)
            return result
        self.everything_rebuild = True                # the Everything tab copies from this folder when next shown
        source = picture_source(folder, rebuild=True)
        self.copy_failed.pop(str(folder), None)
        if source.problem:
            self.copy_failed[str(folder)] = source.problem
            self._tell("warning", source.problem)
        self.game_var.set(str(folder))                # _game_changed: the copy just made is used
        return source.problem

    def _game_changed(self) -> None:
        text = self.game_var.get().strip()
        folder = Path(text) if text else None
        if folder is not None and folder.name.lower() == "images":
            folder = folder.parent
        self.game_folder = folder
        failed = self.copy_failed.get(str(folder)) if folder is not None else None
        if failed is not None and is_game_folder(folder):
            self.source = Source(folder, "", failed)
        else:
            self.source = picture_source(folder)
            if self.source.problem and folder is not None:
                self.copy_failed[str(folder)] = self.source.problem
        self.art = pp.GameArt(self.source.folder, self.look())
        self._refresh_pictures()
        self.text_tab.load_fonts()
        if hasattr(self, "my_pictures"):
            self.my_pictures.fill()

    def copy_again(self) -> None:
        """After My pictures wrote into the game folder: its pictures are copied again, so what is drawn is what
        the folder has now."""
        folder = self.game_folder
        if folder is None or not pi.same_folder(self.source.copied_from, folder):
            return
        self.source = picture_source(folder, rebuild=True)
        if self.source.problem:
            self.copy_failed[str(folder)] = self.source.problem
        self.everything_rebuild = True
        self.art = pp.GameArt(self.source.folder, self.look())
        self._refresh_pictures()
        self.text_tab.load_fonts(again=True)

    def look(self) -> str:
        """"game" or "stock": the Pictures choice."""
        index = self.look_box.current() if hasattr(self, "look_box") else 0
        return pp.LOOKS[index][0] if 0 <= index < len(pp.LOOKS) else "game"

    def look_patched(self) -> bool:
        return self.art.patched and bool(self.patched_var.get()) and self.art.look != "stock"

    def _status(self) -> None:
        """The save, as the Virtual Villagers patcher says it (vv_picture_studio.py:394-396), then where the pictures
        come from (VF2's own line)."""
        words = []
        if self.current_slot() is not None:
            words.append(f"{self.folder_var.get()}, {self.slot_var.get()}.")
        else:
            words.append("No save of this game was found in Documents\\LDW.")
        missing = self.art.missing()
        game = self.game_folder
        if game is not None and not is_game_folder(game):
            words.append(NOT_A_GAME_FOLDER.format(folder=game))
        origin = self.source.copied_from or self.art.folder
        copied = " (copied into Picture Studio Pictures)" if self.source.copied_from else ""
        if self.art.folder is None or missing:
            if game is None or is_game_folder(game):
                words.append(NONE_FOUND)
        elif self.art.patched:
            words.append(f"Drawn from the patched game in {origin}{copied}"
                         + (": the patcher's expansion outfits are shown." if self.patched_var.get()
                            else ", with Patched look off: as the original game draws them."))
        else:
            words.append(f"Drawn from {origin}{copied}: the original game's pictures (no patcher outfits there).")
        if self.source.problem:
            words.append(self.source.problem)
        if self.art.folder is not None and not missing:
            replaced = self.art.replaced()
            if self.art.look == "stock":
                words.append("Pictures: the stock game's (no patcher outfits; "
                             + (f"the game's own {', '.join(replaced)} kept by My pictures)." if replaced
                                else "this folder has none of your own pictures of people)."))
            elif replaced:
                words.append(f"This folder has your own {', '.join(replaced)} (My pictures): drawn as it has them.")
        self.status_var.set(" ".join(words))
        with contextlib.suppress(tk.TclError):
            self.patched_check.configure(state="normal" if self.art.patched and self.art.look != "stock"
                                         else "disabled")

    def _refresh_pictures(self) -> None:
        self._status()
        with contextlib.suppress(tk.TclError):
            self._fill_custom()
            self._show_saved()
            if hasattr(self, "all_tab") and self.notebook.select() == str(self.all_tab):
                self._all_tab_shown()

    # ---- the save
    def browse_saves(self, chosen: str | None = None) -> None:
        if chosen is None:
            chosen = filedialog.askdirectory(parent=self.window,
                                             title="A Virtual Families 2 save folder (Documents\\LDW\\...)")
        if chosen:
            self.folders.append(Path(chosen))
            self.folder_box.configure(values=[f.name for f in self.folders])
            self.folder_box.current(len(self.folders) - 1)
            self._load_slots()

    def _load_folders(self) -> None:
        self.folder_box.configure(values=[f.name for f in self.folders])
        if self.folders:
            modded = [i for i, f in enumerate(self.folders) if f.name != gen.GAME_TITLE]
            self.folder_box.current(modded[0] if modded else 0)
        self._load_slots()

    def current_folder(self) -> Path | None:
        index = self.folder_box.current()
        return self.folders[index] if 0 <= index < len(self.folders) else None

    def _load_slots(self) -> None:
        self.slots, labels = [], []
        folder = self.current_folder()
        if folder is not None:
            for slot in range(1, 6):
                path = gen.save_path(folder, slot)
                if not path.is_file():
                    continue
                try:
                    save = reader.read_family_save(path)
                except (OSError, reader.SaveFormatError, ValueError, IndexError):
                    continue
                self.slots.append(slot)
                labels.append(f"Save {slot}: {save.nickname or 'Family'}")
        self.slot_box.configure(values=labels)
        if labels:
            self.slot_box.current(0)
        else:
            self.slot_var.set("")
        self._fill_save_list()

    def current_slot(self) -> int | None:
        index = self.slot_box.current()
        return self.slots[index] if 0 <= index < len(self.slots) else None

    def _fill_save_list(self) -> None:
        tree = self.save_tree
        tree.delete(*tree.get_children())
        self.items, self.item_nodes, self.group_nodes = [], {}, {}
        self._status()
        folder, slot = self.current_folder(), self.current_slot()
        info = self.save_preview["info"]
        self.save_preview["canvas"].delete("all")
        self.shown.pop("save", None)
        if folder is None or slot is None:
            info.configure(text="Pick a save folder and a family to see who is in it.", foreground="")
            return
        try:
            self.items = saved_items(folder, slot)
        except (OSError, reader.SaveFormatError, ValueError, IndexError) as exc:
            info.configure(text=f"The save could not be read: {exc}", foreground="#a01010")
            return
        for item in self.items:
            parent = self.group_nodes.get(item.group)
            if parent is None:
                parent = tree.insert("", "end", text=item.group, open=True)
                self.group_nodes[item.group] = parent
            node = tree.insert(parent, "end", text=item.label,
                               values=(", ".join(VIEW_NAMES[v] for v in item.drawn_in[:2])
                                       + ("..." if len(item.drawn_in) > 2 else ""),))
            self.item_nodes[node] = item
        if not self.items:
            info.configure(text="Nobody is in this save yet.", foreground="")
        else:
            info.configure(text="Click someone to see them as the game draws them.", foreground="")

    def selected_item(self) -> SavedItem | None:
        selection = self.save_tree.selection()
        return self.item_nodes.get(selection[0]) if selection else None

    def _picked_saved(self) -> None:
        item = self.selected_item()
        box = self.save_controls["view"]
        if item is None:
            box.configure(values=[])
            return
        box.configure(values=[view_label(item, v) for v in item.views])
        first = item.drawn_in[0] if item.drawn_in else next(v for v in item.views if not why_not(item, v))
        box.current(item.views.index(first))
        self._show_saved()

    def saved_view(self, item: SavedItem) -> str:
        index = self.save_controls["view"].current()
        return item.views[index] if 0 <= index < len(item.views) else item.drawn_in[0]

    def saved_options(self) -> dict:
        c = self.save_controls
        return {"frame": max(0, c["frame"].current()), "turn": max(0, c["turn"].current()),
                "big_turn": max(0, c["big_turn"].current()), "facing_you": c["facing"].current() != 1,
                "shadow": c["shadow"].current() != 1,
                "carrying": self.carrying_options[max(0, c["carrying"].current())].key,
                "position": self.position_options[max(0, c["position"].current())].key,
                "direction": self.direction_options[max(0, c["direction"].current())].key,
                "ghost": GHOST_CHOICES[max(0, c["ghost"].current())].key,
                "skin_tone": self.saved_tone_options[max(0, c["skin"].current())].key,
                "baby_skin": self.saved_baby_options[max(0, c["baby_skin"].current())].key}

    def render_saved(self, item: SavedItem, view: str | None = None, problems: list | None = None,
                     own_tones: bool = False) -> pi.Image:
        """`own_tones`: drawn (and the babies held) in the tones the Skin Tones file keeps for them, whatever tone is
        picked (the owner, 2026-12-08: "everyone gets whatever skin tone they're set to")."""
        options = self.saved_options()
        if own_tones:
            options.update(skin_tone=SAVED_TONE, baby_skin=SAVED_TONE)
        return render_item(self.art, item, view or self.saved_view(item), patched=self.look_patched(),
                           problems=problems, **options)

    def saved_tones(self, item: SavedItem) -> tuple:
        o = self.saved_options()
        tone = item.tone if o["skin_tone"] == SAVED_TONE else int(o["skin_tone"] or 0)
        baby = item.baby_tone if o["baby_skin"] == SAVED_TONE else int(o["baby_skin"] or 0)
        return tone, baby

    def _gray(self, boxes: dict, view: str, options: dict, unavailable: bool = False) -> dict:
        """Gray out what the picked view does not use, and name each grayed choice with why under the choices
        (gray_reasons); returns {key: reason}."""
        grays = gray_reasons(view, options, unavailable, keys=boxes)
        for key, box in boxes.items():
            widget = box["box"] if isinstance(box, dict) else box
            if key == "view":
                continue
            with contextlib.suppress(tk.TclError):
                widget.configure(state="disabled" if key in grays else "readonly")
        line = self.save_grayed if boxes is self.save_controls else self.custom_grayed
        names = self.save_names if boxes is self.save_controls else \
            {k: b["field"].label for k, b in boxes.items() if isinstance(b, dict)}
        with contextlib.suppress(tk.TclError, AttributeError):
            line.configure(text=grayed_text(grays, names))
        return grays

    def _show_saved(self) -> None:
        item = self.selected_item()
        if item is None:
            return
        if not self.art.present():
            self.shown.pop("save", None)
            self._show(self.save_preview, None, "Choose the game folder first: the pictures come from it.")
            return
        options = self.saved_options()
        view = self.saved_view(item)
        reason = why_not(item, view)
        self._gray(self.save_controls, view, options, unavailable=bool(reason))
        if reason:
            self.shown.pop("save", None)
            self._show(self.save_preview, None, f"{item.label}: {VIEW_NAMES[view]} is not available: {reason}.")
            return
        problems: list[str] = []
        try:
            image = self.render_saved(item, problems=problems)
        except (OSError, pi.PictureError, KeyError, ValueError) as exc:
            self.shown.pop("save", None)
            self._show(self.save_preview, None, f"{item.label}: this cannot be drawn ({exc}).")
            return
        self.shown["save"] = image
        tray = item.tray if item.tray is not None or view != TRAY else tray_of(item.person)
        person = item.person if view != TRAY else None
        said = notes(view, person, self.look_patched(), tray,
                     options["carrying"] if person is not None else None, options,
                     self.saved_tones(item), problems)
        first = item.detail
        if view == TRAY and item.person is not None:
            first += (f" Their outfit {item.person.body:02d} ({pp.outfit_name(item.person.sex, item.person.body)}), "
                      "as the tool tray shows it.")
        self._show(self.save_preview, image, " ".join([f"{item.label}: {first}"] + away_note(item, view) + said))

    def _show(self, preview: dict, image: pi.Image | None, text: str) -> None:
        canvas = preview["canvas"]
        canvas.delete("all")
        preview["info"].configure(text=text, foreground="")
        if image is None:
            return
        shown = image.cropped(pi.MARGIN)
        if max(shown.width, shown.height) > 2 * PREVIEW:
            shown = quick_shrink(shown, PREVIEW)       # a big picture (the yard, a screen) shown quickly
        biggest = max(shown.width, shown.height, 1)
        if biggest <= PREVIEW:
            factor = max(1, min(4, PREVIEW // biggest))
            photo = shown.photo(tk, self.window)
            if factor > 1:
                photo = photo.zoom(factor)
        else:
            photo = shown.photo(tk, self.window, max_side=PREVIEW)
        canvas.create_image(PREVIEW // 2, PREVIEW // 2, image=photo)
        canvas.photo = photo

    # ---- Make your own
    def _fill_custom(self) -> None:
        frame = self.custom_frame
        picks = {key: box["box"].get() for key, box in self.custom_boxes.items()}
        for child in frame.winfo_children():
            child.destroy()
        self.custom_boxes = {}
        for row, fld in enumerate(custom_fields(self.look_patched())):
            ttk.Label(frame, text=f"{fld.label}:").grid(row=row, column=0, sticky="w", pady=3)
            labels = [o.label + ("  (patcher)" if o.patcher else "") for o in fld.options]
            box = ttk.Combobox(frame, values=labels, state="readonly", width=52)
            box.grid(row=row, column=1, sticky="w", padx=(6, 0), pady=3)
            keep = picks.get(fld.key)
            if keep in labels:
                box.current(labels.index(keep))
            else:
                keys = [o.key for o in fld.options]
                box.current(keys.index(fld.default) if fld.default in keys else 0)
            box.bind("<<ComboboxSelected>>", lambda _e: self._show_custom())
            self.custom_boxes[fld.key] = {"box": box, "field": fld}
        ttk.Label(frame, text="Heads 00-49 are the game's 50 faces and hairstyles of each sex (the patcher's store "
                              "sells all 100 as hairstyles). From 45 years a head is drawn old, and below 14 years "
                              "the body and head are drawn smaller every age unit, as the game does. Every "
                              "carried-item picture the game has can be carried, the ones the game never puts in "
                              "a family member's hands too (they say so); the game draws carried items only in the "
                              "house, at their own size, held lower in some sitting and lying positions. A body "
                              "position sets the body frame and direction, as the game does when someone waits in "
                              "it. Skin tone draws the patcher's Skin Tones (the ten tones are offered whether or "
                              "not the patch is in the game).",
                  wraplength=520, justify="left", foreground="#555555").grid(
            row=len(self.custom_boxes), column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.custom_grayed = ttk.Label(frame, text="", wraplength=520, justify="left", foreground="#555555")
        self.custom_grayed.grid(row=len(self.custom_boxes) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._show_custom()

    def custom_spec(self) -> dict:
        spec = {}
        for key, box in self.custom_boxes.items():
            index = box["box"].current()
            options = box["field"].options
            spec[key] = options[index].key if 0 <= index < len(options) else box["field"].default
        return spec

    def _show_custom(self) -> None:
        if not self.custom_boxes:
            return
        if not self.art.present():
            self.shown.pop("custom", None)
            self._show(self.custom_preview, None, "Choose the game folder first: the pictures come from it.")
            return
        spec = self.custom_spec()
        view = spec.get("view", HOUSE)
        self._gray(self.custom_boxes, view, spec)
        problems: list[str] = []
        try:
            image = render_custom(self.art, spec, patched=self.look_patched(), problems=problems)
        except (OSError, pi.PictureError, KeyError, ValueError) as exc:
            self.shown.pop("custom", None)
            self._show(self.custom_preview, None, f"This cannot be drawn: {exc}")
            return
        self.shown["custom"] = image
        person = person_from_spec(spec)
        tray = pp.TrayOutfit(0, person.sex, person.body, False) if view == TRAY else None
        said = notes(view, person, self.look_patched(), tray, spec.get("carrying"), spec, spec_tones(spec), problems)
        first = (f"{pp.SEXES[person.sex]} Outfit {person.body:02d} ({pp.outfit_name(person.sex, person.body)}), as "
                 "the tool tray shows it." if view == TRAY else describe(person))
        self._show(self.custom_preview, image, " ".join([first] + said))

    # ---- saving
    def export_choice(self) -> dict:
        return export_options(self.size_var.get(), self.width_var.get(), self.height_var.get(), self.margin_var.get())

    def picture_name(self, which: str) -> str:
        if which == "all":
            art = self.selected_art()
            return pi.safe_file_name(art.title if art else "picture")
        if which == "save":
            item = self.selected_item()
            if item is None:
                return "picture"
            view = self.saved_view(item)
            held = pp.carried_item(self.saved_options()["carrying"]) if view == HOUSE else None
            return pi.safe_file_name(f"{item.label}{f' carrying {held.name}' if held else ''} - {VIEW_NAMES[view]}")
        return pi.safe_file_name(custom_name(self.custom_spec()))

    def save_png(self, which: str, path: str | None = None) -> Path | None:
        image = self.shown.get(which)
        if image is None:
            self._tell("info", "Pick a picture first.")
            return None
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        if which == "all":
            options["crop"] = not self.whole_var.get()
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.window, title="Save PNG", defaultextension=".png",
                                                initialfile=self.picture_name(which) + ".png",
                                                filetypes=[("PNG picture", "*.png")])
        if not path:
            return None
        try:
            if options.pop("upscaled_art", False):
                # the preview is at the game's size: the picture is drawn again, 4x from the Upscaled Art
                with upscaled.drawing(True):
                    image = self.render_again(which)
            return pi.save_png(image, path, **options)
        except (OSError, pi.PictureError) as exc:
            self._tell("warning", f"The picture could not be saved: {exc}")
            return None

    def render_again(self, which: str) -> pi.Image:
        """The picture shown on tab `which` ("save", "custom", "all") drawn again (for Upscaled Art 4x)."""
        if which == "all":
            art = self.selected_art()
            if art is None or self.catalogue_files is None:
                raise pi.PictureError("Pick a picture first.")
            return gp.draw(self.catalogue_files, art)
        if which == "save":
            item = self.selected_item()
            if item is None:
                raise pi.PictureError("Pick a picture first.")
            return self.render_saved(item)
        return render_custom(self.art, self.custom_spec(), patched=self.look_patched())

    # "Save all in this group..." and "Save the whole family...": the Virtual Villagers patcher's "Save all in this
    # group..." and "Save the whole village..." (vv_picture_studio.py save_group, save_village, _save_many, _save_items,
    # _new_folder and _village_label, :677-740), step for step and in its order, with its folder and file names.
    def _new_folder(self, folder: Path, name: str) -> Path:
        """folder/name made new, or "name (2)", "name (3)"... when that is taken (vv_picture_studio.py:677-684)."""
        target = Path(folder) / pi.safe_file_name(name)
        n = 2
        while target.exists():
            number = f" ({n})"                  # kept whole: a long name is cut before it, never the number
            target = Path(folder) / (pi.safe_file_name(name, 80 - len(number)) + number)
            n += 1
        target.mkdir(parents=True)
        return target

    def _family_label(self) -> str:
        """The family's name, from the Family box's "Save N: <name>" (vv_picture_studio.py:703-704, _village_label).
        VV falls back to "Save" when no save is picked (never reached here: nobody is listed then); VF2's own word
        for a family without a name is "Family", as its Family box says."""
        return self.slot_var.get().split(": ", 1)[-1] if self.current_slot() is not None else "Family"

    def selected_group(self) -> str | None:
        """The group picked in the list, or the group of the one picked (vv_picture_studio.py selected_location)."""
        selection = self.save_tree.selection()
        if not selection:
            return None
        item = self.item_nodes.get(selection[0])
        return item.group if item is not None else self.save_tree.item(selection[0], "text")

    def save_all(self, folder: str | None = None) -> Path | None:
        """"Save all in this group...": everyone in the group picked, "<name>.png" each, in a new folder
        "<family> - <group>" (vv_picture_studio.py:706-712)."""
        group = self.selected_group()
        if group is None:
            self._tell("info", "Pick a group in the list (or anyone in it) first.")
            return None
        return self._save_many([i for i in self.items if i.group == group], folder,
                               f"{self._family_label()} - {group}", by_group=False)

    def save_family(self, folder: str | None = None) -> Path | None:
        """"Save the whole family...": everyone in From my save, a folder for each group, in a new folder
        "<family> - Virtual Families 2" (vv_picture_studio.py:714-718; VV's GAMES[self.game] is one of its five games,
        here the one game)."""
        if not self.items:
            self._tell("info", "Pick a save with family members in it first.")
            return None
        return self._save_many(self.items, folder, f"{self._family_label()} - Virtual Families 2", by_group=True)

    def _save_many(self, items, folder, name: str, by_group: bool) -> Path | None:
        """A bad Custom size is said first; then the folder dialog (Cancel does nothing); a new folder `name` (" (2)"
        when taken); the pictures; the message: how many, where, and up to 10 that were not saved
        (vv_picture_studio.py:720-740)."""
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        if folder is None:
            folder = filedialog.askdirectory(parent=self.window, title="Save the pictures in...")
        if not folder:
            return None
        try:
            target = self._new_folder(Path(folder), name)
        except OSError as exc:
            self._tell("warning", f"The folder could not be made: {exc}")
            return None
        saved, failed = self._save_items(items, target, options, by_group)
        text = f"{saved} picture(s) saved in {target}."
        if failed:
            text += "\nNot saved:\n" + "\n".join(failed[:10])
        self._tell("info", text)
        return target

    def _save_items(self, items, target: Path, options: dict, by_group: bool) -> tuple[int, list[str]]:
        """Each picture "<row label>.png" ("(2)" when taken), with `by_group` in a subfolder for its group
        (vv_picture_studio.py:686-701). VV's groups are its list's locations; VF2's are its list's groups (GROUPS: At
        home, Left home, Died, In the Family Tree, Tool tray), so every generation is in them. VV draws everyone with
        the pose choices shown; VF2 draws everyone with the choices shown too, the one picked in the way shown and
        everyone else in the first way the game draws them, in their own skin tone (the "Drawn as:" choice is each
        entry's own). VV catches OSError and PictureError; VF2's drawing can also raise KeyError and ValueError (as
        _show_saved catches). VV makes a group's subfolder outside its try, so a subfolder that cannot be made stops
        the saving with no message; here (VF2's own choice, kept by the owner, 2026-12-11) it is that picture's "Not
        saved" line and the rest carry on. The Saver and upscaled.drawing are VF2's own (waifu2x and Upscaled Art;
        not offered for now)."""
        saved, failed = 0, []
        folders: dict[str, Path] = {}
        picked = self.selected_item()
        saver = Saver(options)
        for item in items:
            try:
                where = target
                if by_group:
                    where = folders.get(item.group)
                    if where is None:
                        where = folders[item.group] = self._new_folder(target, item.group)
                view = self.saved_view(item) if item is picked else item.drawn_in[0]
                with upscaled.drawing(bool(options.get("upscaled_art"))):
                    image = self.render_saved(item, view, own_tones=item is not picked)
                saver.add(image, pi.unique_path(where, pi.safe_file_name(item.label)), item.label)
                saved += 1
            except (OSError, pi.PictureError, KeyError, ValueError) as exc:
                failed.append(f"{item.label}: {exc}")
        late = saver.finish()
        return saved - len(late), failed + late

    def _ask(self, question: str) -> bool:
        """A Yes/No in the patcher's own message box (title "Picture Studio"); No does nothing. Quiet (the tests):
        the question is kept in `asked` and `answer` is the reply."""
        if self.quiet:
            self.asked.append(question)
            return self.answer
        return bool(messagebox.askyesno(TITLE, question, parent=self.window))

    def _tell(self, kind: str, text: str) -> None:
        self.last_message = text
        if not self.quiet:
            (messagebox.showwarning if kind == "warning" else messagebox.showinfo)(TITLE, text, parent=self.window)
