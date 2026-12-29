// revive_child.inc -- a revived child 7 to 28 gets their own entry back. Included by b200kids.cpp.
//
// Revive (the store's row; the executable's VF2ReviveBringBack) looks for a dead child in the game's six and adds
// anyone else as a new child. A child of this DLL's list then counted twice, and with none of the 28 places left they
// were refused. The executable's base object files are lost, so its two questions are answered here instead: is there
// room for a child (yes, when the list holds this dead child), and add this child (their own entry, alive again, in the
// household slot they came back to). Anyone the list does not hold goes the way they did before. Both calls are pinned
// (runtime/b200_patchfix_sites.py, REVIVE_CHILD); in both, ebp is the person to revive.

#include "../common/b200patchfix_sites.h"

static unsigned gReviveRoom, gReviveAdd;

// The dead child of the list who is this person: sex and name, and with two of one name the one with the same looks.
static Extra *DeadChild(const unsigned char *person) {
    Extra *found = 0;
    for (unsigned i = 0; i < ExtraCount; ++i) {
        Extra &e = Extras[i];
        if (e.state != STATE_DEAD || e.gender != I32(person, PF_CANDIDATE_SEX) ||
            !NameEquals(e.name, (const char *)(person + PF_CANDIDATE_NAME)))
            continue;
        const bool looks = e.head == I32(person, PF_CANDIDATE_HEAD) && e.body == I32(person, PF_CANDIDATE_BODY);
        if (looks) return &e;
        if (!found) found = &e;
    }
    return found;
}

static int __cdecl ReviveHasEntry(const unsigned char *person) {
    Sweep();
    return DeadChild(person) ? 1 : 0;
}

static int __cdecl ReviveIntoEntry(const unsigned char *person, const unsigned char *v) {
    Extra *e = v ? DeadChild(person) : 0;
    if (!e) return 0;
    const int slot = I32(v, KIDS_VILLAGER_SLOT);
    if (slot < 0 || slot >= (int)KIDS_HOUSEHOLD_SLOTS) return 0;
    for (unsigned i = 0; i < ExtraCount; ++i)            // the slot is this child's now, as AddOffspring has it
        if (Extras[i].slot == slot && Extras[i].state == STATE_ALIVE) Extras[i].state = STATE_GONE;
    e->slot = slot;
    e->state = STATE_ALIVE;
    e->head = I32(v, KIDS_VILLAGER_HEAD);
    e->body = I32(v, KIDS_VILLAGER_BODY);
    e->age = I32(v, KIDS_VILLAGER_AGE);
    MirrorTable();
    return 1;
}

// FamilyTree.EmptyOffspringSlots(), thiscall.
__declspec(naked) static void ReviveRoom() {
    __asm {
        push ecx
        push ebp
        call ReviveHasEntry
        add esp, 4
        pop ecx
        test eax, eax
        jz other
        ret
    other:
        jmp dword ptr [gReviveRoom]
    }
}
// FamilyTree.AddOffspring(villager), thiscall, ret 4, al.
__declspec(naked) static void ReviveAdd() {
    __asm {
        push ecx
        push dword ptr [esp + 8]
        push ebp
        call ReviveIntoEntry
        add esp, 8
        pop ecx
        test eax, eax
        jz other
        ret 4
    other:
        jmp dword ptr [gReviveAdd]
    }
}

// After this DLL's own hooks are in.
static bool InstallReviveChild() {
    unsigned at[PF_REVIVE_CHILD_PINS];
    if (!pins::Find(kPf_revive_child, PF_REVIVE_CHILD_PINS, at)) return false;
    const unsigned room = at[PF_REVIVE_ROOM] + PF_REVIVE_ROOM_CALL, add = at[PF_REVIVE_ADD] + PF_REVIVE_ADD_CALL;
    if (add <= room || add - room > 0x400) return false;    // one function
    gReviveRoom = pins::CallNow(room);
    gReviveAdd = pins::CallNow(add);
    const pins::NewCall calls[] = { { room, (unsigned)&ReviveRoom }, { add, (unsigned)&ReviveAdd } };
    return pins::RetargetAll(calls, 2);
}
