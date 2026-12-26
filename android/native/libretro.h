/*!
 * libretro.h is a simple API that allows for the creation of games and emulators.
 *
 * @file libretro.h
 * @version 1
 * @author libretro
 * @copyright Copyright (C) 2010-2024 The RetroArch team
 *
 * @paragraph LICENSE
 * The following license statement only applies to this libretro API header (libretro.h).
 *
 * Copyright (C) 2010-2024 The RetroArch team
 *
 * Permission is hereby granted, free of charge,
 * to any person obtaining a copy of this software and associated documentation files (the "Software"),
 * to deal in the Software without restriction, including without limitation the rights to
 * use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software,
 * and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
 * IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
 * WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 */
// Upstream RetroArch 15e0e7e28f6d797d3953cb8dcb230a3f04eadf8e
// libretro-common/include/libretro.h, explanatory block comments removed.
#ifndef LIBRETRO_H__
#define LIBRETRO_H__
#include <stdint.h>
#include <stddef.h>
#include <limits.h>
#ifdef __cplusplus
extern "C" {
#endif
#ifndef __cplusplus
#if defined(_MSC_VER) && _MSC_VER < 1800 && !defined(SN_TARGET_PS3)
#define bool unsigned char
#define true 1
#define false 0
#else
#include <stdbool.h>
#endif
#endif
#ifndef RETRO_CALLCONV
#  if defined(__GNUC__) && defined(__i386__) && !defined(__x86_64__)
#    define RETRO_CALLCONV __attribute__((cdecl))
#  elif defined(_MSC_VER) && defined(_M_X86) && !defined(_M_X64)
#    define RETRO_CALLCONV __cdecl
#  else
#    define RETRO_CALLCONV
#  endif
#endif
#ifndef RETRO_API
#  if defined(_WIN32) || defined(__CYGWIN__) || defined(__MINGW32__)
#    ifdef RETRO_IMPORT_SYMBOLS
#      ifdef __GNUC__
#        define RETRO_API RETRO_CALLCONV __attribute__((__dllimport__))
#      else
#        define RETRO_API RETRO_CALLCONV __declspec(dllimport)
#      endif
#    else
#      ifdef __GNUC__
#        define RETRO_API RETRO_CALLCONV __attribute__((__dllexport__))
#      else
#        define RETRO_API RETRO_CALLCONV __declspec(dllexport)
#      endif
#    endif
#  else
#      if defined(__GNUC__) && __GNUC__ >= 4
#        define RETRO_API RETRO_CALLCONV __attribute__((__visibility__("default")))
#      elif defined(__GNUC__) && __GNUC__ == 2 && __GNUC_MINOR__ < 8 && defined(__i386__)
#        define RETRO_API
#      else
#        define RETRO_API RETRO_CALLCONV
#      endif
#  endif
#endif
#define RETRO_API_VERSION         1
#define RETRO_DEVICE_TYPE_SHIFT         8
#define RETRO_DEVICE_MASK               ((1 << RETRO_DEVICE_TYPE_SHIFT) - 1)
#define RETRO_DEVICE_SUBCLASS(base, id) (((id + 1) << RETRO_DEVICE_TYPE_SHIFT) | base)
#define RETRO_DEVICE_NONE         0
#define RETRO_DEVICE_JOYPAD       1
#define RETRO_DEVICE_MOUSE        2
#define RETRO_DEVICE_KEYBOARD     3
#define RETRO_DEVICE_LIGHTGUN     4
#define RETRO_DEVICE_ANALOG       5
#define RETRO_DEVICE_POINTER      6
#define RETRO_DEVICE_TOUCHPAD     7
#define RETRO_DEVICE_ID_JOYPAD_B        0
#define RETRO_DEVICE_ID_JOYPAD_Y        1
#define RETRO_DEVICE_ID_JOYPAD_SELECT   2
#define RETRO_DEVICE_ID_JOYPAD_START    3
#define RETRO_DEVICE_ID_JOYPAD_UP       4
#define RETRO_DEVICE_ID_JOYPAD_DOWN     5
#define RETRO_DEVICE_ID_JOYPAD_LEFT     6
#define RETRO_DEVICE_ID_JOYPAD_RIGHT    7
#define RETRO_DEVICE_ID_JOYPAD_A        8
#define RETRO_DEVICE_ID_JOYPAD_X        9
#define RETRO_DEVICE_ID_JOYPAD_L       10
#define RETRO_DEVICE_ID_JOYPAD_R       11
#define RETRO_DEVICE_ID_JOYPAD_L2      12
#define RETRO_DEVICE_ID_JOYPAD_R2      13
#define RETRO_DEVICE_ID_JOYPAD_L3      14
#define RETRO_DEVICE_ID_JOYPAD_R3      15
#define RETRO_DEVICE_ID_JOYPAD_MASK    256
#define RETRO_DEVICE_INDEX_ANALOG_LEFT       0
#define RETRO_DEVICE_INDEX_ANALOG_RIGHT      1
#define RETRO_DEVICE_INDEX_ANALOG_BUTTON     2
#define RETRO_DEVICE_ID_ANALOG_X             0
#define RETRO_DEVICE_ID_ANALOG_Y             1
#define RETRO_DEVICE_ID_MOUSE_X                0
#define RETRO_DEVICE_ID_MOUSE_Y                1
#define RETRO_DEVICE_ID_MOUSE_LEFT             2
#define RETRO_DEVICE_ID_MOUSE_RIGHT            3
#define RETRO_DEVICE_ID_MOUSE_WHEELUP          4
#define RETRO_DEVICE_ID_MOUSE_WHEELDOWN        5
#define RETRO_DEVICE_ID_MOUSE_MIDDLE           6
#define RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELUP    7
#define RETRO_DEVICE_ID_MOUSE_HORIZ_WHEELDOWN  8
#define RETRO_DEVICE_ID_MOUSE_BUTTON_4         9
#define RETRO_DEVICE_ID_MOUSE_BUTTON_5         10
#define RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X        13
#define RETRO_DEVICE_ID_LIGHTGUN_SCREEN_Y        14
#define RETRO_DEVICE_ID_LIGHTGUN_IS_OFFSCREEN    15
#define RETRO_DEVICE_ID_LIGHTGUN_TRIGGER          2
#define RETRO_DEVICE_ID_LIGHTGUN_RELOAD          16
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_A            3
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_B            4
#define RETRO_DEVICE_ID_LIGHTGUN_START            6
#define RETRO_DEVICE_ID_LIGHTGUN_SELECT           7
#define RETRO_DEVICE_ID_LIGHTGUN_AUX_C            8
#define RETRO_DEVICE_ID_LIGHTGUN_DPAD_UP          9
#define RETRO_DEVICE_ID_LIGHTGUN_DPAD_DOWN       10
#define RETRO_DEVICE_ID_LIGHTGUN_DPAD_LEFT       11
#define RETRO_DEVICE_ID_LIGHTGUN_DPAD_RIGHT      12
#define RETRO_DEVICE_ID_LIGHTGUN_X                0
#define RETRO_DEVICE_ID_LIGHTGUN_Y                1
#define RETRO_DEVICE_ID_LIGHTGUN_CURSOR           3
#define RETRO_DEVICE_ID_LIGHTGUN_TURBO            4
#define RETRO_DEVICE_ID_LIGHTGUN_PAUSE            5
#define RETRO_DEVICE_ID_POINTER_X             0
#define RETRO_DEVICE_ID_POINTER_Y             1
#define RETRO_DEVICE_ID_POINTER_PRESSED       2
#define RETRO_DEVICE_ID_POINTER_COUNT         3
#define RETRO_DEVICE_ID_POINTER_IS_OFFSCREEN 15
#define RETRO_REGION_NTSC  0
#define RETRO_REGION_PAL   1
enum retro_language
{
   RETRO_LANGUAGE_ENGLISH             = 0,
   RETRO_LANGUAGE_JAPANESE            = 1,
   RETRO_LANGUAGE_FRENCH              = 2,
   RETRO_LANGUAGE_SPANISH             = 3,
   RETRO_LANGUAGE_GERMAN              = 4,
   RETRO_LANGUAGE_ITALIAN             = 5,
   RETRO_LANGUAGE_DUTCH               = 6,
   RETRO_LANGUAGE_PORTUGUESE_BRAZIL   = 7,
   RETRO_LANGUAGE_PORTUGUESE_PORTUGAL = 8,
   RETRO_LANGUAGE_RUSSIAN             = 9,
   RETRO_LANGUAGE_KOREAN              = 10,
   RETRO_LANGUAGE_CHINESE_TRADITIONAL = 11,
   RETRO_LANGUAGE_CHINESE_SIMPLIFIED  = 12,
   RETRO_LANGUAGE_ESPERANTO           = 13,
   RETRO_LANGUAGE_POLISH              = 14,
   RETRO_LANGUAGE_VIETNAMESE          = 15,
   RETRO_LANGUAGE_ARABIC              = 16,
   RETRO_LANGUAGE_GREEK               = 17,
   RETRO_LANGUAGE_TURKISH             = 18,
   RETRO_LANGUAGE_SLOVAK              = 19,
   RETRO_LANGUAGE_PERSIAN             = 20,
   RETRO_LANGUAGE_HEBREW              = 21,
   RETRO_LANGUAGE_ASTURIAN            = 22,
   RETRO_LANGUAGE_FINNISH             = 23,
   RETRO_LANGUAGE_INDONESIAN          = 24,
   RETRO_LANGUAGE_SWEDISH             = 25,
   RETRO_LANGUAGE_UKRAINIAN           = 26,
   RETRO_LANGUAGE_CZECH               = 27,
   RETRO_LANGUAGE_CATALAN_VALENCIA    = 28,
   RETRO_LANGUAGE_CATALAN             = 29,
   RETRO_LANGUAGE_BRITISH_ENGLISH     = 30,
   RETRO_LANGUAGE_HUNGARIAN           = 31,
   RETRO_LANGUAGE_BELARUSIAN          = 32,
   RETRO_LANGUAGE_GALICIAN            = 33,
   RETRO_LANGUAGE_NORWEGIAN           = 34,
   RETRO_LANGUAGE_IRISH               = 35,
   RETRO_LANGUAGE_THAI                = 36,
   RETRO_LANGUAGE_LAST,
   RETRO_LANGUAGE_DUMMY          = INT_MAX
};
#define RETRO_MEMORY_MASK        0xff
#define RETRO_MEMORY_SAVE_RAM    0
#define RETRO_MEMORY_RTC         1
#define RETRO_MEMORY_SYSTEM_RAM  2
#define RETRO_MEMORY_VIDEO_RAM   3
#define RETRO_MEMORY_ROM   4
enum retro_key
{
   RETROK_UNKNOWN        = 0,
   RETROK_FIRST          = 0,
   RETROK_BACKSPACE      = 8,
   RETROK_TAB            = 9,
   RETROK_CLEAR          = 12,
   RETROK_RETURN         = 13,
   RETROK_PAUSE          = 19,
   RETROK_ESCAPE         = 27,
   RETROK_SPACE          = 32,
   RETROK_EXCLAIM        = 33,
   RETROK_QUOTEDBL       = 34,
   RETROK_HASH           = 35,
   RETROK_DOLLAR         = 36,
   RETROK_AMPERSAND      = 38,
   RETROK_QUOTE          = 39,
   RETROK_LEFTPAREN      = 40,
   RETROK_RIGHTPAREN     = 41,
   RETROK_ASTERISK       = 42,
   RETROK_PLUS           = 43,
   RETROK_COMMA          = 44,
   RETROK_MINUS          = 45,
   RETROK_PERIOD         = 46,
   RETROK_SLASH          = 47,
   RETROK_0              = 48,
   RETROK_1              = 49,
   RETROK_2              = 50,
   RETROK_3              = 51,
   RETROK_4              = 52,
   RETROK_5              = 53,
   RETROK_6              = 54,
   RETROK_7              = 55,
   RETROK_8              = 56,
   RETROK_9              = 57,
   RETROK_COLON          = 58,
   RETROK_SEMICOLON      = 59,
   RETROK_LESS           = 60,
   RETROK_EQUALS         = 61,
   RETROK_GREATER        = 62,
   RETROK_QUESTION       = 63,
   RETROK_AT             = 64,
   RETROK_LEFTBRACKET    = 91,
   RETROK_BACKSLASH      = 92,
   RETROK_RIGHTBRACKET   = 93,
   RETROK_CARET          = 94,
   RETROK_UNDERSCORE     = 95,
   RETROK_BACKQUOTE      = 96,
   RETROK_a              = 97,
   RETROK_b              = 98,
   RETROK_c              = 99,
   RETROK_d              = 100,
   RETROK_e              = 101,
   RETROK_f              = 102,
   RETROK_g              = 103,
   RETROK_h              = 104,
   RETROK_i              = 105,
   RETROK_j              = 106,
   RETROK_k              = 107,
   RETROK_l              = 108,
   RETROK_m              = 109,
   RETROK_n              = 110,
   RETROK_o              = 111,
   RETROK_p              = 112,
   RETROK_q              = 113,
   RETROK_r              = 114,
   RETROK_s              = 115,
   RETROK_t              = 116,
   RETROK_u              = 117,
   RETROK_v              = 118,
   RETROK_w              = 119,
   RETROK_x              = 120,
   RETROK_y              = 121,
   RETROK_z              = 122,
   RETROK_LEFTBRACE      = 123,
   RETROK_BAR            = 124,
   RETROK_RIGHTBRACE     = 125,
   RETROK_TILDE          = 126,
   RETROK_DELETE         = 127,
   RETROK_KP0            = 256,
   RETROK_KP1            = 257,
   RETROK_KP2            = 258,
   RETROK_KP3            = 259,
   RETROK_KP4            = 260,
   RETROK_KP5            = 261,
   RETROK_KP6            = 262,
   RETROK_KP7            = 263,
   RETROK_KP8            = 264,
   RETROK_KP9            = 265,
   RETROK_KP_PERIOD      = 266,
   RETROK_KP_DIVIDE      = 267,
   RETROK_KP_MULTIPLY    = 268,
   RETROK_KP_MINUS       = 269,
   RETROK_KP_PLUS        = 270,
   RETROK_KP_ENTER       = 271,
   RETROK_KP_EQUALS      = 272,
   RETROK_UP             = 273,
   RETROK_DOWN           = 274,
   RETROK_RIGHT          = 275,
   RETROK_LEFT           = 276,
   RETROK_INSERT         = 277,
   RETROK_HOME           = 278,
   RETROK_END            = 279,
   RETROK_PAGEUP         = 280,
   RETROK_PAGEDOWN       = 281,
   RETROK_F1             = 282,
   RETROK_F2             = 283,
   RETROK_F3             = 284,
   RETROK_F4             = 285,
   RETROK_F5             = 286,
   RETROK_F6             = 287,
   RETROK_F7             = 288,
   RETROK_F8             = 289,
   RETROK_F9             = 290,
   RETROK_F10            = 291,
   RETROK_F11            = 292,
   RETROK_F12            = 293,
   RETROK_F13            = 294,
   RETROK_F14            = 295,
   RETROK_F15            = 296,
   RETROK_NUMLOCK        = 300,
   RETROK_CAPSLOCK       = 301,
   RETROK_SCROLLOCK      = 302,
   RETROK_RSHIFT         = 303,
   RETROK_LSHIFT         = 304,
   RETROK_RCTRL          = 305,
   RETROK_LCTRL          = 306,
   RETROK_RALT           = 307,
   RETROK_LALT           = 308,
   RETROK_RMETA          = 309,
   RETROK_LMETA          = 310,
   RETROK_LSUPER         = 311,
   RETROK_RSUPER         = 312,
   RETROK_MODE           = 313,
   RETROK_COMPOSE        = 314,
   RETROK_HELP           = 315,
   RETROK_PRINT          = 316,
   RETROK_SYSREQ         = 317,
   RETROK_BREAK          = 318,
   RETROK_MENU           = 319,
   RETROK_POWER          = 320,
   RETROK_EURO           = 321,
   RETROK_UNDO           = 322,
   RETROK_OEM_102        = 323,
   RETROK_BROWSER_BACK      = 324,
   RETROK_BROWSER_FORWARD   = 325,
   RETROK_BROWSER_REFRESH   = 326,
   RETROK_BROWSER_STOP      = 327,
   RETROK_BROWSER_SEARCH    = 328,
   RETROK_BROWSER_FAVORITES = 329,
   RETROK_BROWSER_HOME      = 330,
   RETROK_VOLUME_MUTE       = 331,
   RETROK_VOLUME_DOWN       = 332,
   RETROK_VOLUME_UP         = 333,
   RETROK_MEDIA_NEXT        = 334,
   RETROK_MEDIA_PREV        = 335,
   RETROK_MEDIA_STOP        = 336,
   RETROK_MEDIA_PLAY_PAUSE  = 337,
   RETROK_LAUNCH_MAIL       = 338,
   RETROK_LAUNCH_MEDIA      = 339,
   RETROK_LAUNCH_APP1       = 340,
   RETROK_LAUNCH_APP2       = 341,
   RETROK_LAST,
   RETROK_DUMMY          = INT_MAX
};
enum retro_mod
{
   RETROKMOD_NONE       = 0x0000,
   RETROKMOD_SHIFT      = 0x01,
   RETROKMOD_CTRL       = 0x02,
   RETROKMOD_ALT        = 0x04,
   RETROKMOD_META       = 0x08,
   RETROKMOD_NUMLOCK    = 0x10,
   RETROKMOD_CAPSLOCK   = 0x20,
   RETROKMOD_SCROLLOCK  = 0x40,
   RETROKMOD_DUMMY = INT_MAX
};
#define RETRO_ENVIRONMENT_EXPERIMENTAL 0x10000
#define RETRO_ENVIRONMENT_PRIVATE 0x20000
#define RETRO_ENVIRONMENT_SET_ROTATION  1
#define RETRO_ENVIRONMENT_GET_OVERSCAN  2
#define RETRO_ENVIRONMENT_GET_CAN_DUPE  3
#define RETRO_ENVIRONMENT_SET_MESSAGE   6
#define RETRO_ENVIRONMENT_SHUTDOWN      7
#define RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL 8
#define RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY 9
#define RETRO_ENVIRONMENT_SET_PIXEL_FORMAT 10
#define RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS 11
#define RETRO_ENVIRONMENT_SET_KEYBOARD_CALLBACK 12
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE 13
#define RETRO_ENVIRONMENT_SET_HW_RENDER 14
#define RETRO_ENVIRONMENT_GET_VARIABLE 15
#define RETRO_ENVIRONMENT_SET_VARIABLES 16
#define RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE 17
#define RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME 18
#define RETRO_ENVIRONMENT_GET_LIBRETRO_PATH 19
#define RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK 21
#define RETRO_ENVIRONMENT_SET_AUDIO_CALLBACK 22
#define RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE 23
#define RETRO_ENVIRONMENT_GET_INPUT_DEVICE_CAPABILITIES 24
#define RETRO_ENVIRONMENT_GET_SENSOR_INTERFACE (25 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_CAMERA_INTERFACE (26 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_LOG_INTERFACE 27
#define RETRO_ENVIRONMENT_GET_PERF_INTERFACE 28
#define RETRO_ENVIRONMENT_GET_LOCATION_INTERFACE 29
#define RETRO_ENVIRONMENT_GET_CONTENT_DIRECTORY 30
#define RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY 30
#define RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY 31
#define RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO 32
#define RETRO_ENVIRONMENT_SET_PROC_ADDRESS_CALLBACK 33
#define RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO 34
#define RETRO_ENVIRONMENT_SET_CONTROLLER_INFO 35
#define RETRO_ENVIRONMENT_SET_MEMORY_MAPS (36 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_GEOMETRY 37
#define RETRO_ENVIRONMENT_GET_USERNAME 38
#define RETRO_ENVIRONMENT_GET_LANGUAGE 39
#define RETRO_ENVIRONMENT_GET_CURRENT_SOFTWARE_FRAMEBUFFER (40 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_HW_RENDER_INTERFACE (41 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS (42 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE (43 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS 44
#define RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT (44 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_VFS_INTERFACE (45 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_VFS_AUTHORIZED_LOCATIONS (93 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_LED_INTERFACE (46 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE (47 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_MIDI_INTERFACE (48 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_FASTFORWARDING (49 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE (50 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_INPUT_BITMASKS (51 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION 52
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS 53
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL 54
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY 55
#define RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER 56
#define RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION 57
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE 58
#define RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION 59
#define RETRO_ENVIRONMENT_SET_MESSAGE_EXT 60
#define RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS 61
#define RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK 62
#define RETRO_ENVIRONMENT_SET_MINIMUM_AUDIO_LATENCY 63
#define RETRO_ENVIRONMENT_SET_FASTFORWARDING_OVERRIDE 64
#define RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE 65
#define RETRO_ENVIRONMENT_GET_GAME_INFO_EXT 66
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2 67
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL 68
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK 69
#define RETRO_ENVIRONMENT_SET_VARIABLE 70
#define RETRO_ENVIRONMENT_GET_THROTTLE_STATE (71 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT (72 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_SAVESTATE_LIFETIME (105 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_EXECUTION_PHASE (106 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_SUPPORT (73 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_JIT_CAPABLE 74
#define RETRO_ENVIRONMENT_GET_MICROPHONE_INTERFACE (75 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_DEVICE_POWER (77 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_NETPACKET_INTERFACE 78
#define RETRO_ENVIRONMENT_GET_DEVICE_POWER (77 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_PLAYLIST_DIRECTORY 79
#define RETRO_ENVIRONMENT_GET_FILE_BROWSER_START_DIRECTORY 80
#define RETRO_ENVIRONMENT_GET_TARGET_SAMPLE_RATE (81 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_NETPLAY_CLIENT_INDEX (82 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_EXEC_MEM_ALLOC 83
#define RETRO_ENVIRONMENT_EXEC_MEM_FREE  84
#define RETRO_ENVIRONMENT_GET_AUDIO_SAMPLE_BATCH_FLOAT (85 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_MEMORY_STATUS (86 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS_2 87
#define RETRO_ENVIRONMENT_GET_HDR_METADATA (101 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_DISPLAY_METADATA (102 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_HDR_SOURCE_FORMAT_HDR10_2101010 (1u << 0)
#define RETRO_HDR_SOURCE_FORMAT_SCRGB_RGBA16F (1u << 1)
struct retro_hdr_metadata
{
   unsigned version;
   unsigned size;
   unsigned output_mode;
   uint32_t source_formats;
   float paper_white_nits;
   float max_nits;
   float min_nits;
   unsigned expand_gamut;
   float max_cll;
   float max_fall;
   unsigned color_primaries;
   unsigned transfer_function;
   bool passthrough;
   unsigned tonemap_operator;
   uint32_t reserved[8];
};
struct retro_display_geometry
{
   unsigned native_width;
   unsigned native_height;
   unsigned width_mm;
   unsigned height_mm;
   unsigned refresh_min_mHz;
   unsigned refresh_max_mHz;
};
struct retro_display_color_caps
{
   float peak_nits;
   float min_nits;
   float max_frame_avg_nits;
   uint16_t primaries_xy[8];
   unsigned supported_eotf_mask;
   unsigned edid_gamma_x100;
   unsigned capability_source;
};
struct retro_display_metadata
{
   unsigned version;
   unsigned size;
   struct retro_display_geometry geo;
   struct retro_hdr_metadata hdr;
   struct retro_display_color_caps caps;
};
#define RETRO_ENVIRONMENT_GET_AUDIO_SAMPLE_BATCH_MULTI (94 | RETRO_ENVIRONMENT_EXPERIMENTAL)
enum retro_vr_reference_space {
   RETRO_VR_REFERENCE_SPACE_LOCAL = 0,
   RETRO_VR_REFERENCE_SPACE_STAGE = 1,
   RETRO_VR_REFERENCE_SPACE_DUMMY = INT_MAX
};
#define RETRO_ENVIRONMENT_SET_VIDEO_VIEWS (95 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_VIDEO_VIEWS_STATUS (96 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_VIDEO_VIEWS_STATUS_PRESENTS (1 << 0)
#define RETRO_VIDEO_VIEWS_STATUS_STEREO   (1 << 1)
#define RETRO_VIDEO_VIEWS_STATUS_HMD      (1 << 2)
#define RETRO_VIDEO_VIEWS_STATUS_SCREENS  (1 << 3)
#define RETRO_VIDEO_VIEWS_STATUS_IMAGES   (1 << 4)
#define RETRO_VIDEO_VIEWS_STATUS_BLEND_ALPHA    (1 << 5)
#define RETRO_VIDEO_VIEWS_STATUS_BLEND_ADD      (1 << 6)
#define RETRO_VIDEO_VIEWS_STATUS_BLEND_MULTIPLY (1 << 7)
#define RETRO_VIDEO_VIEWS_STATUS_BLEND_NONE     (1 << 8)
#define RETRO_VIDEO_VIEW_EYE_NONE  0
#define RETRO_VIDEO_VIEW_EYE_LEFT  1
#define RETRO_VIDEO_VIEW_EYE_RIGHT 2
#define RETRO_VIDEO_VIEWS_MAX      8
#define RETRO_VIDEO_SCREENS_MAX    8
#define RETRO_VIDEO_VIEWS_FLAG_TRACKED (1 << 0)
#define RETRO_VIDEO_VIEWS_FLAG_SCREENS (1 << 1)
struct retro_video_view
{
   unsigned x;
   unsigned y;
   unsigned width;
   unsigned height;
   unsigned screen;
   unsigned eye;
   float aspect_ratio;
};
#define RETRO_VIDEO_SCREEN_SHOW_SHOWN  0
#define RETRO_VIDEO_SCREEN_SHOW_HIDDEN 1
#define RETRO_VIDEO_SCREEN_SHOW_OVER   2
#define RETRO_VIDEO_SCREEN_SHOW_LAYER  3
#define RETRO_VIDEO_SCREEN_STATE_ACTIVE 0
#define RETRO_VIDEO_SCREEN_STATE_BLANK  1
#define RETRO_VIDEO_SCREEN_STATE_ABSENT 2
#define RETRO_VIDEO_SCREEN_ANCHOR_DEFAULT      0
#define RETRO_VIDEO_SCREEN_ANCHOR_TOP_LEFT     1
#define RETRO_VIDEO_SCREEN_ANCHOR_TOP          2
#define RETRO_VIDEO_SCREEN_ANCHOR_TOP_RIGHT    3
#define RETRO_VIDEO_SCREEN_ANCHOR_LEFT         4
#define RETRO_VIDEO_SCREEN_ANCHOR_RIGHT        5
#define RETRO_VIDEO_SCREEN_ANCHOR_BOTTOM_LEFT  6
#define RETRO_VIDEO_SCREEN_ANCHOR_BOTTOM       7
#define RETRO_VIDEO_SCREEN_ANCHOR_BOTTOM_RIGHT 8
#define RETRO_VIDEO_SCREEN_FLAG_NO_INPUT       (1 << 0)
#define RETRO_VIDEO_SCREEN_FLAG_EMPHASIS       (1 << 1)
#define RETRO_VIDEO_SCREEN_FLAG_PRIVATE        (1 << 2)
#define RETRO_VIDEO_SCREEN_FLAG_SHARP          (1 << 3)
#define RETRO_VIDEO_SCREEN_FLAG_INTEGER        (1 << 4)
#define RETRO_VIDEO_SCREEN_FLAG_GROUP_VERTICAL (1 << 5)
#define RETRO_VIDEO_SCREEN_FLAG_UPRIGHT        (1 << 6)
#define RETRO_VIDEO_SCREEN_FLAG_LAYER_OFF      (1 << 7)
#define RETRO_VIDEO_SCREEN_FLAG_NO_SHADER      (1 << 8)
#define RETRO_VIDEO_SCREEN_BLEND_ALPHA    0
#define RETRO_VIDEO_SCREEN_BLEND_ADD      1
#define RETRO_VIDEO_SCREEN_BLEND_MULTIPLY 2
#define RETRO_VIDEO_SCREEN_BLEND_NONE     3
#define RETRO_VIDEO_SCREEN_FORMAT_ARGB8888 0x100
struct retro_video_screen_image
{
   const void *data;
   unsigned width;
   unsigned height;
   size_t pitch;
   unsigned format;
   float aspect_ratio;
   unsigned serial;
};
struct retro_video_screen
{
   const char *name;
   unsigned flags;
   unsigned state;
   unsigned show;
   unsigned base;
   float size;
   unsigned anchor;
   float opacity;
   unsigned order;
   unsigned owners;
   unsigned swap_with;
   unsigned group;
   const struct retro_video_screen_image *image;
   unsigned blend;
   unsigned z;
   float x;
   float y;
   float width;
   float height;
};
struct retro_video_views
{
   const struct retro_video_view *views;
   unsigned num_views;
   unsigned flags;
   enum retro_vr_reference_space reference_space;
   unsigned recommended_view_width;
   unsigned recommended_view_height;
   unsigned num_screens;
   const struct retro_video_screen *screens;
   unsigned *screens_left_out;
};
#define RETRO_ENVIRONMENT_GET_VIDEO_SCREEN_BUFFER (108 | RETRO_ENVIRONMENT_EXPERIMENTAL)
struct retro_video_screen_buffer
{
   unsigned screen;
   unsigned width;
   unsigned height;
   unsigned format;
   void *data;
   size_t pitch;
};
#define RETRO_VR_FRAME_RECENTERED     (1u << 0)
#define RETRO_VR_FRAME_TARGET_RESIZED (1u << 1)
#define RETRO_ENVIRONMENT_GET_VR_FRAME_STATE (97 | RETRO_ENVIRONMENT_EXPERIMENTAL)
enum retro_vr_eye
{
   RETRO_VR_EYE_LEFT  = 0,
   RETRO_VR_EYE_RIGHT = 1,
   RETRO_VR_EYE_DUMMY = INT_MAX
};
struct retro_vr_eye_state
{
   float position[3];
   float orientation[4];
   float fov_tan[4];
};
struct retro_vr_frame_state {
   struct retro_vr_eye_state eyes[2];
   uint32_t flags;
};
#define RETRO_ENVIRONMENT_GET_VR_HEAD_POSE (98 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_VIDEO_DECODE_INTERFACE (99 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_VIDEO_DECODE_INTERFACE_VERSION 4
#define RETRO_VIDEO_DECODE_DEFER_PLANES (1u << 0)
struct retro_video_decode_frame
{
   const uint8_t *planes[3];
   unsigned strides[3];
   unsigned width, height;
   bool hardware;
};
enum retro_video_decode_gpu_api
{
   RETRO_VIDEO_DECODE_GPU_VULKAN = 1,
   RETRO_VIDEO_DECODE_GPU_D3D11 = 2
};
struct retro_video_decode_gpu_frame
{
   uint64_t image, plane_views[2];
   uint64_t wait, wait_value, done, done_value;
   void (*abandon)(void *owner, uint64_t done, uint64_t done_value);
   void *owner;
   unsigned width, height, layout, yuv, pixfmt, array_slice, crop_x, crop_y;
   unsigned api;
};
struct retro_video_decode_interface
{
   unsigned interface_version;
   void *(*open)(void);
   int (*decode)(void *decoder, const uint8_t *data, size_t size,
         struct retro_video_decode_frame *frame);
   int (*drain)(void *decoder, struct retro_video_decode_frame *frame);
   void (*close)(void *decoder);
   int (*decode_ex)(void *decoder, const uint8_t *data, size_t size,
         struct retro_video_decode_frame *frame, unsigned flags);
   int (*drain_ex)(void *decoder, struct retro_video_decode_frame *frame,
         unsigned flags);
   int (*get_frame)(void *decoder, struct retro_video_decode_frame *frame);
   int (*get_gpu_frame)(void *decoder, struct retro_video_decode_gpu_frame *frame);
   void (*set_tag)(void *decoder, uint64_t tag);
   uint64_t (*get_tag)(void *decoder);
};
#define RETRO_VR_HEAD_POSE_POSITION_VALID    (1u << 0)
#define RETRO_VR_HEAD_POSE_ORIENTATION_VALID (1u << 1)
#define RETRO_VR_HEAD_POSE_VELOCITY_VALID    (1u << 2)
struct retro_vr_head_pose
{
   float position[3];
   float orientation[4];
   float linear_velocity[3];
   float angular_velocity[3];
   uint32_t flags;
};
#define RETRO_ENVIRONMENT_GET_VR_CONTROLLER_POSES (100 | RETRO_ENVIRONMENT_EXPERIMENTAL)
enum retro_vr_hand
{
   RETRO_VR_HAND_LEFT  = 0,
   RETRO_VR_HAND_RIGHT = 1,
   RETRO_VR_HAND_COUNT = 2,
   RETRO_VR_HAND_DUMMY = INT_MAX
};
#define RETRO_VR_POSE_ORIENTATION_VALID      (1u << 0)
#define RETRO_VR_POSE_POSITION_VALID         (1u << 1)
#define RETRO_VR_POSE_ORIENTATION_TRACKED    (1u << 2)
#define RETRO_VR_POSE_POSITION_TRACKED       (1u << 3)
#define RETRO_VR_POSE_LINEAR_VELOCITY_VALID  (1u << 4)
#define RETRO_VR_POSE_ANGULAR_VELOCITY_VALID (1u << 5)
struct retro_vr_pose
{
   float position[3];
   float orientation[4];
   float linear_velocity[3];
   float angular_velocity[3];
   uint32_t flags;
};
enum retro_vr_hand_joint
{
   RETRO_VR_HAND_JOINT_PALM = 0,
   RETRO_VR_HAND_JOINT_WRIST,
   RETRO_VR_HAND_JOINT_THUMB_METACARPAL,
   RETRO_VR_HAND_JOINT_THUMB_PROXIMAL,
   RETRO_VR_HAND_JOINT_THUMB_DISTAL,
   RETRO_VR_HAND_JOINT_THUMB_TIP,
   RETRO_VR_HAND_JOINT_INDEX_METACARPAL,
   RETRO_VR_HAND_JOINT_INDEX_PROXIMAL,
   RETRO_VR_HAND_JOINT_INDEX_INTERMEDIATE,
   RETRO_VR_HAND_JOINT_INDEX_DISTAL,
   RETRO_VR_HAND_JOINT_INDEX_TIP,
   RETRO_VR_HAND_JOINT_MIDDLE_METACARPAL,
   RETRO_VR_HAND_JOINT_MIDDLE_PROXIMAL,
   RETRO_VR_HAND_JOINT_MIDDLE_INTERMEDIATE,
   RETRO_VR_HAND_JOINT_MIDDLE_DISTAL,
   RETRO_VR_HAND_JOINT_MIDDLE_TIP,
   RETRO_VR_HAND_JOINT_RING_METACARPAL,
   RETRO_VR_HAND_JOINT_RING_PROXIMAL,
   RETRO_VR_HAND_JOINT_RING_INTERMEDIATE,
   RETRO_VR_HAND_JOINT_RING_DISTAL,
   RETRO_VR_HAND_JOINT_RING_TIP,
   RETRO_VR_HAND_JOINT_LITTLE_METACARPAL,
   RETRO_VR_HAND_JOINT_LITTLE_PROXIMAL,
   RETRO_VR_HAND_JOINT_LITTLE_INTERMEDIATE,
   RETRO_VR_HAND_JOINT_LITTLE_DISTAL,
   RETRO_VR_HAND_JOINT_LITTLE_TIP,
   RETRO_VR_HAND_JOINT_COUNT,
   RETRO_VR_HAND_JOINT_DUMMY = INT_MAX
};
struct retro_vr_hand_joint_state
{
   struct retro_vr_pose pose;
   float radius;
};
#define RETRO_VR_HAND_ACTIVE            (1u << 0)
#define RETRO_VR_HAND_JOINTS            (1u << 1)
#define RETRO_VR_HAND_JOINTS_OPTICAL    (1u << 2)
#define RETRO_VR_HAND_JOINTS_CONTROLLER (1u << 3)
struct retro_vr_hand_state
{
   const char *interaction_profile;
   uint32_t flags;
   struct retro_vr_pose grip;
   struct retro_vr_pose aim;
   struct retro_vr_pose palm;
   struct retro_vr_hand_joint_state joints[RETRO_VR_HAND_JOINT_COUNT];
};
struct retro_vr_controller_poses
{
   struct retro_vr_hand_state hands[RETRO_VR_HAND_COUNT];
};
#define RETRO_ENVIRONMENT_GET_HW_RENDER_UPSCALER_INTERFACE (103 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_HW_RENDER_UPSCALER_INTERFACE_VERSION 1
struct retro_hw_upscaler_image
{
   uint64_t image;
   uint64_t view;
   unsigned format;
   unsigned state;
   unsigned width;
   unsigned height;
};
#define RETRO_HW_UPSCALER_MV_JITTERED     (1 << 0)
#define RETRO_HW_UPSCALER_DEPTH_INVERTED  (1 << 1)
#define RETRO_HW_UPSCALER_HDR             (1 << 2)
#define RETRO_HW_UPSCALER_RESET           (1 << 3)
#define RETRO_HW_UPSCALER_MV_OUTPUT_RES   (1 << 4)
struct retro_hw_upscaler_inputs
{
   unsigned flags;
   struct retro_hw_upscaler_image motion_vectors;
   struct retro_hw_upscaler_image depth;
   struct retro_hw_upscaler_image exposure;
   struct retro_hw_upscaler_image transparency_mask;
   float jitter_x;
   float jitter_y;
   float mv_scale_x;
   float mv_scale_y;
   float pre_exposure;
   float exposure_scale;
   float frame_time_ms;
};
struct retro_hw_upscaler_request
{
   unsigned output_width;
   unsigned output_height;
   unsigned render_width;
   unsigned render_height;
   unsigned min_render_width;
   unsigned min_render_height;
   unsigned max_render_width;
   unsigned max_render_height;
   unsigned flags;
   float mip_bias;
};
struct retro_hw_render_upscaler_interface
{
   unsigned interface_version;
   void *handle;
   bool (*get_request)(void *handle, struct retro_hw_upscaler_request *request);
   void (*set_inputs)(void *handle, const struct retro_hw_upscaler_inputs *inputs);
};
#define RETRO_ENVIRONMENT_GET_HW_SHARED_CONTEXT_INTERFACE (104 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_HW_SHARED_CONTEXT_INTERFACE_VERSION 1
struct retro_hw_shared_context;
struct retro_hw_shared_context_interface
{
   unsigned interface_version;
   struct retro_hw_shared_context *(RETRO_CALLCONV *create)(void);
   bool (RETRO_CALLCONV *make_current)(struct retro_hw_shared_context *ctx,
         bool current);
   void (RETRO_CALLCONV *destroy)(struct retro_hw_shared_context *ctx);
};
#define RETRO_ENVIRONMENT_GET_CALENDAR_TIME_INTERFACE (107 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_CALENDAR_TIME_INTERFACE_VERSION 1
struct retro_calendar_time
{
   int64_t sec;
   int32_t nsec;
   int32_t utc_offset;
};
typedef bool (RETRO_CALLCONV *retro_calendar_get_start_time_t)(
      struct retro_calendar_time *time);
typedef bool (RETRO_CALLCONV *retro_calendar_get_current_time_t)(
      struct retro_calendar_time *time);
struct retro_calendar_zone
{
   int32_t standard_offset;
   char name[64];
};
typedef bool (RETRO_CALLCONV *retro_calendar_get_zone_t)(
      struct retro_calendar_zone *zone);
struct retro_calendar_time_interface
{
   unsigned interface_version;
   retro_calendar_get_start_time_t get_start_time;
   retro_calendar_get_current_time_t get_current_time;
   retro_calendar_get_zone_t get_zone;
};
#define RETRO_ENVIRONMENT_GET_NFC_INTERFACE (111 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_NFC_INTERFACE_VERSION 2
enum retro_nfc_tag_type
{
   RETRO_NFC_TAG_UNKNOWN = 0,
   RETRO_NFC_TAG_TYPE2,
   RETRO_NFC_TAG_MIFARE_CLASSIC,
   RETRO_NFC_TAG_TYPE1,
   RETRO_NFC_TAG_DUMMY = INT_MAX
};
struct retro_nfc_tag
{
   uint8_t *data;
   uint32_t size;
   uint32_t serial;
   enum retro_nfc_tag_type type;
};
typedef bool (RETRO_CALLCONV *retro_nfc_get_tag_t)(struct retro_nfc_tag *tag);
typedef bool (RETRO_CALLCONV *retro_nfc_commit_t)(uint32_t serial,
      uint32_t offset, uint32_t len);
enum retro_nfc_mifare_key_type
{
   RETRO_NFC_MIFARE_KEY_A = 0,
   RETRO_NFC_MIFARE_KEY_B,
   RETRO_NFC_MIFARE_KEY_DUMMY = INT_MAX
};
struct retro_nfc_mifare_key
{
   uint8_t key[6];
   uint8_t type;
};
struct retro_nfc_locked_tag
{
   uint32_t id;
   uint32_t size;
   enum retro_nfc_tag_type type;
   uint8_t uid_len;
   uint8_t uid[10];
};
typedef bool (RETRO_CALLCONV *retro_nfc_get_locked_tag_t)(
      struct retro_nfc_locked_tag *tag);
typedef bool (RETRO_CALLCONV *retro_nfc_unlock_t)(uint32_t id,
      const struct retro_nfc_mifare_key *keys, unsigned sectors);
struct retro_nfc_interface
{
   unsigned interface_version;
   retro_nfc_get_tag_t get_tag;
   retro_nfc_commit_t commit;
   retro_nfc_get_locked_tag_t get_locked_tag;
   retro_nfc_unlock_t unlock;
};
#define RETRO_AUDIO_SPEAKER_FRONT_LEFT            0x001
#define RETRO_AUDIO_SPEAKER_FRONT_RIGHT           0x002
#define RETRO_AUDIO_SPEAKER_FRONT_CENTER          0x004
#define RETRO_AUDIO_SPEAKER_LOW_FREQUENCY         0x008
#define RETRO_AUDIO_SPEAKER_BACK_LEFT             0x010
#define RETRO_AUDIO_SPEAKER_BACK_RIGHT            0x020
#define RETRO_AUDIO_SPEAKER_FRONT_LEFT_OF_CENTER  0x040
#define RETRO_AUDIO_SPEAKER_FRONT_RIGHT_OF_CENTER 0x080
#define RETRO_AUDIO_SPEAKER_BACK_CENTER           0x100
#define RETRO_AUDIO_SPEAKER_SIDE_LEFT             0x200
#define RETRO_AUDIO_SPEAKER_SIDE_RIGHT            0x400
#define RETRO_AUDIO_LAYOUT_MONO   (RETRO_AUDIO_SPEAKER_FRONT_CENTER)
#define RETRO_AUDIO_LAYOUT_STEREO (RETRO_AUDIO_SPEAKER_FRONT_LEFT | RETRO_AUDIO_SPEAKER_FRONT_RIGHT)
#define RETRO_AUDIO_LAYOUT_2_1    (RETRO_AUDIO_LAYOUT_STEREO | RETRO_AUDIO_SPEAKER_LOW_FREQUENCY)
#define RETRO_AUDIO_LAYOUT_QUAD   (RETRO_AUDIO_LAYOUT_STEREO | RETRO_AUDIO_SPEAKER_BACK_LEFT | RETRO_AUDIO_SPEAKER_BACK_RIGHT)
#define RETRO_AUDIO_LAYOUT_5_1    (RETRO_AUDIO_LAYOUT_QUAD | RETRO_AUDIO_SPEAKER_FRONT_CENTER | RETRO_AUDIO_SPEAKER_LOW_FREQUENCY)
#define RETRO_AUDIO_LAYOUT_5_1_SIDE (RETRO_AUDIO_LAYOUT_STEREO | RETRO_AUDIO_SPEAKER_FRONT_CENTER | RETRO_AUDIO_SPEAKER_LOW_FREQUENCY \
                                    | RETRO_AUDIO_SPEAKER_SIDE_LEFT | RETRO_AUDIO_SPEAKER_SIDE_RIGHT)
