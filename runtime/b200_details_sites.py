"""Full Names on the Details Screen: every site in the B200 Virtual Families 2 executable (core variant) that
vf2details_b200.dll uses.

The stock bug (each step traced in the core executable; tests/test_b200_details_names.py runs the game's own code):
the Details screen (theVillagerScene, the family member screen behind the mirror) shows the member's name in an
editable text box, [scene+130h], made by the constructor for 21 spaces in the window's font (Segoe32Bold: 147
pixels), centred (justify 1) on x = widescreen + A5h, on the green name plate of VD_BG_2.jpg (x 47..286, y 298..336
at 1024x768). Its limit is 12h (SetCanEdit(1, 12h)), but ldwTextControlImpl::SetText raises an editable box's limit
to the length of any longer text it is given.

* Activate (+3Eh) and UpdateSelection (+CFh, the member just picked) fill the box with the member's name
  (ldwTextControl::SetText(villager + 6A64h), the name being char[25], up to 24 bytes).
* ldwTextControlImpl::Draw deletes bytes from the end of an editable box's OWN text until it fits ("while the text
  is wider than the box, text[--length] = 0"; for a centred box: wider than right - left).
* Done (HandleMessage +6Dh) and UpdateSelection (+48h, the member shown before the pick) copy the box back:
  GetText(local, 13h) (18 bytes), then, unless it is empty (cmp byte [ebp-18h], 0; je), CFamilyTree::ChangeName and
  strncpy(villager + 6A64h, local, 19h).

So merely opening the screen cut, for good, every name wider than 147 pixels ("Bartholomew Christopher", 275
pixels, became its first 11 or so letters) and every name longer than 18 bytes. With Render Unicode with In-Game
Fonts or Use Unicode Font on, the Unicode text DLL's long-names group already keeps the whole name and draws a
fitted copy (runtime/native/b200unicode/b200names.inc); it hooks the box Draw's first 7 bytes.

The DLL (the setting full_names_on_details_screen; started by vf2outfits_b200.dll, so it needs Fix Vanilla Game
Bugs) retargets the two fills and the two
copies back:
* every fill: the box gets the name as before, then is made as wide as the name plate allows (DETAILS_BOX_WIDTH,
  centred where it was). At the first fill (the Unicode DLL, loaded later, has made its choice by then), when the
  box Draw's first 7 bytes are still the stock ones, the DLL hooks them; otherwise (the Unicode long names are
  installed) the wider box is all it does.
* with that hook: Draw draws a copy that fits (the start with "...", or the end while it is typed into), never
  cutting the box's own text; each fill notes the text the box was given and puts its limit back to 18 bytes (what
  the copy back keeps); each copy back gives "" while the box holds exactly that text, so the game keeps the stored
  name. A name the player changes is stored as before.

Like every B200 companion it holds NO game address: each pin is the exact bytes of the B200 link output (core
variant) with wildcards where a relocated field, a call/jmp rel32 displacement or another companion's entry hook
sits; the DLL finds every pin in the live image exactly once and derives each address from where it was found.
runtime/tools/gen_b200_details_sites.py proves every pin and derivation with capstone + pefile and renders the C
header the DLL is built from.
"""
from __future__ import annotations

import b200_history_sites as H

IMAGE_BASE = H.IMAGE_BASE
PATCHER_FOLDER = H.PATCHER_FOLDER
DLL_NAME = "vf2details_b200.dll"
STARTUP_EXPORT = "B200Details_Startup"
STATUS_EXPORT = "B200Details_Status"
STATUS_MAGIC = 0x4E443242               # 'B2DN'

# Layout constants (each an operand of the pinned code; the prover's cross-checks).
SCENE_NAME_BOX = 0x130                  # theVillagerScene: the name box (an ldwTextControl *)
VILLAGER_AGE = H.VILLAGER_AGE           # CVillager: the age, 20 to the year
VILLAGER_NAME = H.VILLAGER_NAME         # CVillager: the name, char[25]
NAME_KEEP = 0x13                        # GetText(local, 13h): 18 bytes and the nul
TEXT_LEFT = 0x08                        # ldwTextControlImpl: bounds left .. right
TEXT_RIGHT = 0x10
TEXT_VISIBLE = 0x2C                     # Draw draws nothing while 0
TEXT_EDITABLE = 0x24
TEXT_FOCUS = 0x25                       # has the caret (StartEdit)
TEXT_LIMIT = 0x28                       # the most bytes typing may make
TEXT_PASSWORD = 0x2F
TEXT_TEXT = 0x30                        # char *: the box's own text
TEXT_FONT = 0x3C                        # ldwFont *, 0: the window's font
TEXT_JUSTIFY = 0x40                     # 1: centred
TEXT_INSET = 0x44
TEXT_SCALE = 0x58                       # float
WINDOW_FONT_FIELD = 0x5C                # ldwGameWindowImpl: its font (DrawString's when it is given none)
CONTROL_IMPL = 0x10                    # ldwTextControl -> its ldwTextControlImpl (b200_titlebox_sites)

