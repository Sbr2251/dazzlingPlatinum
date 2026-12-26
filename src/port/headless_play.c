// Wait conditions and change reports for the lockstep protocol
// (docs/headless_protocol.md). A tester should be able to say "step until
// you reach Jubilife" and "what did that battle change?" without writing a
// polling loop and a state differ of their own.
//
// Nothing here writes to the game. Sampling happens once per rendered frame
// while a report is being recorded or a condition is armed, and never at
// any other time, so an ordinary game and an unused-feature lockstep run
// behave exactly as they did before.
#include <nitro.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#include "constants/battle.h"
#include "constants/battle/condition.h"
#include "constants/charcode.h"
#include "constants/map_object.h"
#include "generated/pokemon_data_params.h"
#include "generated/vars_flags.h"
#include "headless_names.h"
#include "headless_play_internal.h"

#include "port/debug_field.h"
#include "port/headless_game.h"
#include "port/headless_play.h"

#include "bag.h"
#include "battle/battle_context.h"
#include "battle/battle_controller_player.h"
#include "battle/battle_system.h"
#include "field/field_system.h"
#include "field_task.h"
#include "map_object.h"
#include "party.h"
#include "player_avatar.h"
#include "pokemon.h"
#include "save_player.h"
#include "savedata.h"
#include "script_manager.h"
#include "sound.h"
#include "string_gf.h"
#include "trainer_info.h"
#include "unk_020655F4.h"
#include "vars_flags.h"

extern unsigned long long SIM_Headless_FrameCount(void);

// ---------------------------------------------------------------- JSON in

#define PLAY_JSON_NODES 256
#define PLAY_JSON_TEXT 8192

static PlayJson sJsonNodes[PLAY_JSON_NODES];
static int sJsonNodeCount;
static char sJsonText[PLAY_JSON_TEXT];
static size_t sJsonTextLen;
static const char *sJsonPtr;
static char sJsonError[160];

static PlayJson *JsonNew(PlayJsonType type)
{
    if (sJsonNodeCount >= PLAY_JSON_NODES) {
        snprintf(sJsonError, sizeof(sJsonError), "the command has too many pieces; send a smaller condition");
        return NULL;
    }
    PlayJson *node = &sJsonNodes[sJsonNodeCount++];
    memset(node, 0, sizeof(*node));
    node->type = type;
    return node;
}

static void JsonSkipSpace(void)
{
    while (*sJsonPtr == ' ' || *sJsonPtr == '\t' || *sJsonPtr == '\n' || *sJsonPtr == '\r') sJsonPtr++;
}

static const char *JsonReadString(void)
{
    if (*sJsonPtr != '"') {
        snprintf(sJsonError, sizeof(sJsonError), "expected a quoted string near '%.20s'", sJsonPtr);
        return NULL;
    }
    sJsonPtr++;
    size_t start = sJsonTextLen;
    while (*sJsonPtr && *sJsonPtr != '"') {
        char c = *sJsonPtr++;
        if (c == '\\' && *sJsonPtr) {
            char esc = *sJsonPtr++;
            if (esc == 'n') c = '\n';
            else if (esc == 't') c = '\t';
            else if (esc == 'r') c = '\r';
            else if (esc == 'u') {
                int code = 0;
                for (int i = 0; i < 4 && isxdigit((unsigned char)*sJsonPtr); i++) {
                    char h = *sJsonPtr++;
                    code = code * 16 + (isdigit((unsigned char)h) ? h - '0' : (tolower((unsigned char)h) - 'a' + 10));
                }
                c = code < 128 ? (char)code : '?';
            } else c = esc;
        }
        if (sJsonTextLen + 2 >= sizeof(sJsonText)) {
            snprintf(sJsonError, sizeof(sJsonError), "the command's strings are too long");
            return NULL;
        }
        sJsonText[sJsonTextLen++] = c;
    }
    if (*sJsonPtr != '"') {
        snprintf(sJsonError, sizeof(sJsonError), "a string never closes");
        return NULL;
    }
    sJsonPtr++;
    sJsonText[sJsonTextLen++] = 0;
    return sJsonText + start;
}

static PlayJson *JsonReadValue(void);

static PlayJson *JsonReadList(PlayJsonType type, char close)
{
    PlayJson *node = JsonNew(type);
    if (!node) return NULL;
    sJsonPtr++;   // [ or {
    JsonSkipSpace();
    PlayJson **tail = &node->child;
    if (*sJsonPtr == close) {
        sJsonPtr++;
        return node;
    }
    for (;;) {
        JsonSkipSpace();
        const char *key = NULL;
        if (type == PLAY_JSON_OBJ) {
            key = JsonReadString();
            if (!key) return NULL;
            JsonSkipSpace();
            if (*sJsonPtr != ':') {
                snprintf(sJsonError, sizeof(sJsonError), "expected ':' after \"%s\"", key);
                return NULL;
            }
            sJsonPtr++;
        }
        PlayJson *item = JsonReadValue();
        if (!item) return NULL;
        if (type == PLAY_JSON_OBJ) {
            // The key rides along in a wrapper, so a string member keeps both.
            PlayJson *member = JsonNew(PLAY_JSON_OBJ);
            if (!member) return NULL;
            member->str = key;
            member->child = item;
            item = member;
        }
        *tail = item;
        tail = &item->next;
        JsonSkipSpace();
        if (*sJsonPtr == ',') {
            sJsonPtr++;
            continue;
        }
        if (*sJsonPtr == close) {
            sJsonPtr++;
            return node;
        }
        snprintf(sJsonError, sizeof(sJsonError), "expected ',' or '%c' near '%.20s'", close, sJsonPtr);
        return NULL;
    }
}

static PlayJson *JsonReadValue(void)
{
    JsonSkipSpace();
    if (*sJsonPtr == '{') return JsonReadList(PLAY_JSON_OBJ, '}');
    if (*sJsonPtr == '[') return JsonReadList(PLAY_JSON_ARR, ']');
    if (*sJsonPtr == '"') {
        const char *text = JsonReadString();
        if (!text) return NULL;
        PlayJson *node = JsonNew(PLAY_JSON_STR);
        if (node) node->str = text;
        return node;
    }
    if (strncmp(sJsonPtr, "true", 4) == 0 || strncmp(sJsonPtr, "false", 5) == 0) {
        BOOL value = strncmp(sJsonPtr, "true", 4) == 0;
        sJsonPtr += value ? 4 : 5;
        PlayJson *node = JsonNew(PLAY_JSON_BOOL);
        if (node) node->num = value;
        return node;
    }
    if (strncmp(sJsonPtr, "null", 4) == 0) {
        sJsonPtr += 4;
        return JsonNew(PLAY_JSON_NULL);
    }
    char *end = NULL;
    long value = strtol(sJsonPtr, &end, 10);
    if (end == sJsonPtr) {
        snprintf(sJsonError, sizeof(sJsonError), "cannot read a value near '%.20s'", sJsonPtr);
        return NULL;
    }
    // Fractions never mean anything in these commands; skip one if it came.
    if (*end == '.') {
        end++;
        while (isdigit((unsigned char)*end)) end++;
    }
    sJsonPtr = end;
    PlayJson *node = JsonNew(PLAY_JSON_NUM);
    if (node) node->num = value;
    return node;
}

const PlayJson *PlayJson_Parse(const char *line, char *error, size_t errorCap)
{
    sJsonNodeCount = 0;
    sJsonTextLen = 0;
    sJsonError[0] = 0;
    sJsonPtr = line;
    PlayJson *root = JsonReadValue();
    if (!root) {
        snprintf(error, errorCap, "%s", sJsonError[0] ? sJsonError : "bad JSON");
        return NULL;
    }
    return root;
}

const PlayJson *PlayJson_Get(const PlayJson *obj, const char *key)
{
    if (!obj || obj->type != PLAY_JSON_OBJ) return NULL;
    for (const PlayJson *m = obj->child; m; m = m->next) {
        if (m->str && strcmp(m->str, key) == 0) return m->child;
    }
    return NULL;
}

const PlayJson *PlayJson_At(const PlayJson *arr, int index)
{
    if (!arr || arr->type != PLAY_JSON_ARR) return NULL;
    const PlayJson *item = arr->child;
    while (item && index > 0) {
        item = item->next;
        index--;
    }
    return item;
}

int PlayJson_Count(const PlayJson *value)
{
    int count = 0;
    if (value) {
        for (const PlayJson *m = value->child; m; m = m->next) count++;
    }
    return count;
}

BOOL PlayJson_IsStr(const PlayJson *value, const char **out)
{
    if (!value || value->type != PLAY_JSON_STR) return FALSE;
    if (out) *out = value->str;
    return TRUE;
}

BOOL PlayJson_IsNum(const PlayJson *value, long *out)
{
    if (!value || value->type != PLAY_JSON_NUM) return FALSE;
    if (out) *out = value->num;
    return TRUE;
}

BOOL PlayJson_IsBool(const PlayJson *value, BOOL *out)
{
    if (!value || value->type != PLAY_JSON_BOOL) return FALSE;
    if (out) *out = (BOOL)value->num;
    return TRUE;
}

// --------------------------------------------------------------- JSON out

void PlayOut_Init(PlayOut *out, char *buf, size_t cap)
{
    out->buf = buf;
    out->cap = cap;
    out->len = 0;
    out->dropped = 0;
    if (cap) buf[0] = 0;
}

BOOL PlayOut_Fits(const PlayOut *out, size_t bytes, size_t reserve)
{
    return out->len + bytes + reserve + 1 <= out->cap;
}