#define RETRO_AUDIO_LAYOUT_7_1    (RETRO_AUDIO_LAYOUT_5_1 | RETRO_AUDIO_SPEAKER_SIDE_LEFT | RETRO_AUDIO_SPEAKER_SIDE_RIGHT)
struct retro_memory_status
{
   uint64_t free;
   uint64_t total;
};
#define RETRO_ENVIRONMENT_GET_LINK_INTERFACE (109 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_CAMERA_INTERFACE_V2 (110 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_LINK_INTERFACE_VERSION 1
#define RETRO_LINK_MAX_PAYLOAD 4096
#define RETRO_LINK_UNBOUNDED ((uint64_t)-1)
#define RETRO_LINK_BROADCAST 0xFF
#define RETRO_LINK_WAKE_NONE     0u
#define RETRO_LINK_WAKE_MESSAGE  (1u << 0)
#define RETRO_LINK_WAKE_TOPOLOGY (1u << 1)
#define RETRO_LINK_WAKE_DETACHED (1u << 2)
#define RETRO_LINK_PORT_SHARED_MEDIUM (1u << 0)
#define RETRO_LINK_PORT_REPLY_ONLY (1u << 1)
#define RETRO_LINK_SAVE_IN_ADVANCE (1u << 0)
#define RETRO_LINK_PROTOCOL_DOOM_NET       "doom-net"
#define RETRO_LINK_PROTOCOL_ETHERNET       "ethernet"
#define RETRO_LINK_PROTOCOL_GB_SIO         "gb-sio"
#define RETRO_LINK_PROTOCOL_GBA_JOY        "gba-joy"
#define RETRO_LINK_PROTOCOL_GBA_RFU        "gba-rfu"
#define RETRO_LINK_PROTOCOL_GBA_SIO        "gba-sio"
#define RETRO_LINK_PROTOCOL_GBC_IR         "gbc-ir"
#define RETRO_LINK_PROTOCOL_GG_EXT         "gg-ext"
#define RETRO_LINK_PROTOCOL_JAG_UART       "jag-uart"
#define RETRO_LINK_PROTOCOL_LYNX_COMLYNX   "lynx-comlynx"
#define RETRO_LINK_PROTOCOL_NGP_SIO        "ngp-sio"
#define RETRO_LINK_PROTOCOL_PS2_ILINK_1394 "ps2-ilink-1394"
#define RETRO_LINK_PROTOCOL_PSP_ADHOC      "psp-adhoc"
#define RETRO_LINK_PROTOCOL_PSX_SIO        "psx-sio"
#define RETRO_LINK_PROTOCOL_QUAKE_DGRAM    "quake-dgram"
#define RETRO_LINK_PROTOCOL_QUAKE3_NET     "quake3-net"
#define RETRO_LINK_PROTOCOL_SATURN_SCI     "saturn-sci"
#define RETRO_LINK_PROTOCOL_VB_COMM        "vb-comm"
#define RETRO_LINK_PROTOCOL_VMU_SIO        "vmu-sio"
#define RETRO_LINK_PROTOCOL_WS_SIO         "ws-sio"
typedef struct retro_link_port retro_link_port_t;
typedef retro_link_port_t *(RETRO_CALLCONV *retro_link_attach_t)(unsigned port,
      const char *protocol_id, uint64_t clock_rate);