# The name plate (VD_BG_2.jpg, the Details background: its lighter inner panel is x 47..286 at the 1024x768
# picture, the box centred on x = 165): the box is made this wide, centred where the game put it.
DETAILS_BOX_WIDTH = 228
TYPED_BYTES = 0x12                      # what the copy back keeps, so typing stops there
# The household bar's name label and the Bank window's rows (the owner, 2026-12-28: "Zodiac Gosling, 35" lost its last
# digit under the bar's frame, and "Approx. daily income from Paulory Harding:" ran off the window's left edge).
SCENE_STATUS_NAME = 0xEC                # the main scene: the bar's "name, age" label (an ldwTextControl *)
STATUS_NAME_ROOM = 186                  # from the label's left (x 56) to just before the word "Action" (x 247)
SCENE_IMPL = 0x04                       # ldwScene: its implementation; the scene's controls are a list there,
SCENE_CONTROL_LIST = 0x18               # drawn from the first node to the last
NODE_NEXT = 0x04                        # a node: the control, then the next node
BANK_LABEL_ROOM = 345                   # from the window's inside left edge to where the right-aligned labels end
# The Family Tree's child frame (familytree_childframe.png, id 269h, 74 rows): the scene's clip rectangle.
SCENE_VIEW = 0x0C
CHILD_NAME = 0x1B8                      # the generation's record: child 0's name; the next child 0D8h on
CHILD_SIZE = 0xD8
DRAW_STEAL = 7                          # push ebp; mov ebp,esp; sub esp,38h; push esi (the Unicode DLL's steal too)

# CFamilyTreeScene::DrawFamily in two runs, as vf2skin_b200.dll pins it (Revive's B210 cave sits at +28Eh .. +295h).
HEX_df_parents = (
    "558BEC83EC4853568BD957895DE4E8FD3002008945FCE8651C04006A018945F8E82BF404008BC8E8A4F40400FF7510B908306600"
    "8945E8E8A4E5FFFF89451085C00F84F20300000F104B748B4DFC83EC100F28C1660F7ECF660F73D804660F7EC60F28C1660F73D8"
    "0C660F7EC00F10430C03450C8945F08BC40F114DC80F1100E8CB3302008B5D0C8B45086A6483C0F88D4BFE03C703CE8945EC51C7"
    "04240000803F5150894DE08B4DF86868020000E8EC1804000F1045C88B4D08FF75E8660F73D80883C104FF35FC475600660F7EC0"
    "03C88D431D8B5D1003C65051894DDC8B4DFC8D430450E8651D02008B55088B4D0C51C704240000803FFF73288D4219FF732403C7"
    "FF73208945C88D425703C783C2378945D003D78D410D8955D803C68945CC8D414003C68945D48D413C03C68B75E450528D45C88B"
    "CE50E811030000837B2CFF8B7DFC754C0F10460C83EC108BCF8BC40F1100E8F53202008B4DF86A0083EC08C745F480808080C744"
    "24040000803FC704249A99993EFF75F4FF75E0FF75EC6868020000E8741B0400508BCFE86C26020080BBF6000000000F84ED0000"
    "000F10460C83EC108BCF8BC40F1100E89C3202006A64518B4DF8C704240000803FFF75F0FF75EC6868020000E8CF170400FF75E8"
    "8B45F08BCFFF35FC47560083C01F50FF75DC8D83DC00000050E85E1C02008B4DF08B45C8518945C88B45D0C704240000803FFFB3"
    "000100008945D08D410FFFB3FC0000008945CC8D4142FFB3F80000008945D48D413E50FF75D88D45C88BCE50E81702000083BB04"
    "010000FF754C0F10460C83EC108BCF8BC40F1100E8FB3102008B4DF86A0083EC08C745F480808080C74424040000803FC704249A"
    "99993EFF75F4FF75F0FF75EC6868020000E87A1A0400508BCFE872250200"
)
HEX_df_child = (
    "8B4D0C33FF897DF00F1145B8660F7EC3660F73D804660F7EC0035D0803C189450C8B45C403C18945EC8B868C0000002B86840000"
    "0083C02A8945DC8B451039B8B40100000F8E5A010000900F10460C8B4DFC83EC108BC40F1100E85C3102008B450C8D4BF26A6451"
    "83C0F8C704240000803F50518B4DF868690200008945D8E887160400FF75E88B45EC8D7320FF35FC4756008B4DFC83C005508B45"
    "1069FFD800000005B80100005603C750E8DA1C02008B4D0C8D430D8945C88D43338945D0518D4104C704249A99193F8945CC8D41"
    "278945D48D41228B4D10FFB40FDC010000FFB40FD8010000FFB40FD401000050568B75E48D45C8508BCEE82CF8FFFF8B4D1083BC"
    "0FE0010000FF75520F10460C8B4DFC83EC108BC40F1100E89B3002008B4DF88D43F26A0083EC08C7450880808080C74424040000"
    "803F"
)