BOOL PlayOut_Put(PlayOut *out, const char *text)
{
    size_t n = strlen(text);
    if (!PlayOut_Fits(out, n, 0)) {
        out->dropped++;
        return FALSE;
    }
    memcpy(out->buf + out->len, text, n + 1);
    out->len += n;
    return TRUE;
}

BOOL PlayOut_Fmt(PlayOut *out, const char *fmt, ...)
{
    char piece[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(piece, sizeof(piece), fmt, ap);
    va_end(ap);
    return PlayOut_Put(out, piece);
}

BOOL PlayOut_Str(PlayOut *out, const char *text)
{
    char piece[1024];
    size_t len = 0;
    piece[len++] = '"';
    for (const unsigned char *p = (const unsigned char *)(text ? text : ""); *p && len + 8 < sizeof(piece); p++) {
        if (*p == '"' || *p == '\\') {
            piece[len++] = '\\';
            piece[len++] = (char)*p;
        } else if (*p == '\n') {
            piece[len++] = '\\';
            piece[len++] = 'n';
        } else if (*p == '\t') {
            piece[len++] = '\\';
            piece[len++] = 't';
        } else if (*p >= 0x20) {
            piece[len++] = (char)*p;
        }
    }
    piece[len++] = '"';
    piece[len] = 0;
    return PlayOut_Put(out, piece);
}

void PlayError(char *reply, size_t cap, const char *fmt, ...)
{
    char message[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(message, sizeof(message), fmt, ap);
    va_end(ap);
    PlayOut out;
    PlayOut_Init(&out, reply, cap);
    PlayOut_Fmt(&out, "{\"ok\":false,\"frame\":%llu,\"error\":", SIM_Headless_FrameCount());
    PlayOut_Str(&out, message);
    PlayOut_Put(&out, "}");
}

// ------------------------------------------------------------------- names

// Plain edit distance, capped: name tables run to a few thousand entries and
// this runs only on a refusal.
int PlayEditDistance(const char *a, const char *b)
{
    size_t la = strlen(a), lb = strlen(b);
    if (la > 96 || lb > 96) return 1000;
    int prev[97], cur[97];
    for (size_t j = 0; j <= lb; j++) prev[j] = (int)j;
    for (size_t i = 1; i <= la; i++) {
        cur[0] = (int)i;
        for (size_t j = 1; j <= lb; j++) {
            int cost = a[i - 1] == b[j - 1] ? 0 : 1;
            int best = prev[j] + 1;
            if (cur[j - 1] + 1 < best) best = cur[j - 1] + 1;
            if (prev[j - 1] + cost < best) best = prev[j - 1] + cost;
            cur[j] = best;
        }
        memcpy(prev, cur, sizeof(prev));
    }
    return prev[lb];
}

const HeadlessName *PlayLookup(const HeadlessName *table, int count, const char *name,
                               const char **closest)
{
    const HeadlessName *found = Headless_Lookup(table, count, name);
    if (found) return found;
    if (closest) {
        int best = 1000;
        *closest = NULL;
        for (int i = 0; i < count; i++) {
            int d = PlayEditDistance(name, table[i].name);
            if (d < best) {
                best = d;
                *closest = table[i].name;
            }
        }
    }
    return NULL;
}

const char *PlayClosestIn(const char *const *names, int count, const char *name)
{
    int best = 1000;
    const char *closest = NULL;
    for (int i = 0; i < count; i++) {
        int d = PlayEditDistance(name, names[i]);
        if (d < best) {
            best = d;
            closest = names[i];
        }
    }
    return closest;
}

// -------------------------------------------------------------------- text

static char DecodeChar(charcode_t c)
{
    if (c >= CHAR_0 && c <= CHAR_9) return (char)('0' + c - CHAR_0);
    if (c >= CHAR_A && c <= CHAR_Z) return (char)('A' + c - CHAR_A);
    if (c >= CHAR_a && c <= CHAR_z) return (char)('a' + c - CHAR_a);
    if (c >= CHAR_WIDE_0 && c <= CHAR_WIDE_9) return (char)('0' + c - CHAR_WIDE_0);
    if (c >= CHAR_WIDE_A && c <= CHAR_WIDE_Z) return (char)('A' + c - CHAR_WIDE_A);
    if (c >= CHAR_WIDE_a && c <= CHAR_WIDE_z) return (char)('a' + c - CHAR_WIDE_a);
    if (c == CHAR_SPACE || c == CHAR_WIDE_SPACE || c == CHAR_NUM_SPACE) return ' ';
    if (c == CHAR_CR) return '\n';
    if (c == CHAR_EXCLAMATION || c == CHAR_WIDE_EXCLAMATION) return '!';
    if (c == CHAR_QUESTION || c == CHAR_WIDE_QUESTION) return '?';
    if (c == CHAR_PERIOD) return '.';
    if (c == CHAR_COMMA) return ',';
    if (c == CHAR_SINGLE_QUOTE_OPEN || c == CHAR_SINGLE_QUOTE_CLOSE) return '\'';
    if (c == CHAR_DOUBLE_QUOTE_OPEN || c == CHAR_DOUBLE_QUOTE_CLOSE
        || c == CHAR_DOUBLE_QUOTE_CLOSE_INVERTED) return '"';
    if (c == CHAR_MINUS) return '-';
    if (c == CHAR_PLUS) return '+';
    if (c == CHAR_COLON) return ':';
    if (c == CHAR_SEMICOLON) return ';';
    if (c == CHAR_SLASH) return '/';
    if (c == CHAR_PAREN_OPEN) return '(';
    if (c == CHAR_PAREN_CLOSE) return ')';
    if (c == CHAR_EQUALS) return '=';
    if (c == CHAR_TILDE) return '~';
    if (c == CHAR_PERCENT) return '%';
    if (c == CHAR_AMPERSAND) return '&';
    if (c == CHAR_ASTERISK) return '*';
    if (c == CHAR_HASH) return '#';
    if (c == CHAR_AT_SIGN) return '@';
    if (c == CHAR_POKEDOLLARS) return '$';
    if (c == CHAR_e_ACUTE || c == CHAR_E_ACUTE) return 'e';
    return 0;   // icons, accents and spacing carry no words
}

int PlayDecodeString(const String *string, char *out, size_t cap)
{
    size_t len = 0;
    if (!string || !cap) {
        if (cap) out[0] = 0;
        return 0;
    }
    for (u32 i = 0; i < string->size && i < 1024 && len + 4 < cap; i++) {
        charcode_t c = string->data[i];
        if (c == CHAR_EOS) break;
        if (c == CHAR_ELLIPSIS) {
            memcpy(out + len, "...", 3);
            len += 3;
        } else if (c == 0xFFFE) {
            // A format tag: the tag, its kind, an argument count, the arguments.
            if (i + 2 < string->size) i += 2 + string->data[i + 2];
        } else if (c == CHAR_CONTROL_CLEAR || c == CHAR_CONTROL_SCROLL) {
            if (len && out[len - 1] != '\n') out[len++] = '\n';
        } else {
            char decoded = DecodeChar(c);
            if (decoded) out[len++] = decoded;
        }
    }
    while (len && (out[len - 1] == ' ' || out[len - 1] == '\n')) len--;
    size_t start = 0;
    while (start < len && (out[start] == ' ' || out[start] == '\n')) start++;
    if (start) {
        memmove(out, out + start, len - start);
        len -= start;
    }
    out[len] = 0;
    return (int)len;
}

ScriptManager *PlayRunningScript(FieldSystem *field)
{
    return ScriptManager_GetRunning(field);
}

static BOOL ContainsNoCase(const char *haystack, const char *needle)
{
    size_t n = strlen(needle);
    if (!n) return TRUE;
    for (const char *p = haystack; *p; p++) {
        size_t i = 0;
        while (i < n && p[i] && tolower((unsigned char)p[i]) == tolower((unsigned char)needle[i])) i++;
        if (i == n) return TRUE;
    }
    return FALSE;
}

// ------------------------------------------------------------ text capture
// The printer is the one place every word the game shows passes through:
// dialogue, signs, battle messages, menus and shops alike. A line that is
// drawn and gone again between two commands still lands here, which polling
// the message box never managed. Identical lines fold into a count, because
// a menu redraws its labels every time the cursor moves.

#define PLAY_TEXTS 256
#define PLAY_TEXT_LEN 240

typedef struct {
    char text[PLAY_TEXT_LEN];
    int count;
} PlayText;

typedef struct {
    PlayText items[PLAY_TEXTS];
    int count;
    int dropped;
} PlayTexts;

static void TextsAdd(PlayTexts *texts, const char *text)
{
    for (int i = 0; i < texts->count; i++) {
        if (strcmp(texts->items[i].text, text) == 0) {
            texts->items[i].count++;
            return;
        }
    }
    if (texts->count >= PLAY_TEXTS) {
        texts->dropped++;
        return;
    }
    snprintf(texts->items[texts->count].text, PLAY_TEXT_LEN, "%s", text);
    texts->items[texts->count].count = 1;
    texts->count++;
}

// ---------------------------------------------------------- wait conditions
// A small fixed set, checked every frame while one command runs. The reply
// names the parts that were true, so a tester reading a timeout can see how
// close the game came.

typedef enum {
    COND_ALL, COND_ANY, COND_NOT,
    COND_SCRIPT_FINISHED, COND_SCRIPT_RUNNING, COND_PLAYER_FREE,
    COND_MESSAGE_WAITING, COND_IN_BATTLE, COND_BATTLE_WAITING,
    COND_TEXT, COND_MAP, COND_TILE, COND_AREA, COND_VAR, COND_FLAG,
    COND_ITEM, COND_OBJECT, COND_MUSIC
} CondKind;

#define PLAY_CONDS 64

typedef struct {
    CondKind kind;
    int child, next;          // indices, or -1
    int id;                   // map, var, flag, item, music, local id
    int a, b, c, d;           // tile or area
    long value;
    int op;                   // 0 ==, 1 !=, 2 >, 3 >=, 4 <, 5 <=
    BOOL wanted;              // flag value, object exists
    char name[160];
} PlayCond;

static PlayCond sConds[PLAY_CONDS];
static int sCondCount;
static BOOL sCondArmed;
static int sCondRoot;
static PlayTexts sCondTexts;
static char sCondError[512];

static const char *const kBareConds[] = {
    "script_finished", "script_running", "player_free", "message_waiting",
    "in_battle", "battle_waiting"
};
static const char *const kCondKeys[] = {
    "all", "any", "not", "text_contains", "map", "tile", "area", "var",
    "flag", "item", "object", "object_gone", "music",
    "script_finished", "script_running", "player_free", "message_waiting",
    "in_battle", "battle_waiting"
};

static int CondNew(CondKind kind)
{
    if (sCondCount >= PLAY_CONDS) {
        snprintf(sCondError, sizeof(sCondError), "the condition has too many parts (at most %d)", PLAY_CONDS);
        return -1;
    }
    int index = sCondCount++;
    memset(&sConds[index], 0, sizeof(sConds[index]));
    sConds[index].kind = kind;
    sConds[index].child = -1;
    sConds[index].next = -1;
    sConds[index].wanted = TRUE;
    return index;
}

static BOOL CondOp(const PlayJson *obj, int fallback, int *op)
{
    *op = fallback;
    const PlayJson *value = PlayJson_Get(obj, "op");
    if (!value) return TRUE;
    const char *text;
    if (!PlayJson_IsStr(value, &text)) {
        snprintf(sCondError, sizeof(sCondError), "\"op\" wants one of ==, !=, >, >=, <, <=");
        return FALSE;
    }
    static const char *const ops[] = { "==", "!=", ">", ">=", "<", "<=", "=", "eq", "ne", "gt", "ge", "lt", "le" };
    static const int mapped[] = { 0, 1, 2, 3, 4, 5, 0, 0, 1, 2, 3, 4, 5 };
    for (int i = 0; i < 13; i++) {
        if (strcmp(text, ops[i]) == 0) {
            *op = mapped[i];
            return TRUE;
        }
    }
    snprintf(sCondError, sizeof(sCondError), "unknown \"op\" \"%s\"; use one of ==, !=, >, >=, <, <=", text);
    return FALSE;
}

static BOOL Compare(long actual, int op, long wanted)
{
    switch (op) {
    case 0: return actual == wanted;
    case 1: return actual != wanted;
    case 2: return actual > wanted;
    case 3: return actual >= wanted;
    case 4: return actual < wanted;
    default: return actual <= wanted;
    }
}

static const char *OpText(int op)
{
    static const char *const ops[] = { "==", "!=", ">", ">=", "<", "<=" };
    return ops[op];
}

// Names are checked when the condition is armed, never during the wait: a
// typo should refuse at once instead of waiting out the whole budget.
static BOOL CondName(const PlayJson *value, const HeadlessName *table, int count,
                     const char *what, PlayCond *cond)
{
    const char *name;
    if (PlayJson_IsNum(value, &(long){0})) {
        cond->id = (int)value->num;
        const char *known = Headless_NameOf(table, count, cond->id);
        snprintf(cond->name, sizeof(cond->name), "%s", known ? known : "?");
        return TRUE;
    }
    if (!PlayJson_IsStr(value, &name)) {
        snprintf(sCondError, sizeof(sCondError), "\"%s\" wants a name", what);
        return FALSE;
    }
    const char *closest = NULL;
    const HeadlessName *found = PlayLookup(table, count, name, &closest);
    if (!found) {
        snprintf(sCondError, sizeof(sCondError), "unknown %s \"%s\"; the closest valid name is \"%s\"",
                 what, name, closest ? closest : "?");
        return FALSE;
    }
    cond->id = found->id;
    snprintf(cond->name, sizeof(cond->name), "%s", found->name);
    return TRUE;
}

static int CondParse(const PlayJson *value);

static int CondParseList(const PlayJson *list, CondKind kind, const char *what)
{
    if (!list || list->type != PLAY_JSON_ARR || !list->child) {
        snprintf(sCondError, sizeof(sCondError), "\"%s\" wants a list of conditions", what);
        return -1;
    }
    int index = CondNew(kind);
    if (index < 0) return -1;
    int tail = -1;
    for (const PlayJson *item = list->child; item; item = item->next) {
        int child = CondParse(item);
        if (child < 0) return -1;
        if (tail < 0) sConds[index].child = child;
        else sConds[tail].next = child;
        tail = child;
    }
    return index;
}

static int CondParse(const PlayJson *value)
{
    const char *bare;
    if (PlayJson_IsStr(value, &bare)) {
        static const CondKind kinds[] = {
            COND_SCRIPT_FINISHED, COND_SCRIPT_RUNNING, COND_PLAYER_FREE,
            COND_MESSAGE_WAITING, COND_IN_BATTLE, COND_BATTLE_WAITING
        };
        for (int i = 0; i < 6; i++) {
            if (strcmp(bare, kBareConds[i]) == 0) return CondNew(kinds[i]);
        }
        snprintf(sCondError, sizeof(sCondError),
                 "unknown condition \"%s\"; the closest valid one is \"%s\"",
                 bare, PlayClosestIn(kCondKeys, (int)(sizeof(kCondKeys) / sizeof(kCondKeys[0])), bare));
        return -1;
    }
    if (!value || value->type != PLAY_JSON_OBJ || !value->child) {
        snprintf(sCondError, sizeof(sCondError),
                 "a condition is a name like \"player_free\" or an object like {\"map\":\"MAP_HEADER_JUBILIFE_CITY\"}");
        return -1;
    }
    // One condition per object, with "op"/"value"/"exists" as its details.
    // Reading {"map":..., "flag":...} as either one silently would be worse
    // than saying so.
    const char *key = NULL;
    const PlayJson *body = NULL;
    for (const PlayJson *m = value->child; m; m = m->next) {
        if (strcmp(m->str, "op") == 0 || strcmp(m->str, "value") == 0
            || strcmp(m->str, "exists") == 0 || strcmp(m->str, "count") == 0) continue;
        if (key) {
            snprintf(sCondError, sizeof(sCondError),
                     "one condition holds \"%s\" and \"%s\"; put them under \"all\" or \"any\"", key, m->str);
            return -1;
        }
        key = m->str;
        body = m->child;
    }
    if (!key) {
        snprintf(sCondError, sizeof(sCondError), "the condition object names nothing to wait for");
        return -1;
    }
    if (strcmp(key, "all") == 0) return CondParseList(body, COND_ALL, "all");
    if (strcmp(key, "any") == 0) return CondParseList(body, COND_ANY, "any");
    if (strcmp(key, "not") == 0) {
        int index = CondNew(COND_NOT);
        if (index < 0) return -1;
        int child = CondParse(body);
        if (child < 0) return -1;
        sConds[index].child = child;
        return index;
    }
    for (int i = 0; i < 6; i++) {
        if (strcmp(key, kBareConds[i]) == 0) {
            // {"in_battle":false} reads naturally, so it means what it says.
            BOOL wanted = TRUE;
            PlayJson_IsBool(body, &wanted);
            int inner = CondParse(&(PlayJson){ .type = PLAY_JSON_STR, .str = kBareConds[i] });
            if (inner < 0 || wanted) return inner;
            int index = CondNew(COND_NOT);
            if (index >= 0) sConds[index].child = inner;
            return index;
        }
    }
    long number;
    if (strcmp(key, "text_contains") == 0 || strcmp(key, "text") == 0) {
        const char *text;
        if (!PlayJson_IsStr(body, &text) || !text[0]) {
            snprintf(sCondError, sizeof(sCondError), "\"text_contains\" wants the words to look for");
            return -1;
        }
        int index = CondNew(COND_TEXT);
        if (index >= 0) snprintf(sConds[index].name, sizeof(sConds[index].name), "%s", text);
        return index;
    }
    if (strcmp(key, "map") == 0) {
        int index = CondNew(COND_MAP);
        if (index < 0 || !CondName(body, kHeadlessMapHeaders, kHeadlessMapHeadersCount, "map", &sConds[index])) return -1;
        return index;
    }
    if (strcmp(key, "tile") == 0 || strcmp(key, "area") == 0) {
        BOOL area = strcmp(key, "area") == 0;
        int want = area ? 4 : 2;
        long parts[4];
        for (int i = 0; i < want; i++) {
            if (!PlayJson_IsNum(PlayJson_At(body, i), &parts[i])) {
                snprintf(sCondError, sizeof(sCondError), "\"%s\" wants %s", key,
                         area ? "[x0,z0,x1,z1]" : "[x,z]");
                return -1;
            }
        }
        int index = CondNew(area ? COND_AREA : COND_TILE);
        if (index < 0) return -1;
        sConds[index].a = (int)parts[0];
        sConds[index].b = (int)parts[1];
        if (area) {
            sConds[index].c = (int)parts[2];
            sConds[index].d = (int)parts[3];
            if (sConds[index].c < sConds[index].a) { int t = sConds[index].a; sConds[index].a = sConds[index].c; sConds[index].c = t; }
            if (sConds[index].d < sConds[index].b) { int t = sConds[index].b; sConds[index].b = sConds[index].d; sConds[index].d = t; }
        }
        return index;
    }
    if (strcmp(key, "var") == 0 || strcmp(key, "item") == 0) {
        BOOL isVar = strcmp(key, "var") == 0;
        int index = CondNew(isVar ? COND_VAR : COND_ITEM);
        if (index < 0) return -1;
        if (!CondName(body, isVar ? kHeadlessVars : kHeadlessItems,
                      isVar ? kHeadlessVarsCount : kHeadlessItemsCount, key, &sConds[index])) return -1;
        const PlayJson *wanted = PlayJson_Get(value, "value");
        if (!wanted) wanted = PlayJson_Get(value, "count");
        if (PlayJson_IsNum(wanted, &number)) sConds[index].value = number;
        else if (isVar) {
            snprintf(sCondError, sizeof(sCondError),
                     "\"var\" needs a \"value\", as in {\"var\":\"%s\",\"op\":\">=\",\"value\":31}", sConds[index].name);
            return -1;
        } else sConds[index].value = 1;
        if (!CondOp(value, isVar ? 0 : 3, &sConds[index].op)) return -1;
        return index;
    }
    if (strcmp(key, "flag") == 0) {
        int index = CondNew(COND_FLAG);
        if (index < 0 || !CondName(body, kHeadlessFlags, kHeadlessFlagsCount, "flag", &sConds[index])) return -1;
        if (sConds[index].id < 0 || sConds[index].id >= NUM_FLAGS) {
            snprintf(sCondError, sizeof(sCondError), "flag \"%s\" has no storage in the save", sConds[index].name);
            return -1;
        }
        BOOL wanted = TRUE;
        if (PlayJson_IsBool(PlayJson_Get(value, "value"), &wanted)) sConds[index].wanted = wanted;
        return index;
    }
    if (strcmp(key, "object") == 0 || strcmp(key, "object_gone") == 0) {
        int index = CondNew(COND_OBJECT);
        if (index < 0) return -1;
        sConds[index].wanted = strcmp(key, "object") == 0;
        BOOL wanted;
        if (PlayJson_IsBool(PlayJson_Get(value, "exists"), &wanted)) sConds[index].wanted = wanted;
        const char *name;
        if (PlayJson_IsNum(body, &number)) {
            sConds[index].id = (int)number;
            snprintf(sConds[index].name, sizeof(sConds[index].name), "%ld", number);
            return index;
        }
        if (!PlayJson_IsStr(body, &name)) {
            snprintf(sCondError, sizeof(sCondError), "\"object\" wants a LOCALID name or a local id");
            return -1;
        }
        // Local ids belong to a map, so the name is resolved on every check;
        // here it only has to be a name some map uses.
        BOOL known = FALSE;
        const char *closest = NULL;
        int best = 1000;
        for (int i = 0; i < kHeadlessLocalsCount; i++) {
            if (strcmp(kHeadlessLocals[i].name, name) == 0) { known = TRUE; break; }
            int d = PlayEditDistance(name, kHeadlessLocals[i].name);
            if (d < best) { best = d; closest = kHeadlessLocals[i].name; }
        }
        if (!known) {
            snprintf(sCondError, sizeof(sCondError), "unknown object \"%s\"; the closest valid name is \"%s\"",
                     name, closest ? closest : "?");
            return -1;
        }
        sConds[index].id = -1;
        snprintf(sConds[index].name, sizeof(sConds[index].name), "%s", name);
        return index;
    }
    if (strcmp(key, "music") == 0) {
        int index = CondNew(COND_MUSIC);
        if (index < 0) return -1;
        const char *name;
        char trimmed[160];
        if (PlayJson_IsStr(body, &name)) {
            // The sound constants carry an _sseq suffix the archive index
            // does not, and both spellings turn up in scripts.
            snprintf(trimmed, sizeof(trimmed), "%s", name);
            size_t n = strlen(trimmed);
            if (n > 5 && strcmp(trimmed + n - 5, "_sseq") == 0) trimmed[n - 5] = 0;
            PlayJson fake = { .type = PLAY_JSON_STR, .str = trimmed };
            if (!CondName(&fake, kHeadlessMusic, kHeadlessMusicCount, "music", &sConds[index])) return -1;
        } else if (!CondName(body, kHeadlessMusic, kHeadlessMusicCount, "music", &sConds[index])) return -1;
        return index;
    }
    snprintf(sCondError, sizeof(sCondError), "unknown condition \"%s\"; the closest valid one is \"%s\"",
             key, PlayClosestIn(kCondKeys, (int)(sizeof(kCondKeys) / sizeof(kCondKeys[0])), key));
    return -1;
}

static BOOL InField(FieldSystem *field)
{
    return field && field->playerAvatar && field->location
        && !Headless_GetBattleSystem() && FieldSystem_IsRunningFieldMap(field);
}

static BOOL MessageWaiting(FieldSystem *field)
{
    ScriptManager *script = PlayRunningScript(field);
    if (script && script->isMsgBoxOpen) return TRUE;
    return field && field->signpost && field->signpost->active;
}

static BOOL TextOnScreen(FieldSystem *field, const char *needle)
{
    // What the game has drawn since this command began, plus the message
    // that is still open. A label drawn before the command is in VRAM only,
    // and this does not pretend to read it back.
    for (int i = 0; i < sCondTexts.count; i++) {
        if (ContainsNoCase(sCondTexts.items[i].text, needle)) return TRUE;
    }
    ScriptManager *script = PlayRunningScript(field);
    if (script && script->isMsgBoxOpen && script->msgBuf) {
        char text[512];
        PlayDecodeString(script->msgBuf, text, sizeof(text));
        return ContainsNoCase(text, needle);
    }
    return FALSE;
}

static BOOL ObjectExists(FieldSystem *field, const PlayCond *cond)
{
    if (!field || !field->mapObjMan || !field->location) return FALSE;
    int localId = cond->id;
    if (localId < 0) {
        for (int i = 0; i < kHeadlessLocalsCount; i++) {
            if (kHeadlessLocals[i].mapHeader == field->location->mapHeaderID
                && strcmp(kHeadlessLocals[i].name, cond->name) == 0) {
                localId = kHeadlessLocals[i].localId;
                break;
            }
        }
        if (localId < 0) return FALSE;
    }
    MapObject *obj = NULL;
    int idx = 0;
    while (MapObjectMan_FindObjectWithStatus(field->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
        if ((int)MapObject_GetLocalID(obj) == localId
            && !MapObject_CheckStatusFlag(obj, MAP_OBJ_STATUS_AUTO_BORDER_CLONE)) return TRUE;
    }
    return FALSE;
}

static long VarValue(FieldSystem *field, int id)
{
    SaveData *save = SaveData_Ptr();
    if (id >= SCRIPT_LOCAL_VARS_START) {
        ScriptManager *script = PlayRunningScript(field);
        int at = id - SCRIPT_LOCAL_VARS_START;
        if (!script || at < 0 || at >= SCRIPT_DATA_MAX - SCRIPT_DATA_START) return -1;
        return script->data[at];
    }
    if (!save || id < VARS_START || id >= VARS_END) return -1;
    return SaveData_GetVarsFlags(save)->vars[id - VARS_START];
}

static BOOL CondTrue(int index)
{
    const PlayCond *cond = &sConds[index];
    FieldSystem *field = DEBUG_GetFieldSystem();
    BattleSystem *battle = Headless_GetBattleSystem();
    SaveData *save = SaveData_Ptr();
    switch (cond->kind) {
    case COND_ALL:
        for (int c = cond->child; c >= 0; c = sConds[c].next) if (!CondTrue(c)) return FALSE;
        return TRUE;
    case COND_ANY:
        for (int c = cond->child; c >= 0; c = sConds[c].next) if (CondTrue(c)) return TRUE;
        return FALSE;
    case COND_NOT:
        return !CondTrue(cond->child);
    case COND_SCRIPT_FINISHED:
        return !ScriptManager_IsScriptRunning(field);
    case COND_SCRIPT_RUNNING:
        return ScriptManager_IsScriptRunning(field);
    case COND_PLAYER_FREE: {
        if (!InField(field) || field->task != NULL || MessageWaiting(field)) return FALSE;
        MapObject *player = PlayerAvatar_GetMapObject(field->playerAvatar);
        // The game's own "ready for the next input" check. MapObject_IsMoving
        // isn't enough: the grid tile changes when a step is queued, several
        // frames before the sprite arrives, so a wait built on it ends with
        // the player still mid-stride.
        return LocalMapObj_IsAnimationSet(player)
            && !MapObject_CheckStatus(player, MAP_OBJ_STATUS_START_JUMP | MAP_OBJ_STATUS_END_JUMP);
    }
    case COND_MESSAGE_WAITING:
        return MessageWaiting(field);
    case COND_IN_BATTLE:
        return battle != NULL;
    case COND_BATTLE_WAITING: {
        BattleContext *ctx = battle ? BattleSystem_GetBattleContext(battle) : NULL;
        return ctx && ctx->command == BATTLE_CONTROL_COMMAND_SELECTION_INPUT;
    }
    case COND_TEXT:
        return TextOnScreen(field, cond->name);
    case COND_MAP:
        return InField(field) && field->location->mapHeaderID == cond->id;
    case COND_TILE:
        return InField(field) && PlayerAvatar_GetXPos(field->playerAvatar) == cond->a
            && PlayerAvatar_GetZPos(field->playerAvatar) == cond->b;
    case COND_AREA: {
        if (!InField(field)) return FALSE;
        int x = PlayerAvatar_GetXPos(field->playerAvatar);
        int z = PlayerAvatar_GetZPos(field->playerAvatar);
        return x >= cond->a && x <= cond->c && z >= cond->b && z <= cond->d;
    }
    case COND_VAR:
        return Compare(VarValue(field, cond->id), cond->op, cond->value);
    case COND_FLAG:
        return save && VarsFlags_CheckFlag(SaveData_GetVarsFlags(save), (u16)cond->id) == cond->wanted;
    case COND_ITEM:
        return save && Compare(Bag_GetItemQuantity(SaveData_GetBag(save), (u16)cond->id, HEAP_ID_SYSTEM),
                               cond->op, cond->value);
    case COND_OBJECT:
        return ObjectExists(field, cond) == cond->wanted;
    case COND_MUSIC:
        return (int)Sound_GetCurrentBGM() == cond->id;
    }
    return FALSE;
}

static void CondDescribe(const PlayCond *cond, char *out, size_t cap)
{
    switch (cond->kind) {
    case COND_SCRIPT_FINISHED: snprintf(out, cap, "script_finished"); return;
    case COND_SCRIPT_RUNNING: snprintf(out, cap, "script_running"); return;
    case COND_PLAYER_FREE: snprintf(out, cap, "player_free"); return;
    case COND_MESSAGE_WAITING: snprintf(out, cap, "message_waiting"); return;
    case COND_IN_BATTLE: snprintf(out, cap, "in_battle"); return;
    case COND_BATTLE_WAITING: snprintf(out, cap, "battle_waiting"); return;
    case COND_TEXT: snprintf(out, cap, "text_contains %s", cond->name); return;
    case COND_MAP: snprintf(out, cap, "map=%s", cond->name); return;
    case COND_TILE: snprintf(out, cap, "tile=%d,%d", cond->a, cond->b); return;
    case COND_AREA: snprintf(out, cap, "area=%d,%d..%d,%d", cond->a, cond->b, cond->c, cond->d); return;
    case COND_VAR: snprintf(out, cap, "%s%s%ld", cond->name, OpText(cond->op), cond->value); return;
    case COND_FLAG: snprintf(out, cap, "%s=%s", cond->name, cond->wanted ? "true" : "false"); return;
    case COND_ITEM: snprintf(out, cap, "%s%s%ld", cond->name, OpText(cond->op), cond->value); return;
    case COND_OBJECT: snprintf(out, cap, "%s %s", cond->wanted ? "object" : "object_gone", cond->name); return;
    case COND_MUSIC: snprintf(out, cap, "music=%s", cond->name); return;
    default: snprintf(out, cap, "?"); return;
    }
}

// The leaves that held, in the order they were written. A `not` reports its
// leaf with the negation attached, and only when the negation is what held.
static void CondTrueParts(int index, BOOL negated, PlayOut *out, int *emitted)
{
    const PlayCond *cond = &sConds[index];
    if (cond->kind == COND_ALL || cond->kind == COND_ANY) {
        for (int c = cond->child; c >= 0; c = sConds[c].next) CondTrueParts(c, negated, out, emitted);
        return;
    }
    if (cond->kind == COND_NOT) {
        CondTrueParts(cond->child, !negated, out, emitted);
        return;
    }
    if (CondTrue(index) == negated) return;
    char text[224];
    CondDescribe(cond, text, sizeof(text));
    if (!PlayOut_Fits(out, strlen(text) + 16, 32)) {
        out->dropped++;
        return;
    }
    PlayOut_Fmt(out, "%s", *emitted ? "," : "");
    if (negated) {
        char wrapped[240];
        snprintf(wrapped, sizeof(wrapped), "not %s", text);
        PlayOut_Str(out, wrapped);
    } else {
        PlayOut_Str(out, text);
    }
    (*emitted)++;
}

int HeadlessGame_UntilBegin(const char *line, char *reply, size_t cap)
{
    sCondArmed = FALSE;
    if (!strstr(line, "\"until\"")) return 0;
    char error[192] = "";
    const PlayJson *root = PlayJson_Parse(line, error, sizeof(error));
    if (!root) {
        PlayError(reply, cap, "bad command JSON: %s", error);
        return -1;
    }
    const PlayJson *until = PlayJson_Get(root, "until");
    if (!until || until->type == PLAY_JSON_NULL) return 0;
    sCondCount = 0;
    sCondError[0] = 0;
    memset(&sCondTexts, 0, sizeof(sCondTexts));
    sCondRoot = CondParse(until);
    if (sCondRoot < 0) {
        PlayError(reply, cap, "%s", sCondError[0] ? sCondError : "bad condition");
        return -1;
    }
    sCondArmed = TRUE;
    return 1;
}

int HeadlessGame_UntilCheck(void)
{
    return sCondArmed && CondTrue(sCondRoot);
}

void HeadlessGame_UntilReply(char *out, size_t cap, int framesRun)
{
    PlayOut o;
    PlayOut_Init(&o, out, cap);
    BOOL met = sCondArmed && CondTrue(sCondRoot);
    PlayOut_Fmt(&o, "\"until\":{\"met\":%s,\"frames\":%d,\"reason\":\"%s\",\"true_parts\":[",
                met ? "true" : "false", framesRun, met ? "met" : "timeout");
    int emitted = 0;
    if (sCondArmed) CondTrueParts(sCondRoot, FALSE, &o, &emitted);
    PlayOut_Fmt(&o, "],\"truncated\":%s}", o.dropped ? "true" : "false");
    sCondArmed = FALSE;
}

// ----------------------------------------------------------- change reports
// Recorders stack, so the summary a whole `do` line prints and the dialogue
// one verb inside it collected don't fight over a single slot. Each recorder
// keeps its own starting snapshot and its own trail.

#define PLAY_RECORDERS 4
#define PLAY_ITEMS 1024
#define PLAY_OBJECTS 128
#define PLAY_TRAIL 8
#define PLAY_BATTLES 16

typedef struct {
    u32 personality;
    u16 species;
    u8 level;
    u16 hp, maxHp;
    u32 status;
    u16 held;
    u16 moves[4];
    u32 exp;
} PlayMon;

typedef struct {
    int map, localId, x, z;
    unsigned gfx;
} PlayObject;

typedef struct {
    BOOL valid;
    VarsFlags varsFlags;
    u16 items[PLAY_ITEMS];
    u32 money;
    int badges;
    PlayMon party[MAX_PARTY_SIZE];
    int partyCount;
    int map, x, z, dir;
    BOOL inField;
    int music;
    PlayObject objects[PLAY_OBJECTS];
    int objectCount;
} PlaySnapshot;

typedef struct {
    u32 type;
    int trainer;
    int turns;
    int result;
    BOOL finished;
    int species[MAX_BATTLERS];
    int levels[MAX_BATTLERS];
} PlayBattle;

typedef struct {
    int id;
    BOOL active;
    BOOL everything;
    unsigned long long startFrame;
    PlaySnapshot start;
    VarsFlags lastSeen;
    // The trail is what keeps a variable that rose and fell again from
    // vanishing: up to PLAY_TRAIL values each, then a count of the rest.
    u16 varTrail[NUM_VARS][PLAY_TRAIL];
    u8 varTrailLen[NUM_VARS];
    u8 varTrailExtra[NUM_VARS];
    u8 flagToggles[NUM_FLAGS];
    PlayTexts texts;
    PlayBattle battles[PLAY_BATTLES];
    int battleCount;
    int battlesDropped;
    void *liveBattle;
    int musicTrail[32];
    int musicCount;
} PlayRecorder;

static PlayRecorder sRecorders[PLAY_RECORDERS];
static int sRecorderDepth;
static int sNextRecorderId = 1;

static void TakeSnapshot(PlaySnapshot *snap)
{
    memset(snap, 0, sizeof(*snap));
    snap->map = -1;
    snap->music = (int)Sound_GetCurrentBGM();
    SaveData *save = SaveData_Ptr();
    if (!save) return;
    snap->valid = TRUE;
    snap->varsFlags = *SaveData_GetVarsFlags(save);
    // The bag's own slots, summed by item: asking Bag_GetItemQuantity about
    // every item id would load the item table once per pocket.
    Bag *bag = SaveData_GetBag(save);
    const BagItem *pockets = bag->items;
    int slots = (int)((sizeof(Bag) - sizeof(u32)) / sizeof(BagItem));
    for (int i = 0; i < slots; i++) {
        if (pockets[i].item && pockets[i].item < PLAY_ITEMS) {
            snap->items[pockets[i].item] += pockets[i].quantity;
        }
    }
    TrainerInfo *info = SaveData_GetTrainerInfo(save);
    snap->money = info ? TrainerInfo_Money(info) : 0;
    snap->badges = info ? info->badgeMask : 0;
    Party *party = SaveData_GetParty(save);
    snap->partyCount = party ? Party_GetCurrentCount(party) : 0;
    if (snap->partyCount > MAX_PARTY_SIZE) snap->partyCount = MAX_PARTY_SIZE;
    for (int i = 0; i < snap->partyCount; i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
        if (!mon) continue;
        PlayMon *out = &snap->party[i];
        out->personality = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);
        out->species = (u16)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);
        out->level = (u8)Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL);
        out->hp = (u16)Pokemon_GetValue(mon, MON_DATA_HP, NULL);
        out->maxHp = (u16)Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL);
        out->status = Pokemon_GetValue(mon, MON_DATA_STATUS, NULL);
        out->held = (u16)Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);
        out->exp = Pokemon_GetValue(mon, MON_DATA_EXPERIENCE, NULL);
        for (int m = 0; m < 4; m++) out->moves[m] = (u16)Pokemon_GetValue(mon, MON_DATA_MOVE1 + m, NULL);
    }
    FieldSystem *field = DEBUG_GetFieldSystem();
    if (field && field->location) {
        snap->map = field->location->mapHeaderID;
        if (field->playerAvatar) {
            snap->x = PlayerAvatar_GetXPos(field->playerAvatar);
            snap->z = PlayerAvatar_GetZPos(field->playerAvatar);
            snap->dir = PlayerAvatar_GetFacingDir(field->playerAvatar);
            snap->inField = !Headless_GetBattleSystem();
        }
        if (field->mapObjMan) {
            MapObject *obj = NULL;
            int idx = 0;
            while (MapObjectMan_FindObjectWithStatus(field->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
                if (MapObject_CheckStatusFlag(obj, MAP_OBJ_STATUS_AUTO_BORDER_CLONE)) continue;
                if (field->playerAvatar && obj == PlayerAvatar_GetMapObject(field->playerAvatar)) continue;
                if (snap->objectCount >= PLAY_OBJECTS) break;
                PlayObject *out = &snap->objects[snap->objectCount++];
                out->map = MapObject_GetMapHeaderID(obj);
                out->localId = (int)MapObject_GetLocalID(obj);
                out->x = MapObject_GetX(obj);
                out->z = MapObject_GetZ(obj);
                out->gfx = (unsigned)MapObject_GetGraphicsID(obj);
            }
        }
    }
}

