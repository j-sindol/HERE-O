#include "node_sync.h"

static uint16_t s_sequence = 0;

void node_sync_reset(void)
{
    s_sequence = 0;
}

uint16_t node_sync_next_sequence(void)
{
    return s_sequence++;
}
