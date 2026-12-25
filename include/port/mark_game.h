#ifndef PORT_MARK_GAME_H
#define PORT_MARK_GAME_H

// "Mark this moment", game side (src/port/mark_game.c). The hooks below
// run just before the player stops being able to walk freely, which is
// when a save of that moment is still possible; each one is a few pointer
// checks unless the field really is free and marks are on.

struct FieldSystem_t;
void MarkGame_BeforeFieldTask(struct FieldSystem_t *fieldSystem);
void MarkGame_BeforeChildProcess(struct FieldSystem_t *fieldSystem);
void MarkGame_BeforeScreenFade(void);
void MarkGame_SetTopApplication(const void *template);

#endif // PORT_MARK_GAME_H