static void NoteVarValue(PlayRecorder *rec, int index, u16 value)
{
    if (index < 0 || index >= NUM_VARS) return;
    if (rec->lastSeen.vars[index] == value) return;
    rec->lastSeen.vars[index] = value;
    if (rec->varTrailLen[index] < PLAY_TRAIL) rec->varTrail[index][rec->varTrailLen[index]++] = value;
    else if (rec->varTrailExtra[index] < 255) rec->varTrailExtra[index]++;
}

static void NoteFlagValue(PlayRecorder *rec, int id, BOOL value)
{
    if (id < 0 || id >= NUM_FLAGS) return;
    BOOL before = (rec->lastSeen.flags[id / 8] >> (id % 8)) & 1;
    if (before == value) return;
    if (value) rec->lastSeen.flags[id / 8] |= (u8)(1 << (id % 8));
    else rec->lastSeen.flags[id / 8] &= (u8)~(1 << (id % 8));
    if (rec->flagToggles[id] < 255) rec->flagToggles[id]++;
}

void HeadlessPlay_NoteText(const String *string)
{
    if (!sRecorderDepth && !sCondArmed) return;
    char text[PLAY_TEXT_LEN];
    if (!PlayDecodeString(string, text, sizeof(text))) return;
    for (int i = 0; i < sRecorderDepth; i++) TextsAdd(&sRecorders[i].texts, text);
    if (sCondArmed) TextsAdd(&sCondTexts, text);
}