SEARCH = H.SEARCH
Pin = H.Pin

PINS = [
    Pin("vs_activate", 0x4AA780, (
        "558BEC807D0800578BF9744456E84E0500008BCFE817060000E882EEFEFFB9906F70008B80C45C020050E861B701008BF0"
        "8D8E646A0000518B8F30010000E83D5BFDFF8B8648BB010089878C0000005E5F5DC20400"
    ), SEARCH, "Whole theVillagerScene::Activate(bool): when it is shown, the member theGameState+25CC4h names is "
               "fetched and its name (+6A64h) goes into the name box [this+130h]: ldwTextControl::SetText (+3Eh)."),
    Pin("vs_done_keep", 0x4AAA4E, (
        "57FFB68C000000B9906F7000E8B1B401008B8E300100008BF86A138D45E850E81E53FDFF807DE8007424"
    ), SEARCH, "theVillagerScene::HandleMessage +4Eh (Done): the member shown ([this+8Ch]) is fetched, the name box "
               "[this+130h] copied into a local, GetText(local, 13h) (+1Fh); an empty local skips the copy."),
    Pin("vs_update_selection", 0x4AB1A0, (
        "558BEC83EC18A100C6590033C58945FC56578BF9B9906F70006A00FFB78C000000E8DAC3010084C0745BFFB78C000000B9"
        "906F7000E836AD01008B8F300100008BF06A138D45E850E8A34BFDFF807DE80074248D45E8B9083066005056E8FEC4FAFF"
        "6A198D45E8508D86646A000050E82CC6020083C40C8BCFE8C2FAFFFF8BCFE88BFBFFFFB9906F7000E821B90100E8ECE3FE"
        "FF8D90C45C02008B45088B4487088902E8D8E3FEFFB9906F70008B80C45C020050E8B7AC01008BF08D8E646A0000C68685"
        "BB010001518B8F30010000E88C50FDFF8B8648BB01008B4DFC89878C00000033CD5F5EE8143902008BE55DC20400"
    ), SEARCH, "Whole theVillagerScene::UpdateSelection(int): the member shown before gets the box back "
               "(GetText(local, 13h) +48h, then ChangeName and strncpy 19h unless empty), the list is redone, and "
               "the member picked is shown: ldwTextControl::SetText(villager + 6A64h) (+CFh)."),
    Pin("box_draw", 0x47FAC0, (
        "558BEC83EC38568BF1807E2C000F84E901000053E887C9FFFF8B4E188BD8895DF00F57C00F1145C885C974098D45C850E87B"
        "F2FFFF807E5300742E0F1046088B4DC8FF7650660F7EC00F1145D8014DE003C18BCB8945D88B45CC0145DC0145E48D45D850"
        "E827C5FFFF578BCBE86FC9FFFF8B7E3C8945EC897DF485FF751A85C00F847401000085FF750E8BF8C745EC00000000897DF4"
        "EB08578BCBE8B0CCFFFF807E2F0074058B5E34EB0F8B5E308D4B018A034384C075F92BD96A008BCFE8CD4EFFFFF30F104658"
        "660F6EC80F5BC9F30F59C1F30F2CC08945E88B464803460C8B7DE88945FC85DB741DF30F104658518B4DF4F30F110424FF76"
        "30E89051FFFF8BD08945F8EB0533D28955F88B464083E800742983E801740F83E80175258B7E102B7E442BFAEB1B8B4E088B"
        "46102BC12BC2992BC28BF8D1FF03F9EB068B7E44037E0885DB741E807E240074188B45F803C73B46107E0E8B46304B85C074"
        "87C6041800EB818B4DFC034DCC037DC885DB8B5DF0894DFC74146A00FF764C5157FF76308BCBE857B5FFFF8B4DFC807E2500"
        "7459807E2600742F037DF88D463880380074116A00FF764C5157508BCBE82EB5FFFFEB13FF76548B45E803C1505751578BCB"
        "E809A5FFFFE83449FFFF3B4620761A68FA000000E83549FFFF83C404894620807E26000F94C08846268B45EC85C07408508B"
        "CBE856CBFFFF5F5B5E8BE55DC3"
    ), SEARCH, "Whole ldwTextControlImpl::Draw() thiscall, plain ret, from its eighth byte (the Unicode text DLL "
               "may have replaced the first 7): the font [esi+3Ch] or ldwGameWindow::Get (+14h) -> GetFont (+6Ch); "
               "GetWidth(text, scale [esi+58h]) (+FBh); the x by the justification [esi+40h]; while editable "
               "[esi+24h] and wider than the box, the cut (+157h: text[--length] = 0); DrawString.",
        skip=DRAW_STEAL),
    Pin("impl_set_text", 0x480310, (
        "558BEC56578BF98B473085C074126A0150E86AE5040083C408C74730000000008B750885F674478BCE8D51010F1F40008A01"
        "4184C075F92BCA384724740E8B47283BC87D048BC8EB03894F288D410150E87BEA040083C4048947300F1F4400008A0E8D76"
        "0188088D400184C975F2C6472F005F5E5DC20400"
    ), SEARCH, "Whole ldwTextControlImpl::SetText(text), from its sixth byte (the Unicode text DLL hooks the first "
               "5): the old text freed, a copy made; while editable [edi+24h], a text longer than the limit "
               "[edi+28h] becomes the limit. Not called by the DLL: it proves the limit field.",
        skip=5),
    # The Family Tree screen (owner, 2026-12-08: "Can you put the last names on a new line below the last name in
    # family trees?", below the first name). CFamilyTreeScene::DrawFamily draws each name on one line in
    # theStringManager's font 1 (Segoe24Bold, 19 pixels high): parent 1 and parent 2 left-aligned with
    # ldwGameWindow::DrawString (+E6h, +1EDh), each child centred with ldwGameWindow::DrawStringCentered (+341h, the
    # children's pin +ACh). The same two runs vf2skin_b200.dll pins.
    Pin("df_parents", 0x459350, HEX_df_parents, SEARCH,
        "CFamilyTreeScene::DrawFamily(int, int, int) up to +28Eh: parent 1's name, DrawString(record + 4, x, y + 1Fh, "
        "white, font 1) (+E6h), and parent 2's, DrawString(record + 0DCh, ...) (+1EDh)."),
    Pin("df_child", 0x4595E5, HEX_df_child, SEARCH,
        "DrawFamily from +295h: the children's loop; each child's name, DrawStringCentered(record + 1B8h + k * 0D8h, "
        "slot x + 20h, y + 5, white, font 1) (+0ACh)."),
    Pin("df_child_shade", 0x4596F1, (
        "0F10460C8B4DFC83EC108BC40F1100E89B3002008B4DF88D43F26A0083EC08C7450880808080C74424040000803FC704249A9999"
        "3EFF7508FF75D8506869020000E8191904008B4DFC50E810240200"
    ), SEARCH, "DrawFamily from +3A1h: a child who has died: the clip rectangle set again (+0Fh), then the frame's "
               "picture (+41h) drawn over it in half-clear gray (+4Ah)."),
    Pin("status_name", 0x4A33A8, (
        "B867666666F7AF546A0000C1FA038BC2C1E81F03C250568D85F0FDFFFF68E405500050E8D0ECF5FF8B8BEC0000008D85F0FDFFFF"
        "83C41050E81BCFFDFF"
    ), SEARCH, "the main scene's household bar: sprintf(local, \"%s, %d\", name, age / 20) (+23h), then "
               "ldwTextControl::SetText(local) (+38h) on the label [ebx+0ECh]."),
    Pin("draw_controls", 0x47ED30, (
        "568B71048B761885F674130F1F4400008B0E8B01FF50188B760485F675F25EC3"
    ), SEARCH, "ldwScene::DrawControls: every control of the scene's list, first to last, so a later one is drawn over "
               "an earlier one."),
    Pin("bank_row", 0x4077B0, (
        "558BEC6AFF682E104F0064A1000000005083EC34A100C6590033C58945F05657508D45F464A3000000008BF18B45106A148945C4"
        "E857700C0083C4048945C08B7D08C745FC0000000085C0741E51C704240000803F8BC8FF76506A02FF75C4FF750C5756E8F77F07"
        "00"
    ), SEARCH, "the Bank window's row(x, y, label, amount, whole): the label is an ldwTextControl(window, x, y, "
               "label, 2 (right-aligned), font [esi+50h], 1.0) (+64h)."),
    Pin("font_get_height", 0x474A50, (
        "558BEC568B710485F674418B068BCE8B00FFD084C074358B55088B76048BCE85D27422538A1A84DB741A660F1F44000080FB0A8D52"
        "018A1A8D040E0F45C18BC884DB75EC5B8BC15E5DC20400"
    ), SEARCH, "Whole ldwFont::GetHeight(const char *) thiscall, ret 4: the line height [impl+4] times the lines."),
]

