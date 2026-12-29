/*
 * mupen64plus-input-live.dll
 * Reusable, zero-ROM-patch, zero-focus-stealing, CLOSED-LOOP N64 QA input & RDRAM telemetry plugin.
 * Connects strictly to 127.0.0.1 loopback TCP controller (never 0.0.0.0 / WAN).
 *
 * License: MITNC-1.0
 *
 * Environment variables:
 *   M64P_LIVE_PORT   : TCP port on 127.0.0.1 where the Python QA controller listens (e.g. 19640).
 *   M64P_LIVE_EVERY  : send telemetry / query controller every N GetKeys(0) polls (default 1).
 *   M64P_INPUT_PAK   : controller 0 pak type (1=NONE, 2=MEMPAK [default], 5=RUMBLE).
 *   M64P_LIVE_LOG    : optional diagnostic log path.
 *   M64P_LIVE_DUMP   : optional raw RDRAM telemetry watch spec "name:addr:type,..."
 *                      types: u8,u16,u32,i32,f32 (virtual addr 0x80xxxxxx).
 */

#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <winsock2.h>
#include <ws2tcpip.h>

#define EXPORT __declspec(dllexport)
#define CALL __cdecl

#define M64ERR_SUCCESS      0
#define M64PLUGIN_INPUT     4
#define INPUT_API_VERSION   0x020100
#define PLUGIN_VERSION      0x010000
#define PLUGIN_NONE         1
#define PLUGIN_MEMPAK       2
#define PLUGIN_RUMBLE_PAK   5

#define M64CMD_STOP                 2
#define M64CMD_TAKE_NEXT_SCREENSHOT 7
#define M64P_DBG_PTR_RDRAM          1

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

typedef union {
    uint32_t Value;
    struct {
        unsigned R_DPAD       : 1;
        unsigned L_DPAD       : 1;
        unsigned D_DPAD       : 1;
        unsigned U_DPAD       : 1;
        unsigned START_BUTTON : 1;
        unsigned Z_TRIG       : 1;
        unsigned B_BUTTON     : 1;
        unsigned A_BUTTON     : 1;
        unsigned R_CBUTTON    : 1;
        unsigned L_CBUTTON    : 1;
        unsigned D_CBUTTON    : 1;
        unsigned U_CBUTTON    : 1;
        unsigned R_TRIG       : 1;
        unsigned L_TRIG       : 1;
        unsigned Reserved1    : 1;
        unsigned Reserved2    : 1;
        int      X_AXIS       : 8;
        int      Y_AXIS       : 8;
    };
} BUTTONS;

typedef m64p_error (*fn_CoreDoCommand)(int Command, int ParamInt, void *ParamPtr);
typedef void      *(*fn_DebugMemGetPointer)(int MemType);
typedef uint32_t   (*fn_DebugMemRead32)(uint32_t address);
typedef uint16_t   (*fn_DebugMemRead16)(uint32_t address);
typedef uint8_t    (*fn_DebugMemRead8)(uint32_t address);

typedef enum { WT_U8, WT_U16, WT_U32, WT_I32, WT_F32 } WatchType;
typedef struct {
    char      name[24];
    uint32_t  va;
    WatchType type;
} WatchItem;

#define MAX_WATCH 64

static fn_CoreDoCommand       g_core_cmd = NULL;
static fn_DebugMemGetPointer  g_dbg_ptr  = NULL;
static fn_DebugMemRead32      g_dbg_r32  = NULL;
static fn_DebugMemRead16      g_dbg_r16  = NULL;
static fn_DebugMemRead8       g_dbg_r8   = NULL;

static WatchItem g_watch[MAX_WATCH];
static int       g_num_watch = 0;

static SOCKET    g_sock = INVALID_SOCKET;
static int       g_wsa_ok = 0;
static uint32_t  g_poll = 0;
static int       g_every = 1;
static int       g_pak = PLUGIN_MEMPAK;
static int       g_allow_write = 0;  /* STRICTLY opt-in via M64P_LIVE_ALLOW_DEBUG_SEED=1 */
static uint32_t  g_cur_btns = 0;
static int8_t    g_cur_sx = 0;
static int8_t    g_cur_sy = 0;
static FILE     *g_log = NULL;
static char      g_rxbuf[2048];

static void log_msg(const char *fmt, ...) {
    if (!g_log) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(g_log, fmt, ap);
    va_end(ap);
    fflush(g_log);
}

static uint8_t *get_rdram(void) {
    return g_dbg_ptr ? (uint8_t *)g_dbg_ptr(M64P_DBG_PTR_RDRAM) : NULL;
}

