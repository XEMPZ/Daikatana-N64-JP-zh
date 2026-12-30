/*
 * mupen64plus-input-script.dll
 * Reusable, zero-ROM-patch, zero-focus-stealing, deterministic N64 input plugin
 * implementing the Mupen64Plus v2.0 Input Plugin ABI.
 *
 * License: MITNC-1.0
 *
 * Environment variables:
 *   M64P_INPUT_SCRIPT : path to script file (lines: "<start> <end> <btns> <sx> <sy>")
 *                       <start>/<end> are inclusive/exclusive poll indices (0-based GetKeys(0) count).
 *                       <btns> accepts hex (0x80), decimal, or '|'-separated names:
 *                         A, B, Z, START, DU, DD, DL, DR, L, R, CU, CD, CL, CR, NONE
 *                       <sx>, <sy> are signed analog stick ints in [-80, 80] (clamped to [-127, 127]).
 *   M64P_INPUT_LOG    : optional path to write diagnostic log (poll count, state changes).
 *   M64P_INPUT_PAK    : optional pak type for Controller 0 (1=NONE, 2=MEMPAK [default], 5=RUMBLE).
 *   M64P_INPUT_PORT   : optional controller port index (default 0).
 */

#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#define CALL __cdecl
#else
#define EXPORT __attribute__((visibility("default")))
#define CALL
#endif

#define M64ERR_SUCCESS      0
#define M64PLUGIN_INPUT     4
#define INPUT_API_VERSION   0x020100
#define PLUGIN_VERSION      0x010000

#define PLUGIN_NONE         1
#define PLUGIN_MEMPAK       2
#define PLUGIN_RUMBLE_PAK   5

typedef void *m64p_dynlib_handle;
typedef int   m64p_error;
typedef int   m64p_plugin_type;

typedef struct {
    int Present;
    int RawData;
    int Plugin;
} CONTROL;

typedef struct {
    CONTROL *Controls;
} CONTROL_INFO;

/* Standard Mupen64Plus BUTTONS bitfield layout (little-endian x86/x64) */
typedef union {
    uint32_t Value;
    struct {
        unsigned R_DPAD       : 1;  /* bit 0  */
        unsigned L_DPAD       : 1;  /* bit 1  */
        unsigned D_DPAD       : 1;  /* bit 2  */
        unsigned U_DPAD       : 1;  /* bit 3  */
        unsigned START_BUTTON : 1;  /* bit 4  */
        unsigned Z_TRIG       : 1;  /* bit 5  */
        unsigned B_BUTTON     : 1;  /* bit 6  */
        unsigned A_BUTTON     : 1;  /* bit 7  */
        unsigned R_CBUTTON    : 1;  /* bit 8  */
        unsigned L_CBUTTON    : 1;  /* bit 9  */
        unsigned D_CBUTTON    : 1;  /* bit 10 */
        unsigned U_CBUTTON    : 1;  /* bit 11 */
        unsigned R_TRIG       : 1;  /* bit 12 */
        unsigned L_TRIG       : 1;  /* bit 13 */
        unsigned Reserved1    : 1;  /* bit 14 */
        unsigned Reserved2    : 1;  /* bit 15 */
        int      X_AXIS       : 8;  /* bits 16..23 */
        int      Y_AXIS       : 8;  /* bits 24..31 */
    };
} BUTTONS;

typedef struct {
    uint32_t start;
    uint32_t end;
    uint32_t btns;
    int8_t   sx;
    int8_t   sy;
} ScriptEvent;

#define MAX_EVENTS 4096

static ScriptEvent g_events[MAX_EVENTS];
static int         g_num_events = 0;
static uint32_t    g_poll_count = 0;
static uint32_t    g_last_value = 0xFFFFFFFFu;
static int         g_port = 0;
static int         g_pak = PLUGIN_MEMPAK;
static FILE       *g_log = NULL;
static int         g_initialized = 0;

static void log_msg(const char *fmt, ...) {
    if (!g_log) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(g_log, fmt, ap);
    va_end(ap);
    fflush(g_log);
}