void HeadlessPlay_NoteFlag(const void *varsFlags, int flagID, int value)
{
    if (!sRecorderDepth) return;
    SaveData *save = SaveData_Ptr();
    if (!save || varsFlags != SaveData_GetVarsFlags(save)) return;
    for (int i = 0; i < sRecorderDepth; i++) NoteFlagValue(&sRecorders[i], flagID, value != 0);
}

void HeadlessPlay_NoteVar(const unsigned short *var)
{
    if (!sRecorderDepth || !var) return;
    SaveData *save = SaveData_Ptr();
    if (!save) return;
    const u16 *vars = SaveData_GetVarsFlags(save)->vars;
    if (var < vars || var >= vars + NUM_VARS) return;
    for (int i = 0; i < sRecorderDepth; i++) NoteVarValue(&sRecorders[i], (int)(var - vars), *var);
}

static void SampleBattle(PlayRecorder *rec)
{
    BattleSystem *battle = Headless_GetBattleSystem();
    if (!battle) {
        if (rec->liveBattle && rec->battleCount) rec->battles[rec->battleCount - 1].finished = TRUE;
        rec->liveBattle = NULL;
        return;
    }
    if (rec->liveBattle != battle) {
        rec->liveBattle = battle;
        if (rec->battleCount >= PLAY_BATTLES) {
            rec->battlesDropped++;
            return;
        }
        PlayBattle *out = &rec->battles[rec->battleCount++];
        memset(out, 0, sizeof(*out));
        out->type = BattleSystem_GetBattleType(battle);
        out->trainer = -1;
    }
    if (!rec->battleCount) return;
    PlayBattle *out = &rec->battles[rec->battleCount - 1];
    if (out->finished) return;
    BattleContext *ctx = BattleSystem_GetBattleContext(battle);
    if (ctx) {
        out->turns = ctx->totalTurns;
        int max = BattleSystem_GetMaxBattlers(battle);
        if (max > MAX_BATTLERS) max = MAX_BATTLERS;
        for (int i = 0; i < max; i++) {
            if (ctx->battleMons[i].species) {
                out->species[i] = ctx->battleMons[i].species;
                out->levels[i] = ctx->battleMons[i].level;
            }
        }
    }
    if (out->type & BATTLE_TYPE_TRAINER) out->trainer = Battler_GetTrainerID(battle, 1);
    int result = BattleSystem_GetResultMask(battle);
    // The flee-wait bits are the battle still deciding, not an outcome.
    if (result & ~(BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT)) out->result = result;
}