static uint8_t rd8(uint32_t va) {
    uint32_t off = va & 0x00FFFFFFu;
    uint8_t *m = get_rdram();
    if (!m || off >= 0x00800000u) return 0;
    return m[off ^ 3];
}

static uint16_t rd16(uint32_t va) {
    uint32_t off = va & 0x00FFFFFFu;
    uint8_t *m = get_rdram();
    if (!m || off >= 0x007FFFFEu) return 0;
    uint16_t v;
    memcpy(&v, m + (off ^ 2), sizeof(v));
    return v;
}

static uint32_t rd32(uint32_t va) {
    uint32_t off = va & 0x00FFFFFFu;
    uint8_t *m = get_rdram();
    if (!m || off >= 0x007FFFFCu) return 0;
    uint32_t v;
    memcpy(&v, m + off, sizeof(v));
    return v;
}

static void parse_watch(const char *spec) {
    g_num_watch = 0;
    if (!spec || !*spec) return;
    char buf[1024];
    strncpy(buf, spec, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';
    char *tok = strtok(buf, ",");
    while (tok && g_num_watch < MAX_WATCH) {
        char *c1 = strchr(tok, ':');
        char *c2 = c1 ? strchr(c1 + 1, ':') : NULL;
        if (c1 && c2) {
            *c1 = '\0'; *c2 = '\0';
            WatchItem *w = &g_watch[g_num_watch];
            strncpy(w->name, tok, sizeof(w->name) - 1);
            w->name[sizeof(w->name) - 1] = '\0';
            w->va = (uint32_t)strtoul(c1 + 1, NULL, 0);
            if      (strcmp(c2 + 1, "u8")  == 0) w->type = WT_U8;
            else if (strcmp(c2 + 1, "u16") == 0) w->type = WT_U16;
            else if (strcmp(c2 + 1, "u32") == 0) w->type = WT_U32;
            else if (strcmp(c2 + 1, "i32") == 0) w->type = WT_I32;
            else                                 w->type = WT_F32;
            g_num_watch++;
        }
        tok = strtok(NULL, ",");
    }
}

static int connect_local(void) {
    const char *ps = getenv("M64P_LIVE_PORT");
    if (!ps || !*ps) {
        log_msg("[live] No M64P_LIVE_PORT set.\n");
        return 0;
    }
    int port = atoi(ps);
    if (port <= 0 || port > 65535) return 0;

    if (!g_wsa_ok) {
        WSADATA wd;
        if (WSAStartup(MAKEWORD(2, 2), &wd) != 0) return 0;
        g_wsa_ok = 1;
    }
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return 0;
    int nodelay = 1;
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&nodelay, sizeof(nodelay));

    struct sockaddr_in sin;
    memset(&sin, 0, sizeof(sin));
    sin.sin_family = AF_INET;
    sin.sin_port = htons((u_short)port);
    sin.sin_addr.s_addr = htonl(INADDR_LOOPBACK);  /* strictly 127.0.0.1! */

    if (connect(s, (struct sockaddr *)&sin, sizeof(sin)) != 0) {
        log_msg("[live] connect 127.0.0.1:%d failed err=%d\n", port, WSAGetLastError());
        closesocket(s);
        return 0;
    }
    g_sock = s;
    log_msg("[live] Connected to 127.0.0.1:%d (watch=%d, every=%d, rdram_ptr=%p)\n",
            port, g_num_watch, g_every, g_dbg_ptr ? g_dbg_ptr(M64P_DBG_PTR_RDRAM) : NULL);
    return 1;
}