# The calls the DLL retargets: name -> (pin, offset of the E8 byte, the function the stock call goes to).
CALL_HOOKS = {
    "CALL_FILL_OPEN": ("vs_activate", 0x3E, "SET_TEXT"),
    "CALL_FILL_PICK": ("vs_update_selection", 0xCF, "SET_TEXT"),
    "CALL_KEEP_DONE": ("vs_done_keep", 0x1F, "GET_TEXT"),
    "CALL_KEEP_PICK": ("vs_update_selection", 0x48, "GET_TEXT"),
    "CALL_TREE_PARENT1": ("df_parents", 0xE6, "DRAW_STRING"),
    "CALL_TREE_PARENT2": ("df_parents", 0x1ED, "DRAW_STRING"),
    "CALL_TREE_CHILD": ("df_child", 0xAC, "DRAW_STRING_CENTERED"),
    "CALL_TREE_OUTLINE": ("df_child", 0x7F, "DRAW_IMAGE"),
    "CALL_TREE_SHADE": ("df_child_shade", 0x4A, "DRAW_SHADE"),
    "CALL_STATUS_NAME": ("status_name", 0x38, "SET_TEXT"),
    "CALL_BANK_ROW": ("bank_row", 0x64, "MAKE_TEXT"),
}
CALL_KINDS = {"CALL_FILL_OPEN": "fill", "CALL_FILL_PICK": "fill", "CALL_KEEP_DONE": "keep", "CALL_KEEP_PICK": "keep",
              "CALL_TREE_PARENT1": "parent", "CALL_TREE_PARENT2": "parent", "CALL_TREE_CHILD": "child",
              "CALL_TREE_OUTLINE": "outline", "CALL_TREE_SHADE": "hshade", "CALL_STATUS_NAME": "status",
              "CALL_BANK_ROW": "row"}