void HeadlessGame_Frame(void)
{
    if (!sRecorderDepth) return;
    SaveData *save = SaveData_Ptr();
    int music = (int)Sound_GetCurrentBGM();
    for (int r = 0; r < sRecorderDepth; r++) {
        PlayRecorder *rec = &sRecorders[r];
        if (save) {
            // The hooks catch script variables and every flag the moment
            // they move; this pass catches the C code that writes a
            // variable through a pointer, which no hook can see.
            const VarsFlags *now = SaveData_GetVarsFlags(save);
            for (int i = 0; i < NUM_VARS; i++) NoteVarValue(rec, i, now->vars[i]);
            for (int i = 0; i < NUM_FLAGS / 8; i++) {
                int diff = now->flags[i] ^ rec->lastSeen.flags[i];
                for (int bit = 0; diff && bit < 8; bit++) {
                    if (diff & (1 << bit)) NoteFlagValue(rec, i * 8 + bit, (now->flags[i] >> bit) & 1);
                }
            }
        }
        if (rec->musicCount == 0 || rec->musicTrail[rec->musicCount - 1] != music) {
            if (rec->musicCount < 32) rec->musicTrail[rec->musicCount++] = music;
        }
        SampleBattle(rec);
    }
}

// What changes by itself. A report that listed the friendship step counter
// and the map-local scratch a zone load just cleared would bury the one line
// the tester came for, so these stay out unless the caller asks for
// everything. The Eterna flower clock is story, not a clock, and stays in.
static BOOL NoisyVar(int id)
{
    if (id >= MAP_LOCAL_VARS_START && id <= MAP_LOCAL_VARS_END) return TRUE;
    if (id >= OBJ_GFX_VARS_START && id < OBJ_GFX_VARS_START + 16) return TRUE;
    switch (id) {
    case VAR_VS_SEEKER_STEP_COUNT:
    case VAR_VS_SEEKER_BATTERY_LEVEL:
    case VAR_AMITY_SQUARE_STEP_COUNT:
    case VAR_FRIENDSHIP_INCREMENT_STEP_COUNTER:
    case VAR_CINE_CITY_PENDING:
    case VAR_DAILY_RANDOM_LEVEL:
    case VAR_RANDOM_INTERVIEW_QUESTION:
    case VAR_RANDOM_BATTLEGROUND_MESSAGE:
    case VAR_RANDOM_SURVIVAL_AREA_RIVAL_MESSAGE:
    case VAR_NEWS_PRESS_DEADLINE:
    case VAR_LOTTERY_TRAINER_ID_LOW_HALF:
    case VAR_LOTTERY_TRAINER_ID_HIGH_HALF:
    case VAR_RESORT_VILLA_VISITOR:
    case VAR_RESORT_VILLA_VISITOR_MESSAGE_NUM:
        return TRUE;
    default:
        return FALSE;
    }
}

