// SPDX-License-Identifier: MIT
#pragma once
#include "libretro.h"

// A single cartridge, worker and EGL context live in the private :retro process.
// The UI thread never calls into a core.
enum Platform { PSX, PS2, N64 };
enum Operation { FLUSH_RAM, SAVE_STATE, LOAD_STATE, RESET_GAME };
enum { COVER_W = 384, COVER_H = 288, AUDIO_FRAMES = 8192 };

const char *player_open(enum Platform platform, const char *library, const char *game,
                        const char *system, const char *save);
void player_close(void);
bool player_run(unsigned buttons, const int16_t axes[4]);
size_t player_audio(int16_t *out, size_t frames);
bool player_operation(int operation);
double player_fps(void);
int player_rate(void);

bool video_start(bool require_es32);
bool video_request(struct retro_hw_render_callback *request);
bool video_ready(const struct retro_game_geometry *geometry);
void video_feed(const void *data, unsigned width, unsigned height, size_t pitch);
void video_format(enum retro_pixel_format format);
void video_aspect(float aspect);
bool video_target(void *window);
bool video_present(void);
bool video_cover(uint32_t *argb);
void video_release(void);
void video_stop(void);
