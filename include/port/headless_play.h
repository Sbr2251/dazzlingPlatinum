#ifndef PORT_HEADLESS_PLAY_H
#define PORT_HEADLESS_PLAY_H

#include <stddef.h>

// Play commands for the lockstep protocol (docs/headless_protocol.md):
// walkable routes, per-frame wait conditions, and change reports. The hooks
// in the text printer, the flag setters and the script variable commands
// return at once unless a report or a text condition is recording, so an
// ordinary game pays nothing for them.

#ifdef __cplusplus
extern "C" {
#endif

// Game-side `path` and `changes` commands.
int HeadlessPath_Command(const char *line, char *reply, size_t cap);
int HeadlessChanges_Command(const char *line, char *reply, size_t cap);

// The simulator's control loop calls these around step/press/touch.
// UntilBegin returns 0 when the command carries no `until`, 1 when a
// condition is armed, and -1 when the condition is invalid (`reply` then
// holds the refusal and no frame may run). UntilCheck reads the game and
// never changes it. UntilReply writes the `"until":{...}` member and disarms.
int HeadlessGame_UntilBegin(const char *line, char *reply, size_t cap);
int HeadlessGame_UntilCheck(void);
void HeadlessGame_UntilReply(char *out, size_t cap, int framesRun);

// Once per rendered lockstep frame. Samples only while a change report is
// being recorded.
void HeadlessGame_Frame(void);

// Recording hooks. Each one is a single test of a flag when nothing records.
struct String;
void HeadlessPlay_NoteText(const struct String *string);
void HeadlessPlay_NoteFlag(const void *varsFlags, int flagID, int value);
void HeadlessPlay_NoteVar(const unsigned short *var);

#ifdef __cplusplus
}
#endif

#endif