static const char *NameOr(const HeadlessName *table, int count, int id, const char *fallback)
{
    const char *name = Headless_NameOf(table, count, id);
    return name ? name : fallback;
}

static void OutPlace(PlayOut *out, const PlaySnapshot *snap)
{
    PlayOut_Fmt(out, "{\"map\":\"%s\",\"map_id\":%d,\"x\":%d,\"z\":%d,\"dir\":\"%s\",\"in_field\":%s}",
                NameOr(kHeadlessMapHeaders, kHeadlessMapHeadersCount, snap->map, "MAP_HEADER_?"),
                snap->map, snap->x, snap->z,
                NameOr(kHeadlessDirs, kHeadlessDirsCount, snap->dir, "DIR_NONE"),
                snap->inField ? "true" : "false");
}

static const char *StatusName(u32 status)
{
    if (status & MON_CONDITION_SLEEP) return "sleep";
    if (status & MON_CONDITION_TOXIC) return "badly_poisoned";
    if (status & MON_CONDITION_POISON) return "poisoned";
    if (status & MON_CONDITION_BURN) return "burned";
    if (status & MON_CONDITION_FREEZE) return "frozen";
    if (status & MON_CONDITION_PARALYSIS) return "paralyzed";
    return "none";
}

static void OutMon(PlayOut *out, const PlayMon *mon)
{
    PlayOut_Fmt(out, "{\"species\":\"%s\",\"level\":%d,\"hp\":%d,\"max_hp\":%d,\"status\":\"%s\","
                     "\"held_item\":\"%s\",\"exp\":%u,\"moves\":[",
                NameOr(kHeadlessSpecies, kHeadlessSpeciesCount, mon->species, "SPECIES_?"),
                mon->level, mon->hp, mon->maxHp, StatusName(mon->status),
                NameOr(kHeadlessItems, kHeadlessItemsCount, mon->held, "ITEM_NONE"), mon->exp);
    for (int m = 0; m < 4; m++) {
        PlayOut_Fmt(out, "%s\"%s\"", m ? "," : "",
                    NameOr(kHeadlessMoves, kHeadlessMovesCount, mon->moves[m], "MOVE_NONE"));
    }
    PlayOut_Put(out, "]}");
}