static void exchange_step(uint32_t poll) {
    if (g_sock == INVALID_SOCKET) return;

    char tx[2048];
    int n = snprintf(tx, sizeof(tx), "{\"p\":%u", poll);
    for (int i = 0; i < g_num_watch && n < (int)sizeof(tx) - 80; i++) {
        WatchItem *w = &g_watch[i];
        if (w->type == WT_U8) {
            n += snprintf(tx + n, sizeof(tx) - n, ",\"%s\":%u", w->name, (unsigned)rd8(w->va));
        } else if (w->type == WT_U16) {
            n += snprintf(tx + n, sizeof(tx) - n, ",\"%s\":%u", w->name, (unsigned)rd16(w->va));
        } else if (w->type == WT_U32) {
            n += snprintf(tx + n, sizeof(tx) - n, ",\"%s\":%u", w->name, (unsigned)rd32(w->va));
        } else if (w->type == WT_I32) {
            n += snprintf(tx + n, sizeof(tx) - n, ",\"%s\":%d", w->name, (int32_t)rd32(w->va));
        } else {
            uint32_t u = rd32(w->va);
            float f = 0.0f;
            memcpy(&f, &u, sizeof(f));
            /* Guard NaN/Inf so JSON stays strictly valid */
            if (!(f == f) || f > 1e20f || f < -1e20f) f = 0.0f;
            n += snprintf(tx + n, sizeof(tx) - n, ",\"%s\":%.3f", w->name, (double)f);
        }
    }
    n += snprintf(tx + n, sizeof(tx) - n, "}\n");

    int sent = 0;
    while (sent < n) {
        int r = send(g_sock, tx + sent, n - sent, 0);
        if (r <= 0) {
            closesocket(g_sock);
            g_sock = INVALID_SOCKET;
            return;
        }
        sent += r;
    }

    int got = 0;
    while (got < (int)sizeof(g_rxbuf) - 1) {
        char c;
        int r = recv(g_sock, &c, 1, 0);
        if (r <= 0) {
            closesocket(g_sock);
            g_sock = INVALID_SOCKET;
            return;
        }
        if (c == '\n') break;
        g_rxbuf[got++] = c;
    }
    g_rxbuf[got] = '\0';

    /* Reply format: "<btns> <sx> <sy> <ss> <stop>"
     * NOTE: never call CoreDoCommand(M64CMD_TAKE_NEXT_SCREENSHOT) synchronously inside GetKeys()
     * (can deadlock on core mutex). For ss/stop, use a dedicated lightweight screenshot call or
     * return clean stop flag closing socket so Python ends the process cleanly.
     */
    unsigned int btns = 0;
    int sx = 0, sy = 0, ss = 0, stp = 0;
    if (strncmp(g_rxbuf, "READ ", 5) == 0) {
        unsigned int va = 0, len = 0;
        if (sscanf(g_rxbuf + 5, "%x %u", &va, &len) == 2 && len <= 4096) {
            char hx[8196];
            int p = 0;
            for (unsigned int i = 0; i < len; i++) {
                p += snprintf(hx + p, sizeof(hx) - p, "%02x", (unsigned)rd8(va + i));
            }
            hx[p++] = '\n';
            send(g_sock, hx, p, 0);
            int got2 = 0;
            while (got2 < (int)sizeof(g_rxbuf) - 1) {
                char c;
                int r = recv(g_sock, &c, 1, 0);
                if (r <= 0) { closesocket(g_sock); g_sock = INVALID_SOCKET; return; }
                if (c == '\n') break;
                g_rxbuf[got2++] = c;
            }
            g_rxbuf[got2] = '\0';
        }
    } else if (strncmp(g_rxbuf, "WRITE ", 6) == 0) {
        unsigned int va = 0;
        char hx[512] = {0};
        if (g_allow_write && sscanf(g_rxbuf + 6, "%x %511s", &va, hx) == 2) {
            uint8_t *m = get_rdram();
            size_t n = strlen(hx) / 2;
            for (size_t i = 0; i < n; i++) {
                unsigned int byte_v = 0;
                if (sscanf(hx + i * 2, "%2x", &byte_v) == 1) {
                    uint32_t off = (va + (uint32_t)i) & 0x00FFFFFFu;
                    if (m && off < 0x00800000u) m[off ^ 3] = (uint8_t)byte_v;
                }
            }
            send(g_sock, "OK\n", 3, 0);
        } else {
            send(g_sock, "DENIED\n", 7, 0);
        }
        int got2 = 0;
        while (got2 < (int)sizeof(g_rxbuf) - 1) {
            char c;
            int r = recv(g_sock, &c, 1, 0);
            if (r <= 0) { closesocket(g_sock); g_sock = INVALID_SOCKET; return; }
            if (c == '\n') break;
            g_rxbuf[got2++] = c;
        }
        g_rxbuf[got2] = '\0';
    }
    if (sscanf(g_rxbuf, "%u %d %d %d %d", &btns, &sx, &sy, &ss, &stp) >= 3) {
        if (sx < -127) sx = -127;
        if (sx > 127)  sx = 127;
        if (sy < -127) sy = -127;
        if (sy > 127)  sy = 127;
        g_cur_btns = btns & 0xFFFFu;
        g_cur_sx = (int8_t)sx;
        g_cur_sy = (int8_t)sy;
        (void)ss;
        if (stp) {
            closesocket(g_sock);
            g_sock = INVALID_SOCKET;
        }
    }
}