typedef void (RETRO_CALLCONV *retro_link_detach_t)(retro_link_port_t *handle);
typedef int (RETRO_CALLCONV *retro_link_peers_t)(retro_link_port_t *handle, unsigned *count);
typedef bool (RETRO_CALLCONV *retro_link_send_t)(retro_link_port_t *handle, uint64_t tick,
      unsigned to, const void *buf, size_t len);
typedef bool (RETRO_CALLCONV *retro_link_recv_t)(retro_link_port_t *handle, uint64_t *tick,
      unsigned *from, void *buf, size_t *len);
typedef uint64_t (RETRO_CALLCONV *retro_link_advance_t)(retro_link_port_t *handle,
      uint64_t local_tick, uint64_t safe_tick, uint64_t request_tick,
      uint32_t *wake_flags);
struct retro_link_port_info
{
   unsigned    port;
   const char *protocol_id;
   const char *desc;
   uint64_t    clock_rate;
   unsigned    max_ports;
   unsigned    flags;
   uint64_t    idle_ticks;
};
struct retro_link_wait
{
   retro_link_port_t *handle;
   uint64_t local_tick;
   uint64_t safe_tick;
   uint64_t request_tick;
   uint64_t grant;
   uint32_t wake_flags;
};
typedef void (RETRO_CALLCONV *retro_link_advance_multi_t)(
      struct retro_link_wait *const *waits, unsigned count);
