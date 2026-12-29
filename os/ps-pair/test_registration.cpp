// SPDX-License-Identifier: MIT
// Test-only link partner. No network, and never included in the OS binary.
#include <chiaki/regist.h>
#include <cstring>

extern "C" ChiakiErrorCode chiaki_regist_start(ChiakiRegist *, ChiakiLog *,
    const ChiakiRegistInfo *info, ChiakiRegistCb callback, void *user)
{
    if (info->pin != 123456 || info->broadcast || info->psn_online_id ||
        info->psn_account_id[0] != 1 || info->psn_account_id[7] != 8)
        return CHIAKI_ERR_INVALID_DATA;
    ChiakiRegisteredHost host{};
    host.target = info->target;
    host.server_mac[0] = 2;
    host.server_mac[5] = chiaki_target_is_ps5(host.target) ? 5 : 4;
    std::strcpy(host.server_nickname, "Wohnzimmer");
    std::memset(host.rp_key, 0x41, sizeof(host.rp_key));
    std::memset(host.rp_regist_key, 0x42, sizeof(host.rp_regist_key));
    ChiakiRegistEvent event{CHIAKI_REGIST_EVENT_TYPE_FINISHED_SUCCESS, &host};
    callback(&event, user);
    return CHIAKI_ERR_SUCCESS;
}

extern "C" void chiaki_regist_fini(ChiakiRegist *) {}
