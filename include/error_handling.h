#ifndef POKEPLATINUM_ERROR_HANDLING_H
#define POKEPLATINUM_ERROR_HANDLING_H

void ErrorHandling_AssertFail(const char *file, int line, const char *expr);
void ErrorHandling_ContentError(const char *asset, int id, const char *problem);

#endif // POKEPLATINUM_ERROR_HANDLING_H
