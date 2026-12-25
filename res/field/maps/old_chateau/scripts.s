#include "macros/scrcmd.inc"
#include "res/text/bank/old_chateau.h"
#include "res/field/maps/locals/old_chateau.h"


    ScriptEntry OldChateau_OnTransition
    ScriptEntry OldChateau_Statue
    ScriptEntry OldChateau_Clock
    ScriptEntry OldChateau_BoardedDoor
    ScriptEntry OldChateau_GirlOnGallery
    ScriptEntryEnd

OldChateau_OnTransition:
    SetFlag FLAG_FIRST_ARRIVAL_OLD_CHATEAU
    Call OldChateau_MoveDiningRoom
    SetFlag FLAG_HIDE_OLD_CHATEAU_GIRL
    GoToIfUnset FLAG_OLD_CHATEAU_HALL_MOVED, OldChateau_OnTransitionEnd
    GoToIfSet FLAG_OLD_CHATEAU_GIRL_ON_GALLERY, OldChateau_OnTransitionEnd
    ClearFlag FLAG_HIDE_OLD_CHATEAU_GIRL
OldChateau_OnTransitionEnd:
    End

// While you're out in the hall the dining room is rearranged: laid for twelve, then wrecked,
// then laid again. It has to happen here, because a room's map loads before its own scripts run.
OldChateau_MoveDiningRoom:
    GoToIfSet FLAG_OLD_CHATEAU_DINING_MOVED, OldChateau_LayTable
    SetFlag FLAG_OLD_CHATEAU_DINING_MOVED
    Return

OldChateau_LayTable:
    ClearFlag FLAG_OLD_CHATEAU_DINING_MOVED
    Return

OldChateau_Statue:
    EventMessage OldChateau_Text_ItAppearsGlaring
    End

OldChateau_Clock:
    EventMessage OldChateau_Text_Clock
    End

OldChateau_BoardedDoor:
    EventMessage OldChateau_Text_BoardedDoor
    End

// The first time you reach the top of the stairs, somebody is already up there.
OldChateau_GirlOnGallery:
    SetVar VAR_MAP_LOCAL_0x02, 1
    GoToIfSet FLAG_HIDE_OLD_CHATEAU_GIRL, OldChateau_GirlOnGalleryEnd
    LockAll
    ApplyMovement LOCALID_PLAYER, OldChateau_Movement_PlayerNotice
    WaitMovement
    ApplyMovement LOCALID_GIRL, OldChateau_Movement_GirlLeave
    WaitMovement
    SetFlag FLAG_OLD_CHATEAU_GIRL_ON_GALLERY
    SetFlag FLAG_HIDE_OLD_CHATEAU_GIRL
    RemoveObject LOCALID_GIRL
    ReleaseAll
OldChateau_GirlOnGalleryEnd:
    End

    .balign 4, 0
OldChateau_Movement_PlayerNotice:
    FaceWest
    Delay16
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
OldChateau_Movement_GirlLeave:
    Delay16
    FaceEast
    Delay32
    FaceWest
    Delay16
    PauseAnimation
    WalkNormalWest 4
    ResumeAnimation
    SetInvisible
    EndMovement