EXPORT m64p_error CALL PluginStartup(m64p_dynlib_handle CoreLibHandle, void *Context,
                                     void (*DebugCallback)(void *, int, const char *)) {
    (void)Context; (void)DebugCallback;
    const char *lp = getenv("M64P_LIVE_LOG");
    if (lp && *lp && !g_log) g_log = fopen(lp, "w");
    const char *ev = getenv("M64P_LIVE_EVERY");
    if (ev && *ev) { int v = atoi(ev); if (v >= 1 && v <= 60) g_every = v; }
    const char *pk = getenv("M64P_INPUT_PAK");
    if (pk && *pk) { int v = atoi(pk); if (v == 1 || v == 2 || v == 5) g_pak = v; }
    const char *aw = getenv("M64P_LIVE_ALLOW_DEBUG_SEED");
    if (aw && strcmp(aw, "1") == 0) g_allow_write = 1;

    if (CoreLibHandle) {
        HMODULE h = (HMODULE)CoreLibHandle;
        g_core_cmd = (fn_CoreDoCommand)(void *)GetProcAddress(h, "CoreDoCommand");
        g_dbg_ptr  = (fn_DebugMemGetPointer)(void *)GetProcAddress(h, "DebugMemGetPointer");
        g_dbg_r32  = (fn_DebugMemRead32)(void *)GetProcAddress(h, "DebugMemRead32");
        g_dbg_r16  = (fn_DebugMemRead16)(void *)GetProcAddress(h, "DebugMemRead16");
        g_dbg_r8   = (fn_DebugMemRead8)(void *)GetProcAddress(h, "DebugMemRead8");
    }
    parse_watch(getenv("M64P_LIVE_DUMP"));
    log_msg("[live] PluginStartup core=%p cmd=%p r8=%p r16=%p r32=%p watch=%d\n",
            CoreLibHandle, g_core_cmd, g_dbg_r8, g_dbg_r16, g_dbg_r32, g_num_watch);
    return M64ERR_SUCCESS;
}

EXPORT m64p_error CALL PluginShutdown(void) {
    if (g_sock != INVALID_SOCKET) { closesocket(g_sock); g_sock = INVALID_SOCKET; }
    if (g_log) { log_msg("[live] Shutdown polls=%u\n", g_poll); fclose(g_log); g_log = NULL; }
    if (g_wsa_ok) { WSACleanup(); g_wsa_ok = 0; }
    return M64ERR_SUCCESS;
}

EXPORT m64p_error CALL PluginGetVersion(m64p_plugin_type *PluginType, int *PluginVersion,
                                        int *APIVersion, const char **PluginNamePtr, int *Capabilities) {
    if (PluginType)    *PluginType    = M64PLUGIN_INPUT;
    if (PluginVersion) *PluginVersion = PLUGIN_VERSION;
    if (APIVersion)    *APIVersion    = INPUT_API_VERSION;
    if (PluginNamePtr) *PluginNamePtr = "Mupen64Plus Closed-Loop Live QA Plugin (MITNC-1.0)";
    if (Capabilities)  *Capabilities  = 0;
    return M64ERR_SUCCESS;
}

EXPORT void CALL InitiateControllers(CONTROL_INFO ControlInfo) {
    for (int i = 0; i < 4; i++) {
        ControlInfo.Controls[i].Present = (i == 0) ? 1 : 0;
        ControlInfo.Controls[i].RawData = 0;
        ControlInfo.Controls[i].Plugin  = (i == 0) ? g_pak : PLUGIN_NONE;
    }
}

EXPORT void CALL GetKeys(int Control, BUTTONS *Keys) {
    if (!Keys) return;
    Keys->Value = 0;
    if (Control != 0) return;

    uint32_t p = g_poll++;
    if ((p % (uint32_t)g_every) == 0) {
        exchange_step(p);
    }
    BUTTONS out;
    out.Value = g_cur_btns & 0xFFFFu;
    out.X_AXIS = g_cur_sx;
    out.Y_AXIS = g_cur_sy;
    Keys->Value = out.Value;
}

EXPORT void CALL ControllerCommand(int Control, unsigned char *Command) { (void)Control; (void)Command; }
EXPORT void CALL ReadController(int Control, unsigned char *Command) { (void)Control; (void)Command; }

EXPORT int CALL RomOpen(void) {
    g_poll = 0;
    g_cur_btns = 0; g_cur_sx = 0; g_cur_sy = 0;
    connect_local();
    return 1;
}

EXPORT void CALL RomClosed(void) {
    if (g_sock != INVALID_SOCKET) { closesocket(g_sock); g_sock = INVALID_SOCKET; }
    log_msg("[live] RomClosed polls=%u\n", g_poll);
}

EXPORT void CALL SDL_KeyDown(int keymod, int keysym) { (void)keymod; (void)keysym; }
EXPORT void CALL SDL_KeyUp(int keymod, int keysym) { (void)keymod; (void)keysym; }