static uint32_t parse_btn_token(const char *tok) {
    if (!tok || !*tok) return 0;
    if (isdigit((unsigned char)tok[0])) {
        return (uint32_t)strtoul(tok, NULL, 0);
    }
    if (_stricmp(tok, "NONE") == 0 || _stricmp(tok, "0") == 0) return 0;
    if (_stricmp(tok, "DR") == 0 || _stricmp(tok, "DPAD_R") == 0) return (1u << 0);
    if (_stricmp(tok, "DL") == 0 || _stricmp(tok, "DPAD_L") == 0) return (1u << 1);
    if (_stricmp(tok, "DD") == 0 || _stricmp(tok, "DPAD_D") == 0) return (1u << 2);
    if (_stricmp(tok, "DU") == 0 || _stricmp(tok, "DPAD_U") == 0) return (1u << 3);
    if (_stricmp(tok, "START") == 0 || _stricmp(tok, "S") == 0)   return (1u << 4);
    if (_stricmp(tok, "Z") == 0)                                   return (1u << 5);
    if (_stricmp(tok, "B") == 0)                                   return (1u << 6);
    if (_stricmp(tok, "A") == 0)                                   return (1u << 7);
    if (_stricmp(tok, "CR") == 0 || _stricmp(tok, "C_R") == 0)    return (1u << 8);
    if (_stricmp(tok, "CL") == 0 || _stricmp(tok, "C_L") == 0)    return (1u << 9);
    if (_stricmp(tok, "CD") == 0 || _stricmp(tok, "C_D") == 0)    return (1u << 10);
    if (_stricmp(tok, "CU") == 0 || _stricmp(tok, "C_U") == 0)    return (1u << 11);
    if (_stricmp(tok, "R") == 0)                                   return (1u << 12);
    if (_stricmp(tok, "L") == 0)                                   return (1u << 13);
    return 0;
}

