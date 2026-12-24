#ifndef PORT_SAVEDATA_UPGRADE_H
#define PORT_SAVEDATA_UPGRADE_H

#include <nitro/types.h>

enum {
    PCPORT_SAVE_ABSENT,
    PCPORT_SAVE_UPGRADED,
    PCPORT_SAVE_REFUSED,
};

int PCPORT_ProcessSaveDataUpgrades(void);

#endif