typedef const void *(RETRO_CALLCONV *retro_link_peek_t)(
      retro_link_port_t *handle, uint64_t *tick, unsigned *from, size_t *len);
struct retro_link_interface
{
   unsigned interface_version;
   const struct retro_link_port_info *const *ports;
   unsigned flags;
   retro_link_attach_t  attach;
   retro_link_detach_t  detach;
   retro_link_peers_t   peers;
   retro_link_send_t    send_msg;
   retro_link_recv_t    recv_msg;
   retro_link_advance_t advance;
   retro_link_advance_multi_t advance_multi;
   retro_link_peek_t          peek;
};
struct retro_vfs_file_handle;
struct retro_vfs_dir_handle;
#define RETRO_VFS_FILE_ACCESS_READ            (1 << 0)
#define RETRO_VFS_FILE_ACCESS_WRITE           (1 << 1)
#define RETRO_VFS_FILE_ACCESS_READ_WRITE      (RETRO_VFS_FILE_ACCESS_READ | RETRO_VFS_FILE_ACCESS_WRITE)
#define RETRO_VFS_FILE_ACCESS_UPDATE_EXISTING (1 << 2)
#define RETRO_VFS_FILE_ACCESS_HINT_NONE              (0)
#define RETRO_VFS_FILE_ACCESS_HINT_FREQUENT_ACCESS   (1 << 0)
#define RETRO_VFS_FILE_ACCESS_HINT_SEQUENTIAL_BULK   (1 << 1)
#define RETRO_VFS_SEEK_POSITION_START    0
#define RETRO_VFS_SEEK_POSITION_CURRENT  1
#define RETRO_VFS_SEEK_POSITION_END      2
#define RETRO_VFS_STAT_IS_VALID               (1 << 0)
#define RETRO_VFS_STAT_IS_DIRECTORY           (1 << 1)
#define RETRO_VFS_STAT_IS_CHARACTER_SPECIAL   (1 << 2)
#define RETRO_VFS_STAT_IS_READONLY            (1 << 3)
#define RETRO_VFS_COPY_OVERWRITE              (1 << 0)
#define RETRO_VFS_COPY_RUNNING                (0)
#define RETRO_VFS_COPY_DONE                   (1)
#define RETRO_VFS_COPY_FAILED                 (-1)
struct retro_vfs_copy_handle;
typedef const char *(RETRO_CALLCONV *retro_vfs_get_path_t)(struct retro_vfs_file_handle *stream);
typedef struct retro_vfs_file_handle *(RETRO_CALLCONV *retro_vfs_open_t)(const char *path, unsigned mode, unsigned hints);
typedef int (RETRO_CALLCONV *retro_vfs_close_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (RETRO_CALLCONV *retro_vfs_size_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (RETRO_CALLCONV *retro_vfs_truncate_t)(struct retro_vfs_file_handle *stream, int64_t length);
typedef int64_t (RETRO_CALLCONV *retro_vfs_tell_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (RETRO_CALLCONV *retro_vfs_seek_t)(struct retro_vfs_file_handle *stream, int64_t offset, int seek_position);
typedef int64_t (RETRO_CALLCONV *retro_vfs_read_t)(struct retro_vfs_file_handle *stream, void *s, uint64_t len);
typedef int64_t (RETRO_CALLCONV *retro_vfs_write_t)(struct retro_vfs_file_handle *stream, const void *s, uint64_t len);
typedef int (RETRO_CALLCONV *retro_vfs_flush_t)(struct retro_vfs_file_handle *stream);
typedef int (RETRO_CALLCONV *retro_vfs_remove_t)(const char *path);
typedef int (RETRO_CALLCONV *retro_vfs_rename_t)(const char *old_path, const char *new_path);
typedef int (RETRO_CALLCONV *retro_vfs_stat_t)(const char *path, int32_t *size);
typedef int (RETRO_CALLCONV *retro_vfs_stat_64_t)(const char *path, int64_t *size);
typedef int (RETRO_CALLCONV *retro_vfs_set_readonly_t)(const char *path, int readonly);
typedef int (RETRO_CALLCONV *retro_vfs_get_mtime_t)(const char *path, int64_t *mtime);
typedef int (RETRO_CALLCONV *retro_vfs_set_mtime_t)(const char *path, int64_t mtime);
typedef struct retro_vfs_copy_handle *(RETRO_CALLCONV *retro_vfs_copy_begin_t)(const char *src, const char *dst, unsigned flags);
typedef int (RETRO_CALLCONV *retro_vfs_copy_step_t)(struct retro_vfs_copy_handle *handle, int64_t max_bytes, int64_t *bytes_done, int64_t *bytes_total);
typedef int (RETRO_CALLCONV *retro_vfs_copy_close_t)(struct retro_vfs_copy_handle *handle);
typedef int (RETRO_CALLCONV *retro_vfs_mkdir_t)(const char *dir);
typedef struct retro_vfs_dir_handle *(RETRO_CALLCONV *retro_vfs_opendir_t)(const char *dir, bool include_hidden);
typedef bool (RETRO_CALLCONV *retro_vfs_readdir_t)(struct retro_vfs_dir_handle *dirstream);
typedef const char *(RETRO_CALLCONV *retro_vfs_dirent_get_name_t)(struct retro_vfs_dir_handle *dirstream);
typedef bool (RETRO_CALLCONV *retro_vfs_dirent_is_dir_t)(struct retro_vfs_dir_handle *dirstream);
typedef int (RETRO_CALLCONV *retro_vfs_dirent_stat_t)(struct retro_vfs_dir_handle *dirstream, int64_t *size, int64_t *mtime);
typedef int (RETRO_CALLCONV *retro_vfs_closedir_t)(struct retro_vfs_dir_handle *dirstream);
typedef int64_t (RETRO_CALLCONV *retro_vfs_read_at_t)(struct retro_vfs_file_handle *stream, void *s, uint64_t len, int64_t offset);
#define RETRO_VFS_WRITE_AT_APPEND (-1)
typedef int64_t (RETRO_CALLCONV *retro_vfs_write_at_t)(struct retro_vfs_file_handle *stream, const void *s, uint64_t len, int64_t offset);
typedef int64_t (RETRO_CALLCONV *retro_vfs_view_t)(struct retro_vfs_file_handle *stream, uint64_t len, const uint8_t **ptr);
typedef const uint8_t *(RETRO_CALLCONV *retro_vfs_map_t)(struct retro_vfs_file_handle *stream, int64_t *len);
struct retro_vfs_file_identity
{
   uint64_t dev;
   uint64_t size;
   int64_t  mtime;
   int64_t  ctime;
   uint32_t mtime_nsec;
   uint32_t ctime_nsec;
   uint8_t  id[16];
   uint32_t uid;
   uint32_t gid;
   uint16_t perm;
   uint8_t  type;
   uint8_t  flags;
};
#define RETRO_VFS_IDENTITY_REGULAR   1
#define RETRO_VFS_IDENTITY_DIRECTORY 2
#define RETRO_VFS_IDENTITY_OTHER     3
#define RETRO_VFS_IDENTITY_HAS_OWNER (1 << 0)
typedef bool (RETRO_CALLCONV *retro_vfs_identity_t)(struct retro_vfs_file_handle *stream, struct retro_vfs_file_identity *id);
typedef int (RETRO_CALLCONV *retro_vfs_stat_identity_t)(const char *path, struct retro_vfs_file_identity *id);
struct retro_vfs_volume
{
   uint64_t mount;
   uint8_t  kind;
   uint8_t  flags;
};
#define RETRO_VFS_VOLUME_READ_ONLY  (1 << 0)
#define RETRO_VFS_VOLUME_CTIME_KEPT (1 << 1)
#define RETRO_VFS_VOLUME_MOUNT      (1 << 2)
#define RETRO_VFS_VOLUME_FIXED     1
#define RETRO_VFS_VOLUME_REMOVABLE 2
#define RETRO_VFS_VOLUME_REMOTE    3
#define RETRO_VFS_VOLUME_RAM       4
#define RETRO_VFS_VOLUME_WANT_FLAGS (1 << 0)
#define RETRO_VFS_VOLUME_WANT_MOUNT (1 << 1)
#define RETRO_VFS_VOLUME_WANT_KIND  (1 << 2)
typedef bool (RETRO_CALLCONV *retro_vfs_volume_t)(struct retro_vfs_file_handle *stream, unsigned want, struct retro_vfs_volume *vol);
typedef int (RETRO_CALLCONV *retro_vfs_stat_volume_t)(const char *path, unsigned want, struct retro_vfs_volume *vol);
#define RETRO_VFS_VERITY_MAX 64
typedef size_t (RETRO_CALLCONV *retro_vfs_verity_measure_t)(struct retro_vfs_file_handle *stream, uint8_t *digest, size_t cap);
typedef int (RETRO_CALLCONV *retro_vfs_verity_enable_t)(struct retro_vfs_file_handle *stream);
struct retro_vfs_interface
{
	retro_vfs_get_path_t get_path;
	retro_vfs_open_t open;
	retro_vfs_close_t close;
	retro_vfs_size_t size;
	retro_vfs_tell_t tell;
	retro_vfs_seek_t seek;
	retro_vfs_read_t read;
	retro_vfs_write_t write;
	retro_vfs_flush_t flush;
	retro_vfs_remove_t remove;
	retro_vfs_rename_t rename;
   retro_vfs_truncate_t truncate;
   retro_vfs_stat_t stat;
   retro_vfs_mkdir_t mkdir;
   retro_vfs_opendir_t opendir;
   retro_vfs_readdir_t readdir;
   retro_vfs_dirent_get_name_t dirent_get_name;
   retro_vfs_dirent_is_dir_t dirent_is_dir;
   retro_vfs_closedir_t closedir;
   retro_vfs_stat_64_t stat_64;
   retro_vfs_set_readonly_t set_readonly;
   retro_vfs_get_mtime_t get_mtime;
   retro_vfs_set_mtime_t set_mtime;
   retro_vfs_copy_begin_t copy_begin;
   retro_vfs_copy_step_t copy_step;
   retro_vfs_copy_close_t copy_close;
   retro_vfs_dirent_stat_t dirent_stat;
   retro_vfs_read_at_t read_at;
   retro_vfs_write_at_t write_at;
   retro_vfs_view_t view;
   retro_vfs_map_t map;
   retro_vfs_identity_t identity;
   retro_vfs_stat_identity_t stat_identity;
   retro_vfs_volume_t volume;
   retro_vfs_stat_volume_t stat_volume;
   retro_vfs_verity_measure_t verity_measure;
   retro_vfs_verity_enable_t verity_enable;
};
struct retro_vfs_interface_info
{
   uint32_t required_interface_version;
   struct retro_vfs_interface *iface;
};
struct retro_vfs_authorized_location
{
   const char *path;
   const char *label;
   unsigned flags;
};
struct retro_vfs_authorized_locations
{
   const struct retro_vfs_authorized_location *locations;
   size_t count;
};
enum retro_hw_render_interface_type
{
   RETRO_HW_RENDER_INTERFACE_VULKAN     = 0,
   RETRO_HW_RENDER_INTERFACE_D3D9       = 1,
   RETRO_HW_RENDER_INTERFACE_D3D10      = 2,
   RETRO_HW_RENDER_INTERFACE_D3D11      = 3,
   RETRO_HW_RENDER_INTERFACE_D3D12      = 4,
   RETRO_HW_RENDER_INTERFACE_GSKIT_PS2  = 5,
   RETRO_HW_RENDER_INTERFACE_RSX        = 6,
   RETRO_HW_RENDER_INTERFACE_DEKO3D     = 7,
   RETRO_HW_RENDER_INTERFACE_METAL      = 8,
   RETRO_HW_RENDER_INTERFACE_DUMMY      = INT_MAX
};
struct retro_hw_render_interface
{
   enum retro_hw_render_interface_type interface_type;
   unsigned interface_version;
};
typedef void (RETRO_CALLCONV *retro_set_led_state_t)(int led, int state);
struct retro_led_interface
{
   retro_set_led_state_t set_led_state;
};
enum retro_av_enable_flags
{
   RETRO_AV_ENABLE_VIDEO = (1 << 0),
   RETRO_AV_ENABLE_AUDIO = (1 << 1),
   RETRO_AV_ENABLE_FAST_SAVESTATES = (1 << 2),
   RETRO_AV_ENABLE_HARD_DISABLE_AUDIO = (1 << 3),
   RETRO_AV_ENABLE_DUMMY = INT_MAX
};
typedef bool (RETRO_CALLCONV *retro_midi_input_enabled_t)(void);
typedef bool (RETRO_CALLCONV *retro_midi_output_enabled_t)(void);
typedef bool (RETRO_CALLCONV *retro_midi_read_t)(uint8_t *byte);
typedef bool (RETRO_CALLCONV *retro_midi_write_t)(uint8_t byte, uint32_t delta_time);
typedef bool (RETRO_CALLCONV *retro_midi_flush_t)(void);
struct retro_midi_interface
{
   retro_midi_input_enabled_t input_enabled;
   retro_midi_output_enabled_t output_enabled;
   retro_midi_read_t read;
   retro_midi_write_t write;
   retro_midi_flush_t flush;
};
enum retro_hw_render_context_negotiation_interface_type
{
   RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_VULKAN = 0,
   RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_D3D12 = 1,
   RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_D3D11 = 2,
   RETRO_HW_RENDER_CONTEXT_NEGOTIATION_INTERFACE_DUMMY = INT_MAX
};
struct retro_hw_render_context_negotiation_interface
{
   enum retro_hw_render_context_negotiation_interface_type interface_type;
   unsigned interface_version;
};
#define RETRO_SERIALIZATION_QUIRK_INCOMPLETE (1 << 0)
#define RETRO_SERIALIZATION_QUIRK_MUST_INITIALIZE (1 << 1)
#define RETRO_SERIALIZATION_QUIRK_CORE_VARIABLE_SIZE (1 << 2)
#define RETRO_SERIALIZATION_QUIRK_FRONT_VARIABLE_SIZE (1 << 3)
#define RETRO_SERIALIZATION_QUIRK_SINGLE_SESSION (1 << 4)
#define RETRO_SERIALIZATION_QUIRK_ENDIAN_DEPENDENT (1 << 5)
#define RETRO_SERIALIZATION_QUIRK_PLATFORM_DEPENDENT (1 << 6)
#define RETRO_MEMDESC_CONST      (1 << 0)
#define RETRO_MEMDESC_BIGENDIAN  (1 << 1)
#define RETRO_MEMDESC_SYSTEM_RAM (1 << 2)
#define RETRO_MEMDESC_SAVE_RAM   (1 << 3)
#define RETRO_MEMDESC_VIDEO_RAM  (1 << 4)
#define RETRO_MEMDESC_ALIGN_2    (1 << 16)
#define RETRO_MEMDESC_ALIGN_4    (2 << 16)
#define RETRO_MEMDESC_ALIGN_8    (3 << 16)
#define RETRO_MEMDESC_MINSIZE_2  (1 << 24)
#define RETRO_MEMDESC_MINSIZE_4  (2 << 24)
#define RETRO_MEMDESC_MINSIZE_8  (3 << 24)
struct retro_memory_descriptor
{
   uint64_t flags;
   void *ptr;
   size_t offset;
   size_t start;
   size_t select;
   size_t disconnect;
   size_t len;
   const char *addrspace;
};
struct retro_memory_map
{
   const struct retro_memory_descriptor *descriptors;
   unsigned num_descriptors;
};
struct retro_controller_description
{
   const char *desc;
   unsigned id;
};
struct retro_controller_info
{
   const struct retro_controller_description *types;
   unsigned num_types;
};
struct retro_subsystem_memory_info
{
   const char *extension;
   unsigned type;
};
struct retro_subsystem_rom_info
{
   const char *desc;
   const char *valid_extensions;
   bool need_fullpath;
   bool block_extract;
   bool required;
   const struct retro_subsystem_memory_info *memory;
   unsigned num_memory;
};
struct retro_subsystem_info
{
   const char *desc;
   const char *ident;
   const struct retro_subsystem_rom_info *roms;
   unsigned num_roms;
   unsigned id;
};
typedef void (RETRO_CALLCONV *retro_proc_address_t)(void);
typedef retro_proc_address_t (RETRO_CALLCONV *retro_get_proc_address_t)(const char *sym);
struct retro_get_proc_address_interface
{
   retro_get_proc_address_t get_proc_address;
};
enum retro_log_level
{
   RETRO_LOG_DEBUG = 0,
   RETRO_LOG_INFO,
   RETRO_LOG_WARN,
   RETRO_LOG_ERROR,
   RETRO_LOG_DUMMY = INT_MAX
};
typedef void (RETRO_CALLCONV *retro_log_printf_t)(enum retro_log_level level,
      const char *fmt, ...);
struct retro_log_callback
{
   retro_log_printf_t log;
};
#define RETRO_SIMD_SSE      (1 << 0)
#define RETRO_SIMD_SSE2     (1 << 1)
#define RETRO_SIMD_VMX      (1 << 2)
#define RETRO_SIMD_VMX128   (1 << 3)
#define RETRO_SIMD_AVX      (1 << 4)
#define RETRO_SIMD_NEON     (1 << 5)
#define RETRO_SIMD_SSE3     (1 << 6)
#define RETRO_SIMD_SSSE3    (1 << 7)
#define RETRO_SIMD_MMX      (1 << 8)
#define RETRO_SIMD_MMXEXT   (1 << 9)
#define RETRO_SIMD_SSE4     (1 << 10)
#define RETRO_SIMD_SSE42    (1 << 11)
#define RETRO_SIMD_AVX2     (1 << 12)
#define RETRO_SIMD_VFPU     (1 << 13)
#define RETRO_SIMD_PS       (1 << 14)
#define RETRO_SIMD_AES      (1 << 15)
#define RETRO_SIMD_VFPV3    (1 << 16)
#define RETRO_SIMD_VFPV4    (1 << 17)
#define RETRO_SIMD_POPCNT   (1 << 18)
#define RETRO_SIMD_MOVBE    (1 << 19)
#define RETRO_SIMD_CMOV     (1 << 20)
#define RETRO_SIMD_ASIMD    (1 << 21)
#define RETRO_SIMD_AVX512   (1 << 22)
#define RETRO_SIMD_LZCNT    (1 << 23)
#define RETRO_SIMD_PCLMUL   (1 << 24)
#define RETRO_SIMD_CRC32    (1 << 25)
#define RETRO_SIMD_SHA512   (1 << 26)
#define RETRO_SIMD_SHA1     (1 << 27)
#define RETRO_SIMD_SHA256   (1 << 28)
#define RETRO_SIMD_FMA3     (1 << 29)
#define RETRO_SIMD_FMA4     (1 << 30)
typedef uint64_t retro_perf_tick_t;
typedef int64_t retro_time_t;
struct retro_perf_counter
{
   const char *ident;
   retro_perf_tick_t start;
   retro_perf_tick_t total;
   retro_perf_tick_t call_cnt;
   bool registered;
};
typedef retro_time_t (RETRO_CALLCONV *retro_perf_get_time_usec_t)(void);
typedef retro_perf_tick_t (RETRO_CALLCONV *retro_perf_get_counter_t)(void);
typedef uint64_t (RETRO_CALLCONV *retro_get_cpu_features_t)(void);
typedef void (RETRO_CALLCONV *retro_perf_log_t)(void);
typedef void (RETRO_CALLCONV *retro_perf_register_t)(struct retro_perf_counter *counter);
typedef void (RETRO_CALLCONV *retro_perf_start_t)(struct retro_perf_counter *counter);
typedef void (RETRO_CALLCONV *retro_perf_stop_t)(struct retro_perf_counter *counter);
struct retro_perf_callback
{
   retro_perf_get_time_usec_t    get_time_usec;
   retro_get_cpu_features_t      get_cpu_features;
   retro_perf_get_counter_t      get_perf_counter;
   retro_perf_register_t         perf_register;
   retro_perf_start_t            perf_start;
   retro_perf_stop_t             perf_stop;
   retro_perf_log_t              perf_log;
};
enum retro_sensor_action
{
   RETRO_SENSOR_ACCELEROMETER_ENABLE = 0,
   RETRO_SENSOR_ACCELEROMETER_DISABLE,
   RETRO_SENSOR_GYROSCOPE_ENABLE,
   RETRO_SENSOR_GYROSCOPE_DISABLE,
   RETRO_SENSOR_ILLUMINANCE_ENABLE,
   RETRO_SENSOR_ILLUMINANCE_DISABLE,
   RETRO_SENSOR_DUMMY = INT_MAX
};
#define RETRO_SENSOR_ACCELEROMETER_X 0
#define RETRO_SENSOR_ACCELEROMETER_Y 1
#define RETRO_SENSOR_ACCELEROMETER_Z 2
#define RETRO_SENSOR_GYROSCOPE_X 3
#define RETRO_SENSOR_GYROSCOPE_Y 4
#define RETRO_SENSOR_GYROSCOPE_Z 5
#define RETRO_SENSOR_ILLUMINANCE 6
#define RETRO_SENSOR_INDEX_SHIFT 8
#define RETRO_SENSOR_INDEX_MASK ((1u << RETRO_SENSOR_INDEX_SHIFT) - 1u)
#define RETRO_SENSOR_INDEX(id) ((unsigned)(id) >> RETRO_SENSOR_INDEX_SHIFT)
#define RETRO_SENSOR_BASE(id) ((unsigned)(id) & RETRO_SENSOR_INDEX_MASK)
#define RETRO_SENSOR_SUBDEVICE(index, id) \
   ((unsigned)((((unsigned)(index)) << RETRO_SENSOR_INDEX_SHIFT) | ((unsigned)(id))))
typedef bool (RETRO_CALLCONV *retro_set_sensor_state_t)(unsigned port,
      enum retro_sensor_action action, unsigned rate);
typedef float (RETRO_CALLCONV *retro_sensor_get_input_t)(unsigned port, unsigned id);
struct retro_sensor_interface
{
   retro_set_sensor_state_t set_sensor_state;
   retro_sensor_get_input_t get_sensor_input;
};
enum retro_camera_buffer
{
   RETRO_CAMERA_BUFFER_OPENGL_TEXTURE = 0,
   RETRO_CAMERA_BUFFER_RAW_FRAMEBUFFER,
   RETRO_CAMERA_BUFFER_PLANAR,
   RETRO_CAMERA_BUFFER_DUMMY = INT_MAX
};
#define RETRO_CAMERA_PLANAR_FULL_RANGE (1 << 0)
#define RETRO_CAMERA_PLANAR_BT709      (1 << 1)
struct retro_camera_planar_frame
{
   const uint8_t *planes[3];
   size_t strides[3];
   size_t chroma_step;
   unsigned width;
   unsigned height;
   unsigned rotation;
   unsigned flags;
};
typedef bool (RETRO_CALLCONV *retro_camera_start_t)(void);
typedef void (RETRO_CALLCONV *retro_camera_stop_t)(void);
typedef void (RETRO_CALLCONV *retro_camera_lifetime_status_t)(void);
typedef void (RETRO_CALLCONV *retro_camera_frame_raw_framebuffer_t)(const uint32_t *buffer,
      unsigned width, unsigned height, size_t pitch);
typedef void (RETRO_CALLCONV *retro_camera_frame_opengl_texture_t)(unsigned texture_id,
      unsigned texture_target, const float *affine);
typedef void (RETRO_CALLCONV *retro_camera_frame_planar_t)(
      const struct retro_camera_planar_frame *frame);
struct retro_camera_callback
{
   uint64_t caps;
   unsigned width;
   unsigned height;
   retro_camera_start_t start;
   retro_camera_stop_t stop;
   retro_camera_frame_raw_framebuffer_t frame_raw_framebuffer;
   retro_camera_frame_opengl_texture_t frame_opengl_texture;
   retro_camera_lifetime_status_t initialized;
   retro_camera_lifetime_status_t deinitialized;
   retro_camera_frame_planar_t frame_planar;
};
enum retro_capture_status
{
   RETRO_CAPTURE_STATUS_UNKNOWN = 0,
   RETRO_CAPTURE_STATUS_ACTIVE,
   RETRO_CAPTURE_STATUS_STOPPED,
   RETRO_CAPTURE_STATUS_DENIED,
   RETRO_CAPTURE_STATUS_NO_DEVICE,
   RETRO_CAPTURE_STATUS_FAILED,
   RETRO_CAPTURE_STATUS_DUMMY = INT_MAX
};
#define RETRO_CAMERA_INTERFACE_VERSION 2
struct retro_camera_frame_info
{
   int64_t timestamp_usec;
   uint64_t sequence;
};
typedef enum retro_capture_status (RETRO_CALLCONV *retro_camera_get_status_t)(void);
typedef bool (RETRO_CALLCONV *retro_camera_get_frame_info_t)(struct retro_camera_frame_info *info);
struct retro_camera_callback_v2
{
   unsigned interface_version;
   uint64_t caps;
   unsigned width;
   unsigned height;
   retro_camera_frame_raw_framebuffer_t frame_raw_framebuffer;
   retro_camera_frame_opengl_texture_t frame_opengl_texture;
   retro_camera_frame_planar_t frame_planar;
   retro_camera_lifetime_status_t initialized;
   retro_camera_lifetime_status_t deinitialized;
   retro_camera_start_t start;
   retro_camera_stop_t stop;
   retro_camera_get_status_t get_status;
   retro_camera_get_frame_info_t get_frame_info;
};
typedef void (RETRO_CALLCONV *retro_location_set_interval_t)(unsigned interval_ms,
      unsigned interval_distance);
typedef bool (RETRO_CALLCONV *retro_location_start_t)(void);
typedef void (RETRO_CALLCONV *retro_location_stop_t)(void);
typedef bool (RETRO_CALLCONV *retro_location_get_position_t)(double *lat, double *lon,
      double *horiz_accuracy, double *vert_accuracy);
typedef void (RETRO_CALLCONV *retro_location_lifetime_status_t)(void);
struct retro_location_callback
{
   retro_location_start_t         start;
   retro_location_stop_t          stop;
   retro_location_get_position_t  get_position;
   retro_location_set_interval_t  set_interval;
   retro_location_lifetime_status_t initialized;
   retro_location_lifetime_status_t deinitialized;
};
enum retro_rumble_effect
{
   RETRO_RUMBLE_STRONG = 0,
   RETRO_RUMBLE_WEAK = 1,
   RETRO_RUMBLE_DUMMY = INT_MAX
};
typedef bool (RETRO_CALLCONV *retro_set_rumble_state_t)(unsigned port,
      enum retro_rumble_effect effect, uint16_t strength);
struct retro_rumble_interface
{
   retro_set_rumble_state_t set_rumble_state;
};
typedef void (RETRO_CALLCONV *retro_audio_callback_t)(void);
typedef void (RETRO_CALLCONV *retro_audio_set_state_callback_t)(bool enabled);
struct retro_audio_callback
{
   retro_audio_callback_t callback;
   retro_audio_set_state_callback_t set_state;
};
typedef int64_t retro_usec_t;
typedef void (RETRO_CALLCONV *retro_frame_time_callback_t)(retro_usec_t usec);
struct retro_frame_time_callback
{
   retro_frame_time_callback_t callback;
   retro_usec_t reference;
};
typedef void (RETRO_CALLCONV *retro_audio_buffer_status_callback_t)(
      bool active, unsigned occupancy, bool underrun_likely);
struct retro_audio_buffer_status_callback
{
   retro_audio_buffer_status_callback_t callback;
};
#define RETRO_HW_FRAME_BUFFER_VALID ((void*)-1)
typedef void (RETRO_CALLCONV *retro_hw_context_reset_t)(void);
typedef uintptr_t (RETRO_CALLCONV *retro_hw_get_current_framebuffer_t)(void);
typedef retro_proc_address_t (RETRO_CALLCONV *retro_hw_get_proc_address_t)(const char *sym);
enum retro_hw_context_type
{
   RETRO_HW_CONTEXT_NONE             = 0,
   RETRO_HW_CONTEXT_OPENGL           = 1,
   RETRO_HW_CONTEXT_OPENGLES2        = 2,
   RETRO_HW_CONTEXT_OPENGL_CORE      = 3,
   RETRO_HW_CONTEXT_OPENGLES3        = 4,
   RETRO_HW_CONTEXT_OPENGLES_VERSION = 5,
   RETRO_HW_CONTEXT_VULKAN           = 6,
   RETRO_HW_CONTEXT_D3D11            = 7,
   RETRO_HW_CONTEXT_D3D10            = 8,
   RETRO_HW_CONTEXT_D3D12            = 9,
   RETRO_HW_CONTEXT_D3D9             = 10,
   RETRO_HW_CONTEXT_RSX              = 11,
   RETRO_HW_CONTEXT_DEKO3D           = 12,
   RETRO_HW_CONTEXT_METAL            = 13,
   RETRO_HW_CONTEXT_DUMMY = INT_MAX
};
struct retro_hw_render_callback
{
   enum retro_hw_context_type context_type;
   retro_hw_context_reset_t context_reset;
   retro_hw_get_current_framebuffer_t get_current_framebuffer;
   retro_hw_get_proc_address_t get_proc_address;
   bool depth;
   bool stencil;
   bool bottom_left_origin;
   unsigned version_major;
   unsigned version_minor;
   bool cache_context;
   retro_hw_context_reset_t context_destroy;
   bool debug_context;
};
typedef void (RETRO_CALLCONV *retro_keyboard_event_t)(bool down, unsigned keycode,
      uint32_t character, uint16_t key_modifiers);
struct retro_keyboard_callback
{
   retro_keyboard_event_t callback;
};
typedef bool (RETRO_CALLCONV *retro_set_eject_state_t)(bool ejected);
typedef bool (RETRO_CALLCONV *retro_get_eject_state_t)(void);
typedef unsigned (RETRO_CALLCONV *retro_get_image_index_t)(void);
typedef bool (RETRO_CALLCONV *retro_set_image_index_t)(unsigned index);
typedef unsigned (RETRO_CALLCONV *retro_get_num_images_t)(void);
struct retro_game_info;
typedef bool (RETRO_CALLCONV *retro_replace_image_index_t)(unsigned index,
      const struct retro_game_info *info);
typedef bool (RETRO_CALLCONV *retro_add_image_index_t)(void);
typedef bool (RETRO_CALLCONV *retro_set_initial_image_t)(unsigned index, const char *path);
typedef bool (RETRO_CALLCONV *retro_get_image_path_t)(unsigned index, char *s, size_t len);
typedef bool (RETRO_CALLCONV *retro_get_image_label_t)(unsigned index, char *s, size_t len);
struct retro_disk_control_callback
{
   retro_set_eject_state_t set_eject_state;
   retro_get_eject_state_t get_eject_state;
   retro_get_image_index_t get_image_index;
   retro_set_image_index_t set_image_index;
   retro_get_num_images_t  get_num_images;
   retro_replace_image_index_t replace_image_index;
   retro_add_image_index_t add_image_index;
};
struct retro_disk_control_ext_callback
{
   retro_set_eject_state_t set_eject_state;
   retro_get_eject_state_t get_eject_state;
   retro_get_image_index_t get_image_index;
   retro_set_image_index_t set_image_index;
   retro_get_num_images_t  get_num_images;
   retro_replace_image_index_t replace_image_index;
   retro_add_image_index_t add_image_index;
   retro_set_initial_image_t set_initial_image;
   retro_get_image_path_t get_image_path;
   retro_get_image_label_t get_image_label;
};
#define RETRO_NETPACKET_UNRELIABLE  0
#define RETRO_NETPACKET_RELIABLE    (1 << 0)
#define RETRO_NETPACKET_UNSEQUENCED (1 << 1)
#define RETRO_NETPACKET_FLUSH_HINT  (1 << 2)
#define RETRO_NETPACKET_BROADCAST 0xFFFF
typedef void (RETRO_CALLCONV *retro_netpacket_send_t)(int flags, const void* buf, size_t len, uint16_t client_id);
typedef void (RETRO_CALLCONV *retro_netpacket_poll_receive_t)(void);
typedef void (RETRO_CALLCONV *retro_netpacket_start_t)(uint16_t client_id, retro_netpacket_send_t send_fn, retro_netpacket_poll_receive_t poll_receive_fn);
typedef void (RETRO_CALLCONV *retro_netpacket_receive_t)(const void* buf, size_t len, uint16_t client_id);
typedef void (RETRO_CALLCONV *retro_netpacket_stop_t)(void);
typedef void (RETRO_CALLCONV *retro_netpacket_poll_t)(void);
typedef bool (RETRO_CALLCONV *retro_netpacket_connected_t)(uint16_t client_id);
typedef void (RETRO_CALLCONV *retro_netpacket_disconnected_t)(uint16_t client_id);
struct retro_netpacket_callback
{
   retro_netpacket_start_t        start;
   retro_netpacket_receive_t      receive;
   retro_netpacket_stop_t         stop;
   retro_netpacket_poll_t         poll;
   retro_netpacket_connected_t    connected;
   retro_netpacket_disconnected_t disconnected;
   const char* protocol_version;
};
enum retro_pixel_format
{
   RETRO_PIXEL_FORMAT_0RGB1555 = 0,
   RETRO_PIXEL_FORMAT_XRGB8888 = 1,
   RETRO_PIXEL_FORMAT_RGB565   = 2,
   RETRO_PIXEL_FORMAT_XRGB2101010 = 3,
   RETRO_PIXEL_FORMAT_HDR10_2101010 = 4,
   RETRO_PIXEL_FORMAT_SCRGB_RGBA16F = 5,
   RETRO_PIXEL_FORMAT_UNKNOWN  = INT_MAX
};
enum retro_savestate_context
{
   RETRO_SAVESTATE_CONTEXT_NORMAL                 = 0,
   RETRO_SAVESTATE_CONTEXT_RUNAHEAD_SAME_INSTANCE = 1,
   RETRO_SAVESTATE_CONTEXT_RUNAHEAD_SAME_BINARY   = 2,
   RETRO_SAVESTATE_CONTEXT_ROLLBACK_NETPLAY       = 3,
   RETRO_SAVESTATE_CONTEXT_SAME_INSTANCE_MANAGED  = 4,
   RETRO_SAVESTATE_CONTEXT_UNKNOWN                = INT_MAX
};
enum retro_execution_phase
{
   RETRO_EXECUTION_PHASE_RETAINED    = 0,
   RETRO_EXECUTION_PHASE_REPLAY      = 1,
   RETRO_EXECUTION_PHASE_SPECULATIVE = 2,
   RETRO_EXECUTION_PHASE_UNKNOWN     = INT_MAX
};
#define RETRO_SAVESTATE_LIFETIME_VERSION 1
typedef void (RETRO_CALLCONV *retro_savestate_release_t)(const void *data, size_t size);
struct retro_savestate_lifetime
{
   unsigned version;
   retro_savestate_release_t release;
};
struct retro_message
{
   const char *msg;
   unsigned    frames;
};
enum retro_message_target
{
   RETRO_MESSAGE_TARGET_ALL = 0,
   RETRO_MESSAGE_TARGET_OSD,
   RETRO_MESSAGE_TARGET_LOG
};
enum retro_message_type
{
   RETRO_MESSAGE_TYPE_NOTIFICATION = 0,
   RETRO_MESSAGE_TYPE_NOTIFICATION_ALT,
   RETRO_MESSAGE_TYPE_STATUS,
   RETRO_MESSAGE_TYPE_PROGRESS
};
struct retro_message_ext
{
   const char *msg;
   unsigned duration;
   unsigned priority;
   enum retro_log_level level;
   enum retro_message_target target;
   enum retro_message_type type;
   int8_t progress;
};
struct retro_input_descriptor
{
   unsigned port;
   unsigned device;
   unsigned index;
   unsigned id;
   const char *description;
};
struct retro_system_info
{
   const char *library_name;
   const char *library_version;
   const char *valid_extensions;
   bool        need_fullpath;
   bool        block_extract;
};
struct retro_system_content_info_override
{
   const char *extensions;
   bool need_fullpath;
   bool persistent_data;
};
struct retro_game_info_ext
{
   const char *full_path;
   const char *archive_path;
   const char *archive_file;
   const char *dir;
   const char *name;
   const char *ext;
   const char *meta;
   const void *data;
   size_t size;
   bool file_in_archive;
   bool persistent_data;
};
struct retro_game_geometry
{
   unsigned base_width;
   unsigned base_height;
   unsigned max_width;
   unsigned max_height;
   float    aspect_ratio;
};
struct retro_system_timing
{
   double fps;
   double sample_rate;
};
struct retro_system_av_info
{
   struct retro_game_geometry geometry;
   struct retro_system_timing timing;
};
struct retro_variable
{
   const char *key;
   const char *value;
};
struct retro_core_option_display
{
   const char *key;
   bool visible;
};
#define RETRO_NUM_CORE_OPTION_VALUES_MAX 128
struct retro_core_option_value
{
   const char *value;
   const char *label;
};
struct retro_core_option_definition
{
   const char *key;
   const char *desc;
   const char *info;
   struct retro_core_option_value values[RETRO_NUM_CORE_OPTION_VALUES_MAX];
   const char *default_value;
};
#ifdef __PS3__
#undef local
#endif
struct retro_core_options_intl
{
   struct retro_core_option_definition *us;
   struct retro_core_option_definition *local;
};
struct retro_core_option_v2_category
{
   const char *key;
   const char *desc;
   const char *info;
};
struct retro_core_option_v2_definition
{
   const char *key;
   const char *desc;
   const char *desc_categorized;
   const char *info;
   const char *info_categorized;
   const char *category_key;
   struct retro_core_option_value values[RETRO_NUM_CORE_OPTION_VALUES_MAX];
   const char *default_value;
};
struct retro_core_options_v2
{
   struct retro_core_option_v2_category *categories;
   struct retro_core_option_v2_definition *definitions;
};
struct retro_core_options_v2_intl
{
   struct retro_core_options_v2 *us;
   struct retro_core_options_v2 *local;
};
typedef bool (RETRO_CALLCONV *retro_core_options_update_display_callback_t)(void);
struct retro_core_options_update_display_callback
{
   retro_core_options_update_display_callback_t callback;
};
struct retro_game_info
{
   const char *path;
   const void *data;
   size_t      size;
   const char *meta;
};
#define RETRO_MEMORY_ACCESS_WRITE (1 << 0)
#define RETRO_MEMORY_ACCESS_READ (1 << 1)
#define RETRO_MEMORY_TYPE_CACHED (1 << 0)
struct retro_framebuffer
{
   void *data;
   unsigned width;
   unsigned height;
   size_t pitch;
   enum retro_pixel_format format;
   unsigned access_flags;
   unsigned memory_flags;
};
struct retro_fastforwarding_override
{
   float ratio;
   bool fastforward;
   bool notification;
   bool inhibit_toggle;
};
#define RETRO_THROTTLE_NONE              0
#define RETRO_THROTTLE_FRAME_STEPPING    1
#define RETRO_THROTTLE_FAST_FORWARD      2
#define RETRO_THROTTLE_SLOW_MOTION       3
#define RETRO_THROTTLE_REWINDING         4
#define RETRO_THROTTLE_VSYNC             5
#define RETRO_THROTTLE_UNBLOCKED         6
struct retro_throttle_state
{
   unsigned mode;
   float rate;
};
typedef struct retro_microphone retro_microphone_t;
typedef struct retro_microphone_params
{
   unsigned rate;
} retro_microphone_params_t;
typedef retro_microphone_t *(RETRO_CALLCONV *retro_open_mic_t)(const retro_microphone_params_t *params);
typedef void (RETRO_CALLCONV *retro_close_mic_t)(retro_microphone_t *microphone);
typedef bool (RETRO_CALLCONV *retro_get_mic_params_t)(const retro_microphone_t *microphone, retro_microphone_params_t *params);
typedef bool (RETRO_CALLCONV *retro_set_mic_state_t)(retro_microphone_t *microphone, bool state);
typedef bool (RETRO_CALLCONV *retro_get_mic_state_t)(const retro_microphone_t *microphone);
typedef int (RETRO_CALLCONV *retro_read_mic_t)(retro_microphone_t *microphone, int16_t* samples, size_t num_samples);
typedef enum retro_capture_status (RETRO_CALLCONV *retro_get_mic_status_t)(const retro_microphone_t *microphone);
#define RETRO_MICROPHONE_INTERFACE_VERSION 1
#define RETRO_MICROPHONE_INTERFACE_VERSION_2 2
struct retro_microphone_interface
{
   unsigned interface_version;
   retro_open_mic_t open_mic;
   retro_close_mic_t close_mic;
   retro_get_mic_params_t get_params;
   retro_set_mic_state_t set_mic_state;
   retro_get_mic_state_t get_mic_state;
   retro_read_mic_t read_mic;
   retro_get_mic_status_t get_mic_status;
};
enum retro_power_state
{
   RETRO_POWERSTATE_UNKNOWN = 0,
   RETRO_POWERSTATE_DISCHARGING,
   RETRO_POWERSTATE_CHARGING,
   RETRO_POWERSTATE_CHARGED,
   RETRO_POWERSTATE_PLUGGED_IN
};
#define RETRO_POWERSTATE_NO_ESTIMATE (-1)
struct retro_device_power
{
   enum retro_power_state state;
   int seconds;
   int8_t percent;
};
#define RETRO_EXEC_MEM_MODE_UNAVAILABLE  0
#define RETRO_EXEC_MEM_MODE_UNRESTRICTED 1
#define RETRO_EXEC_MEM_MODE_RWX          2
#define RETRO_EXEC_MEM_MODE_WX_TOGGLE    3
#define RETRO_EXEC_MEM_MODE_DUAL_MAP     4
struct retro_exec_mem_alloc
{
   unsigned version;
   size_t   size;
   unsigned mode;
   void    *rx;
   void    *rw;
};
struct retro_exec_mem_free
{
   void *rx;
};
typedef bool (RETRO_CALLCONV *retro_environment_t)(unsigned cmd, void *data);
typedef void (RETRO_CALLCONV *retro_video_refresh_t)(const void *data, unsigned width,
      unsigned height, size_t pitch);
typedef void (RETRO_CALLCONV *retro_audio_sample_t)(int16_t left, int16_t right);
typedef size_t (RETRO_CALLCONV *retro_audio_sample_batch_t)(const int16_t *data,
      size_t frames);
typedef size_t (RETRO_CALLCONV *retro_audio_sample_batch_float_t)(
      const float *data, size_t frames);
struct retro_audio_sample_float_callback
{
   retro_audio_sample_batch_float_t batch;
};
typedef size_t (RETRO_CALLCONV *retro_audio_sample_batch_multi_int16_t)(
      const int16_t *data, size_t frames, unsigned channels, unsigned layout);
typedef size_t (RETRO_CALLCONV *retro_audio_sample_batch_multi_float_t)(
      const float *data, size_t frames, unsigned channels, unsigned layout);
struct retro_audio_sample_multi_callback
{
   retro_audio_sample_batch_multi_int16_t batch_int16;
   retro_audio_sample_batch_multi_float_t batch_float;
};
typedef void (RETRO_CALLCONV *retro_input_poll_t)(void);
typedef int16_t (RETRO_CALLCONV *retro_input_state_t)(unsigned port, unsigned device,
      unsigned index, unsigned id);
RETRO_API void retro_set_environment(retro_environment_t cb);
RETRO_API void retro_set_video_refresh(retro_video_refresh_t cb);
RETRO_API void retro_set_audio_sample(retro_audio_sample_t cb);
RETRO_API void retro_set_audio_sample_batch(retro_audio_sample_batch_t cb);
RETRO_API void retro_set_input_poll(retro_input_poll_t cb);
RETRO_API void retro_set_input_state(retro_input_state_t cb);
RETRO_API void retro_init(void);
RETRO_API void retro_deinit(void);
RETRO_API unsigned retro_api_version(void);
RETRO_API void retro_get_system_info(struct retro_system_info *info);
RETRO_API void retro_get_system_av_info(struct retro_system_av_info *info);
RETRO_API void retro_set_controller_port_device(unsigned port, unsigned device);
RETRO_API void retro_reset(void);
RETRO_API void retro_run(void);
RETRO_API size_t retro_serialize_size(void);
RETRO_API bool retro_serialize(void *data, size_t len);
RETRO_API bool retro_unserialize(const void *data, size_t len);
RETRO_API void retro_cheat_reset(void);
RETRO_API void retro_cheat_set(unsigned index, bool enabled, const char *code);
RETRO_API bool retro_load_game(const struct retro_game_info *game);
RETRO_API bool retro_load_game_special(
  unsigned game_type,
  const struct retro_game_info *info, size_t num_info
);
RETRO_API void retro_unload_game(void);
RETRO_API unsigned retro_get_region(void);
RETRO_API void *retro_get_memory_data(unsigned id);
RETRO_API size_t retro_get_memory_size(unsigned id);
#ifdef __cplusplus
}
#endif
#endif