static uint32_t parse_btns(const char *s) {
    uint32_t mask = 0;
    char buf[256];
    strncpy(buf, s, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';
    char *p = strtok(buf, "|+,");
    while (p) {
        mask |= parse_btn_token(p);
        p = strtok(NULL, "|+,");
    }
    return mask;
}

static void load_config_and_script(void) {
    const char *log_path = getenv("M64P_INPUT_LOG");
    if (log_path && *log_path && !g_log) {
        g_log = fopen(log_path, "w");
    }
    const char *env_pak = getenv("M64P_INPUT_PAK");
    if (env_pak && *env_pak) {
        int v = atoi(env_pak);
        if (v == PLUGIN_NONE || v == PLUGIN_MEMPAK || v == PLUGIN_RUMBLE_PAK)
            g_pak = v;
    }
    const char *env_port = getenv("M64P_INPUT_PORT");
    if (env_port && *env_port) {
        int p = atoi(env_port);
        if (p >= 0 && p < 4) g_port = p;
    }

    g_num_events = 0;
    const char *path = getenv("M64P_INPUT_SCRIPT");
    if (!path || !*path) {
        log_msg("[input-script] No M64P_INPUT_SCRIPT set; neutral input.\n");
        return;
    }
    FILE *fp = fopen(path, "r");
    if (!fp) {
        log_msg("[input-script] ERROR: cannot open script: %s\n", path);
        return;
    }
    char line[512];
    while (fgets(line, sizeof(line), fp) && g_num_events < MAX_EVENTS) {
        char *p = line;
        while (*p && isspace((unsigned char)*p)) p++;
        if (!*p || *p == '#') continue;
        unsigned int start = 0, end = 0;
        char btok[256] = {0};
        int sx = 0, sy = 0;
        int n = sscanf(p, "%u %u %255s %d %d", &start, &end, btok, &sx, &sy);
        if (n >= 3) {
            if (sx < -127) sx = -127;
            if (sx > 127)  sx = 127;
            if (sy < -127) sy = -127;
            if (sy > 127)  sy = 127;
            g_events[g_num_events].start = start;
            g_events[g_num_events].end   = end;
            g_events[g_num_events].btns  = parse_btns(btok);
            g_events[g_num_events].sx    = (int8_t)sx;
            g_events[g_num_events].sy    = (int8_t)sy;
            g_num_events++;
        }
    }
    fclose(fp);
    log_msg("[input-script] Loaded %d events from %s (port=%d, pak=%d)\n",
            g_num_events, path, g_port, g_pak);
}

EXPORT m64p_error CALL PluginStartup(m64p_dynlib_handle CoreLibHandle, void *Context,
                                     void (*DebugCallback)(void *, int, const char *)) {
    (void)CoreLibHandle; (void)Context; (void)DebugCallback;
    g_initialized = 1;
    load_config_and_script();
    return M64ERR_SUCCESS;
}

EXPORT m64p_error CALL PluginShutdown(void) {
    if (g_log) {
        log_msg("[input-script] Shutdown after %u polls.\n", g_poll_count);
        fclose(g_log);
        g_log = NULL;
    }
    g_initialized = 0;
    return M64ERR_SUCCESS;
}

EXPORT m64p_error CALL PluginGetVersion(m64p_plugin_type *PluginType, int *PluginVersion,
                                        int *APIVersion, const char **PluginNamePtr, int *Capabilities) {
    if (PluginType)    *PluginType    = M64PLUGIN_INPUT;
    if (PluginVersion) *PluginVersion = PLUGIN_VERSION;
    if (APIVersion)    *APIVersion    = INPUT_API_VERSION;
    if (PluginNamePtr) *PluginNamePtr = "Mupen64Plus Deterministic Script Input (MITNC-1.0)";
    if (Capabilities)  *Capabilities  = 0;
    return M64ERR_SUCCESS;
}

EXPORT void CALL InitiateControllers(CONTROL_INFO ControlInfo) {
    for (int i = 0; i < 4; i++) {
        ControlInfo.Controls[i].Present = (i == g_port) ? 1 : 0;
        ControlInfo.Controls[i].RawData = 0;
        ControlInfo.Controls[i].Plugin  = (i == g_port) ? g_pak : PLUGIN_NONE;
    }
    log_msg("[input-script] InitiateControllers: port=%d Present=1 Plugin=%d\n", g_port, g_pak);
}

EXPORT void CALL GetKeys(int Control, BUTTONS *Keys) {
    if (!Keys) return;
    Keys->Value = 0;
    if (Control != g_port) return;

    uint32_t poll = g_poll_count++;
    uint32_t btns = 0;
    int8_t sx = 0, sy = 0;

    for (int i = 0; i < g_num_events; i++) {
        if (poll >= g_events[i].start && poll < g_events[i].end) {
            btns |= g_events[i].btns;
            if (g_events[i].sx != 0) sx = g_events[i].sx;
            if (g_events[i].sy != 0) sy = g_events[i].sy;
        }
    }

    BUTTONS out;
    out.Value = btns & 0xFFFFu;
    out.X_AXIS = sx;
    out.Y_AXIS = sy;
    Keys->Value = out.Value;

    if (out.Value != g_last_value) {
        log_msg("[poll %5u] btns=0x%04X sx=%d sy=%d\n", poll, btns & 0xFFFFu, (int)sx, (int)sy);
        g_last_value = out.Value;
    }
}

EXPORT void CALL ControllerCommand(int Control, unsigned char *Command) {
    (void)Control; (void)Command;
}

EXPORT void CALL ReadController(int Control, unsigned char *Command) {
    (void)Control; (void)Command;
}

EXPORT int CALL RomOpen(void) {
    g_poll_count = 0;
    g_last_value = 0xFFFFFFFFu;
    log_msg("[input-script] RomOpen (events=%d)\n", g_num_events);
    return 1;
}

EXPORT void CALL RomClosed(void) {
    log_msg("[input-script] RomClosed (total polls=%u)\n", g_poll_count);
}

EXPORT void CALL SDL_KeyDown(int keymod, int keysym) {
    (void)keymod; (void)keysym;
}

EXPORT void CALL SDL_KeyUp(int keymod, int keysym) {
    (void)keymod; (void)keysym;
}