# Functions found where the pinned code calls them: name -> ((pin, offset of the E8 byte), ...); every call agrees.
CALL_TARGETS = {
    "SET_TEXT": (("vs_activate", 0x3E), ("vs_update_selection", 0xCF), ("status_name", 0x38)),
    "GET_TEXT": (("vs_done_keep", 0x1F), ("vs_update_selection", 0x48)),
    "WINDOW_GET": (("box_draw", 0x14),),
    "WINDOW_FONT": (("box_draw", 0x6C),),
    "FONT_GET_WIDTH": (("box_draw", 0xFB),),
    "DRAW_STRING": (("df_parents", 0xE6), ("df_parents", 0x1ED)),
    "DRAW_STRING_CENTERED": (("df_child", 0xAC),),
    "SET_CLIP": (("df_child", 0x5A), ("df_child", 0x11B), ("df_child_shade", 0x0F)),
    "DRAW_IMAGE": (("df_child", 0x7F),),
    "DRAW_SHADE": (("df_child_shade", 0x4A),),
    "MAKE_TEXT": (("bank_row", 0x64),),
}
FUNCTIONS = {"BOX_DRAW": "box_draw", "FONT_GET_HEIGHT": "font_get_height"}
# Their addresses in the core variant (the prover checks the derivations give these).
CORE_VALUES = {
    "SET_TEXT": 0x480300, "GET_TEXT": 0x47FD90, "WINDOW_GET": 0x47C460, "WINDOW_FONT": 0x47C4A0,
    "FONT_GET_WIDTH": 0x474D50, "BOX_DRAW": 0x47FAC0, "DRAW_STRING": 0x47B1A0, "DRAW_STRING_CENTERED": 0x47B370,
    "FONT_GET_HEIGHT": 0x474A50, "SET_CLIP": 0x47C7A0, "DRAW_IMAGE": 0x49ACF0, "DRAW_SHADE": 0x47BB50,
    "MAKE_TEXT": 0x47F810,
}

ADDRESS_CONSTANTS = tuple(FUNCTIONS) + tuple(CALL_TARGETS) + tuple(CALL_HOOKS)
CORE_ONLY_CONSTANTS = ("IMAGE_BASE",)