static BOOL MonSame(const PlayMon *a, const PlayMon *b)
{
    // Experience alone moves after every battle; the level it buys is the
    // part a tester reads, so exp rides along only when something else did.
    return a->species == b->species && a->level == b->level && a->hp == b->hp
        && a->maxHp == b->maxHp && a->status == b->status && a->held == b->held
        && memcmp(a->moves, b->moves, sizeof(a->moves)) == 0;
}

static const char *BattleResultName(int result)
{
    int plain = result & ~(BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT);
    if (plain == BATTLE_RESULT_WIN) return "won";
    if (plain == BATTLE_RESULT_LOSE) return "lost";
    if (plain == BATTLE_RESULT_DRAW) return "draw";
    if (plain == BATTLE_RESULT_CAPTURED_MON) return "caught";
    if (plain == BATTLE_RESULT_PLAYER_FLED) return "fled";
    if (plain == BATTLE_RESULT_ENEMY_FLED) return "enemy_fled";
    return "unfinished";
}

// One section at a time, each entry checked against what is left. Story
// comes first and scenery last, so a report that has to be cut loses the
// people who wandered rather than the variable that advanced.
static void ReportChanges(PlayRecorder *rec, char *reply, size_t cap)
{
    PlaySnapshot now;
    TakeSnapshot(&now);
    PlaySnapshot *was = &rec->start;
    PlayOut out;
    PlayOut_Init(&out, reply, cap);
    int omittedVars = 0, omittedFlags = 0, omittedItems = 0, omittedTexts = 0, omittedObjects = 0;
    PlayOut_Fmt(&out, "{\"ok\":true,\"frame\":%llu,\"frames\":%llu,\"everything\":%s,\"changes\":{",
                SIM_Headless_FrameCount(), SIM_Headless_FrameCount() - rec->startFrame,
                rec->everything ? "true" : "false");

    PlayOut_Put(&out, "\"vars\":[");
    int emitted = 0;
    for (int i = 0; i < NUM_VARS; i++) {
        int id = VARS_START + i;
        if (!rec->everything && NoisyVar(id)) continue;
        if (!rec->varTrailLen[i] && was->varsFlags.vars[i] == now.varsFlags.vars[i]) continue;
        char piece[512];
        int n = snprintf(piece, sizeof(piece), "%s{\"name\":\"%s\",\"from\":%d,\"to\":%d",
                         emitted ? "," : "",
                         NameOr(kHeadlessVars, kHeadlessVarsCount, id, "VAR_?"),
                         was->varsFlags.vars[i], now.varsFlags.vars[i]);
        if (rec->varTrailLen[i] > 1 || (rec->varTrailLen[i] && was->varsFlags.vars[i] == now.varsFlags.vars[i])) {
            n += snprintf(piece + n, sizeof(piece) - n, ",\"trail\":[");
            for (int t = 0; t < rec->varTrailLen[i]; t++) {
                n += snprintf(piece + n, sizeof(piece) - n, "%s%d", t ? "," : "", rec->varTrail[i][t]);
            }
            n += snprintf(piece + n, sizeof(piece) - n, "]");
            if (was->varsFlags.vars[i] == now.varsFlags.vars[i]) {
                n += snprintf(piece + n, sizeof(piece) - n, ",\"undone\":true");
            }
            if (rec->varTrailExtra[i]) {
                n += snprintf(piece + n, sizeof(piece) - n, ",\"more_changes\":%d", rec->varTrailExtra[i]);
            }
        }
        snprintf(piece + n, sizeof(piece) - n, "}");
        if (!PlayOut_Fits(&out, strlen(piece), 1200)) { omittedVars++; continue; }
        PlayOut_Put(&out, piece);
        emitted++;
    }
    PlayOut_Put(&out, "],\"flags\":[");
    emitted = 0;
    for (int id = 1; id < NUM_FLAGS; id++) {
        if (!rec->everything && id >= MAP_LOCAL_FLAGS_START && id <= MAP_LOCAL_FLAGS_END) continue;
        if (!rec->flagToggles[id]) continue;
        BOOL before = (was->varsFlags.flags[id / 8] >> (id % 8)) & 1;
        BOOL after = (now.varsFlags.flags[id / 8] >> (id % 8)) & 1;
        char piece[384];
        snprintf(piece, sizeof(piece), "%s{\"name\":\"%s\",\"from\":%s,\"to\":%s%s%s}",
                 emitted ? "," : "", NameOr(kHeadlessFlags, kHeadlessFlagsCount, id, "FLAG_?"),
                 before ? "true" : "false", after ? "true" : "false",
                 rec->flagToggles[id] > 1 ? ",\"toggles\":" : "",
                 "");
        if (rec->flagToggles[id] > 1) {
            size_t n = strlen(piece) - 1;
            snprintf(piece + n, sizeof(piece) - n, "%d%s}", rec->flagToggles[id],
                     before == after ? ",\"undone\":true" : "");
        }
        if (!PlayOut_Fits(&out, strlen(piece), 1100)) { omittedFlags++; continue; }
        PlayOut_Put(&out, piece);
        emitted++;
    }
    PlayOut_Put(&out, "],\"items\":[");
    emitted = 0;
    for (int id = 1; id < PLAY_ITEMS; id++) {
        if (was->items[id] == now.items[id]) continue;
        char piece[256];
        snprintf(piece, sizeof(piece), "%s{\"name\":\"%s\",\"from\":%d,\"to\":%d}",
                 emitted ? "," : "", NameOr(kHeadlessItems, kHeadlessItemsCount, id, "ITEM_?"),
                 was->items[id], now.items[id]);
        if (!PlayOut_Fits(&out, strlen(piece), 1000)) { omittedItems++; continue; }
        PlayOut_Put(&out, piece);
        emitted++;
    }
    PlayOut_Put(&out, "]");
    if (was->money != now.money) {
        PlayOut_Fmt(&out, ",\"money\":{\"from\":%u,\"to\":%u}", was->money, now.money);
    }
    if (was->badges != now.badges) {
        PlayOut_Put(&out, ",\"badges\":[");
        emitted = 0;
        for (int i = 0; i < 8; i++) {
            if (((was->badges ^ now.badges) >> i) & 1) {
                PlayOut_Fmt(&out, "%s{\"name\":\"%s\",\"earned\":%s}", emitted ? "," : "",
                            NameOr(kHeadlessBadges, kHeadlessBadgesCount, i, "BADGE_?"),
                            ((now.badges >> i) & 1) ? "true" : "false");
                emitted++;
            }
        }
        PlayOut_Put(&out, "]");
    }
    PlayOut_Put(&out, ",\"party\":[");
    emitted = 0;
    // A Pokemon is itself across a reorder, so identity comes before slot.
    for (int i = 0; i < now.partyCount; i++) {
        int before = -1;
        for (int j = 0; j < was->partyCount; j++) {
            if (was->party[j].personality == now.party[i].personality
                && was->party[j].species) { before = j; break; }
        }
        if (before >= 0 && before == i && MonSame(&was->party[before], &now.party[i])
            && !(rec->everything && was->party[before].exp != now.party[i].exp)) continue;
        if (!PlayOut_Fits(&out, 720, 900)) break;
        PlayOut_Fmt(&out, "%s{\"slot\":%d,\"change\":\"%s\"", emitted ? "," : "", i,
                    before < 0 ? "joined" : (before != i ? "moved" : "changed"));
        if (before >= 0) {
            PlayOut_Fmt(&out, ",\"from_slot\":%d,\"from\":", before);
            OutMon(&out, &was->party[before]);
        }
        PlayOut_Put(&out, ",\"to\":");
        OutMon(&out, &now.party[i]);
        PlayOut_Put(&out, "}");
        emitted++;
    }
    for (int j = 0; j < was->partyCount; j++) {
        BOOL still = FALSE;
        for (int i = 0; i < now.partyCount; i++) {
            if (now.party[i].personality == was->party[j].personality) still = TRUE;
        }
        if (still || !PlayOut_Fits(&out, 400, 900)) continue;
        PlayOut_Fmt(&out, "%s{\"slot\":%d,\"change\":\"left\",\"from\":", emitted ? "," : "", j);
        OutMon(&out, &was->party[j]);
        PlayOut_Put(&out, "}");
        emitted++;
    }
    PlayOut_Put(&out, "],\"battles\":[");
    for (int i = 0; i < rec->battleCount; i++) {
        PlayBattle *b = &rec->battles[i];
        if (!PlayOut_Fits(&out, 420, 800)) break;
        PlayOut_Fmt(&out, "%s{\"kind\":\"%s\",\"trainer_id\":%d,\"trainer\":\"%s\",\"turns\":%d,\"result\":\"%s\",\"finished\":%s,\"battlers\":[",
                    i ? "," : "", (b->type & BATTLE_TYPE_TRAINER) ? "trainer" : "wild",
                    b->trainer,
                    b->trainer > 0 ? NameOr(kHeadlessTrainers, kHeadlessTrainersCount, b->trainer, "TRAINER_?") : "",
                    b->turns, BattleResultName(b->result), b->finished ? "true" : "false");
        int shown = 0;
        for (int k = 0; k < MAX_BATTLERS; k++) {
            if (!b->species[k]) continue;
            PlayOut_Fmt(&out, "%s{\"battler\":%d,\"species\":\"%s\",\"level\":%d}", shown ? "," : "", k,
                        NameOr(kHeadlessSpecies, kHeadlessSpeciesCount, b->species[k], "SPECIES_?"),
                        b->levels[k]);
            shown++;
        }
        PlayOut_Put(&out, "]}");
    }
    PlayOut_Put(&out, "],\"place\":{\"from\":");
    OutPlace(&out, was);
    PlayOut_Put(&out, ",\"to\":");
    OutPlace(&out, &now);
    PlayOut_Put(&out, "},\"music\":[");
    for (int i = 0; rec->musicCount > 1 && i < rec->musicCount; i++) {
        if (!PlayOut_Fits(&out, 80, 700)) break;
        PlayOut_Fmt(&out, "%s\"%s\"", i ? "," : "",
                    NameOr(kHeadlessMusic, kHeadlessMusicCount, rec->musicTrail[i], "SEQ_NONE"));
    }
    PlayOut_Put(&out, "],\"texts\":[");
    emitted = 0;
    for (int i = 0; i < rec->texts.count; i++) {
        if (!PlayOut_Fits(&out, strlen(rec->texts.items[i].text) + 40, 420)) { omittedTexts++; continue; }
        PlayOut_Fmt(&out, "%s", emitted ? "," : "");
        if (rec->texts.items[i].count > 1) {
            PlayOut_Put(&out, "{\"text\":");
            PlayOut_Str(&out, rec->texts.items[i].text);
            PlayOut_Fmt(&out, ",\"count\":%d}", rec->texts.items[i].count);
        } else {
            PlayOut_Str(&out, rec->texts.items[i].text);
        }
        emitted++;
    }
    PlayOut_Put(&out, "],\"objects\":[");
    emitted = 0;
    for (int pass = 0; pass < 2; pass++) {
        const PlaySnapshot *from = pass ? &now : was;
        const PlaySnapshot *to = pass ? was : &now;
        for (int i = 0; i < from->objectCount; i++) {
            const PlayObject *obj = &from->objects[i];
            const PlayObject *other = NULL;
            for (int j = 0; j < to->objectCount; j++) {
                if (to->objects[j].map == obj->map && to->objects[j].localId == obj->localId
                    && to->objects[j].gfx == obj->gfx) {
                    other = &to->objects[j];
                    break;
                }
            }
            const char *change = NULL;
            if (!pass && !other) change = "left";
            else if (!pass && (other->x != obj->x || other->z != obj->z)) change = "moved";
            else if (pass && !other) change = "appeared";
            if (!change) continue;
            const char *name = NULL;
            for (int k = 0; k < kHeadlessLocalsCount; k++) {
                if (kHeadlessLocals[k].mapHeader == obj->map && kHeadlessLocals[k].localId == obj->localId) {
                    name = kHeadlessLocals[k].name;
                    break;
                }
            }
            char piece[384];
            if (other && !pass) {
                snprintf(piece, sizeof(piece),
                         "%s{\"name\":\"%s\",\"localid\":%d,\"map\":\"%s\",\"change\":\"%s\",\"from\":[%d,%d],\"to\":[%d,%d]}",
                         emitted ? "," : "", name ? name : "", obj->localId,
                         NameOr(kHeadlessMapHeaders, kHeadlessMapHeadersCount, obj->map, "MAP_HEADER_?"),
                         change, obj->x, obj->z, other->x, other->z);
            } else {
                snprintf(piece, sizeof(piece),
                         "%s{\"name\":\"%s\",\"localid\":%d,\"map\":\"%s\",\"change\":\"%s\",\"at\":[%d,%d]}",
                         emitted ? "," : "", name ? name : "", obj->localId,
                         NameOr(kHeadlessMapHeaders, kHeadlessMapHeadersCount, obj->map, "MAP_HEADER_?"),
                         change, obj->x, obj->z);
            }
            if (!PlayOut_Fits(&out, strlen(piece), 300)) { omittedObjects++; continue; }
            PlayOut_Put(&out, piece);
            emitted++;
        }
    }
    int omitted = omittedVars + omittedFlags + omittedItems + omittedTexts + omittedObjects
        + rec->texts.dropped + rec->battlesDropped;
    PlayOut_Fmt(&out, "]},\"truncated\":%s,\"omitted\":{\"vars\":%d,\"flags\":%d,\"items\":%d,"
                      "\"texts\":%d,\"objects\":%d,\"battles\":%d}}",
                omitted || out.dropped ? "true" : "false", omittedVars, omittedFlags, omittedItems,
                omittedTexts + rec->texts.dropped, omittedObjects, rec->battlesDropped);
}

