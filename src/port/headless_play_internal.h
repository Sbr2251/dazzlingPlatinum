#ifndef HEADLESS_PLAY_INTERNAL_H
#define HEADLESS_PLAY_INTERNAL_H

// Shared plumbing for headless_play.c and headless_path.c: a small JSON
// reader, a reply builder that never overruns the 16 KB protocol buffer, and
// name lookup with a closest-match suggestion for refusals.

#include <nitro.h>
#include <stddef.h>

#include "headless_names.h"

// ---------------------------------------------------------------- JSON in
// Conditions and route targets nest, so these commands need a real reader
// rather than the flat key scans the older handlers use. One command is
// parsed at a time into a fixed pool; a command too large for it is refused.

typedef enum PlayJsonType {
    PLAY_JSON_NULL,
    PLAY_JSON_BOOL,
    PLAY_JSON_NUM,
    PLAY_JSON_STR,
    PLAY_JSON_ARR,
    PLAY_JSON_OBJ
} PlayJsonType;

typedef struct PlayJson {
    PlayJsonType type;
    long num;
    const char *str;          // string value, or member key for object children
    struct PlayJson *child;   // first member / element
    struct PlayJson *next;
} PlayJson;

// Parses one command line. Returns NULL and fills `error` on bad JSON.
const PlayJson *PlayJson_Parse(const char *line, char *error, size_t errorCap);
const PlayJson *PlayJson_Get(const PlayJson *obj, const char *key);
const PlayJson *PlayJson_At(const PlayJson *arr, int index);
int PlayJson_Count(const PlayJson *value);
BOOL PlayJson_IsStr(const PlayJson *value, const char **out);
BOOL PlayJson_IsNum(const PlayJson *value, long *out);
BOOL PlayJson_IsBool(const PlayJson *value, BOOL *out);

// --------------------------------------------------------------- JSON out
// Appends are atomic: a piece that would not fit is dropped whole and
// counted, so the caller can close the object honestly with "truncated".

typedef struct PlayOut {
    char *buf;
    size_t cap;
    size_t len;
    int dropped;
} PlayOut;

void PlayOut_Init(PlayOut *out, char *buf, size_t cap);
// TRUE when `bytes` more characters fit with `reserve` still to spare.
BOOL PlayOut_Fits(const PlayOut *out, size_t bytes, size_t reserve);
BOOL PlayOut_Put(PlayOut *out, const char *text);
BOOL PlayOut_Fmt(PlayOut *out, const char *fmt, ...);
BOOL PlayOut_Str(PlayOut *out, const char *text);   // quoted and escaped
void PlayError(char *reply, size_t cap, const char *fmt, ...);

// ------------------------------------------------------------------- names
// Exact lookup, plus the closest valid name for a refusal. A tester that
// mistypes VAR_ARC2_PROGRES should read the right spelling, not "unknown".
const HeadlessName *PlayLookup(const HeadlessName *table, int count, const char *name,
                               const char **closest);
int PlayEditDistance(const char *a, const char *b);
const char *PlayClosestIn(const char *const *names, int count, const char *name);

// Decodes game text into plain ASCII, collapsing control codes. Returns the
// length written, without the terminator.
struct String;
int PlayDecodeString(const struct String *string, char *out, size_t cap);

// The field's running script, if any, through the task chain.
struct ScriptManager;
struct FieldSystem_t;
struct ScriptManager *PlayRunningScript(struct FieldSystem_t *field);

#endif