int HeadlessChanges_Command(const char *line, char *reply, size_t cap)
{
    char error[192] = "";
    const PlayJson *root = PlayJson_Parse(line, error, sizeof(error));
    if (!root) {
        PlayError(reply, cap, "bad command JSON: %s", error);
        return 1;
    }
    const char *action = NULL;
    if (!PlayJson_IsStr(PlayJson_Get(root, "action"), &action)) {
        PlayError(reply, cap, "changes needs \"action\":\"begin\" or \"report\"");
        return 1;
    }
    if (strcmp(action, "begin") == 0) {
        if (sRecorderDepth >= PLAY_RECORDERS) {
            PlayError(reply, cap, "%d reports are already recording; report one before beginning another",
                      PLAY_RECORDERS);
            return 1;
        }
        PlayRecorder *rec = &sRecorders[sRecorderDepth];
        memset(rec, 0, sizeof(*rec));
        rec->id = sNextRecorderId++;
        rec->active = TRUE;
        BOOL everything = FALSE;
        PlayJson_IsBool(PlayJson_Get(root, "everything"), &everything);
        rec->everything = everything;
        rec->startFrame = SIM_Headless_FrameCount();
        TakeSnapshot(&rec->start);
        rec->lastSeen = rec->start.varsFlags;
        rec->musicTrail[0] = rec->start.music;
        rec->musicCount = 1;
        sRecorderDepth++;
        // A message already open was drawn before the recording began, and
        // a reader starting here still has to be told what it says.
        ScriptManager *script = PlayRunningScript(DEBUG_GetFieldSystem());
        if (script && script->isMsgBoxOpen && script->msgBuf) {
            char text[PLAY_TEXT_LEN];
            if (PlayDecodeString(script->msgBuf, text, sizeof(text))) TextsAdd(&rec->texts, text);
        }
        // A battle already running belongs in the report too.
        SampleBattle(rec);
        snprintf(reply, cap, "{\"ok\":true,\"frame\":%llu,\"recording\":%d,\"id\":%d}",
                 SIM_Headless_FrameCount(), sRecorderDepth, rec->id);
        return 1;
    }
    if (strcmp(action, "report") == 0 || strcmp(action, "peek") == 0) {
        if (!sRecorderDepth) {
            PlayError(reply, cap, "nothing is recording; send {\"cmd\":\"changes\",\"action\":\"begin\"} first");
            return 1;
        }
        long wanted = 0;
        BOOL hasId = PlayJson_IsNum(PlayJson_Get(root, "id"), &wanted);
        int at = sRecorderDepth - 1;
        if (hasId) {
            at = -1;
            for (int i = 0; i < sRecorderDepth; i++) if (sRecorders[i].id == wanted) at = i;
            if (at < 0) {
                PlayError(reply, cap, "recording %ld isn't open; it was already reported or cancelled", wanted);
                return 1;
            }
            if (strcmp(action, "report") == 0 && at != sRecorderDepth - 1) {
                // Ending an outer recording would silently take the inner
                // one with it, which is the verb that began it to decide.
                PlayError(reply, cap, "recording %ld isn't the newest one; report or cancel recording %d first",
                          wanted, sRecorders[sRecorderDepth - 1].id);
                return 1;
            }
        }
        // Settle the last frame's sampling before reading it back.
        HeadlessGame_Frame();
        ReportChanges(&sRecorders[at], reply, cap);
        if (strcmp(action, "report") == 0) sRecorderDepth--;
        return 1;
    }
    if (strcmp(action, "cancel") == 0) {
        long wanted = 0;
        if (PlayJson_IsNum(PlayJson_Get(root, "id"), &wanted)) {
            if (!sRecorderDepth || sRecorders[sRecorderDepth - 1].id != wanted) {
                PlayError(reply, cap, "recording %ld isn't the newest one, so cancel won't touch another verb's recording", wanted);
                return 1;
            }
        }
        if (sRecorderDepth) sRecorderDepth--;
        snprintf(reply, cap, "{\"ok\":true,\"frame\":%llu,\"recording\":%d}",
                 SIM_Headless_FrameCount(), sRecorderDepth);
        return 1;
    }
    PlayError(reply, cap, "unknown changes action \"%s\"; use begin, report, peek or cancel", action);
    return 1;
}
