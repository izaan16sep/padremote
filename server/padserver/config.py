"""Every tunable and path on the PC side lives here (Rule 10). No magic numbers elsewhere."""

from __future__ import annotations

import os
import socket
from pathlib import Path

APP_NAME = "PadRemote"

# --- Ports and protocol (Section 3, Section 4.1) ---
TCP_PORT = 48650
UDP_PORT = 48651
STUDIO_IPC_PORT = 48652
PROTO_VERSION = 2
LEGACY_PROTO_VERSION = 1

# --- Paths (Section 4.3, Section 8) ---
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
LOG_PATH = DATA_DIR / "log.txt"
TOKENS_PATH = DATA_DIR / "tokens.json"
TLS_CERT_PATH = DATA_DIR / "padremote.crt"
TLS_KEY_PATH = DATA_DIR / "padremote.key"
APPS_PATH = DATA_DIR / "apps.json"
SETTINGS_PATH = DATA_DIR / "settings.json"
NATIVE_SETTINGS_JOURNAL_PATH = DATA_DIR / "settings_journal.json"
STUDIO_TOKEN_PATH = DATA_DIR / "studio.token"
STUDIO_SCENES_PATH = DATA_DIR / "studio" / "scenes"
ISLAND_PROFILES_PATH = DATA_DIR / "studio" / "island_profiles"
MACROS_PATH = DATA_DIR / "macros.json"
WALLPAPERS_PATH = DATA_DIR / "wallpapers"
WINDOW_LAYOUT_PATH = DATA_DIR / "window_layout.json"
ISLAND_NOTES_PATH = DATA_DIR / "island" / "notes.json"
ISLAND_SHELF_PATH = DATA_DIR / "island" / "shelf.json"

LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 3

PC_NAME = socket.gethostname()

# --- Automatic pointer settings (Section 5.6.1, C-02) ---
MOUSE_AUTOFIX = True           # turn off Enhance pointer precision while the server runs
MOUSE_SPEED_TARGET = 10        # 6th of 11 positions = 1:1, no Windows pointer scaling
MOUSE_BACKUP_PATH = DATA_DIR / "mouse_backup.json"

# --- PC performance mode (Section 5.6.2, C-14) ---
PERFORMANCE_AUTOFIX = True     # keep awake, High performance plan, Wi-Fi max while running
PERFORMANCE_BACKUP_PATH = DATA_DIR / "performance_backup.json"
POWERCFG_TIMEOUT_S = 5.0       # a refused or hung powercfg must never stall startup

# --- Datagram handling (Section 4.1, Section 5.6) ---
MAX_DATAGRAM = 1400
SO_RCVBUF_BYTES = 65536  # small on purpose: a deep buffer only adds queueing delay
DRAIN_MAX = 256          # cap on extra packets summed into one SendInput
SEQ_MOD = 1 << 16
SEQ_HALF = 1 << 15

# --- Heartbeat (Section 4.2) ---
HEARTBEAT_S = 2.0
TIMEOUT_S = 6.0
# C-13: while the phone says it is in the background / screen off, be patient (60 s).
BG_TIMEOUT_S = 60.0
HELLO_TIMEOUT_S = 5.0
TLS_HANDSHAKE_TIMEOUT_S = 5.0

# --- Pairing (Section 4.3, M7) ---
PIN_DIGITS = 6
SESSION_MIN = 1
SESSION_MAX = (1 << 32) - 1
TOKEN_BYTES = 32               # random token issued after a successful PIN pairing
TOKEN_SALT_BYTES = 16          # per-token salt; only a salted hash is written to disk
UDP_KEY_BYTES = 32
PAIR_SCHEME = "padremote"      # QR payload: padremote://pair?host=..&port=..&pin=..&name=..
PAIR_WINDOW_S = 300.0
PIN_MAX_TRIES = 5
PIN_LOCK_S = 60.0

# --- Discovery (Section 4.3, M7) ---
MDNS_SERVICE_TYPE = "_padremote._tcp.local."
MDNS_PROTOCOL = PROTO_VERSION

# --- Firewall (Section 8, M7) ---
FIREWALL_PROFILES = "private,public"
FIREWALL_REMOTE_IP = "LocalSubnet"
FIREWALL_TCP_RULE = "PadRemote TCP"
FIREWALL_UDP_RULE = "PadRemote UDP"
NETSH_TIMEOUT_S = 5.0          # a hung netsh must never stall startup

# --- Tray / Start with Windows (Section 8, M7) ---
REGISTRY_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE = "PadRemote"
# How long startup waits for pystray/Tk to report that the tray icon or QR window
# really appeared. The first Tk import on a cold machine can take a few seconds; this
# only bounds the report, never the server itself.
UI_START_TIMEOUT_S = 5.0

# --- Peer policy (Section 8: private ranges only) ---
LAN_NETWORKS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")

# --- PC tab power buttons (Section 7.2) ---
POWER_DELAY_S = 30
HOLD_MS = 1000

# --- PC tab stats, power commands and media (Sections 4.2, 7.2, M6/M8) ---
STATS_INTERVAL_S = 1.0         # one `stats` line a second, only while the phone subscribes
POWER_CMD_TIMEOUT_S = 5.0      # a hung shutdown.exe / rundll32 must not stall the server
MEDIA_POLL_S = 1.0             # media changes and subscribed playback position checks
MEDIA_ART_MAX_BYTES = 30_720   # maximum compressed JPEG sent over TCP
DESKTOP_CONTROL_ENABLED = True   # M22 TLS/protocol v2 now protects desktop commands
MEDIA_SOURCE_ART_MAX_BYTES = 10_000_000  # cap source art before decoding it
MEDIA_ART_DIMENSION = 320
MEDIA_ART_QUALITIES = (85, 70, 55, 40)
MEDIA_ART_SCALE = 0.75
MEDIA_VOLUME_STEP = 0.05
APP_POLL_S = 1.0               # reload apps.json and push changes to the connected phone
DESK_RATE_LIMIT_S = 1.0        # scene activation throttle
CLIPBOARD_SYNC_MAX_CHARS = 16_384
DESK_THUMB_MAX_BYTES = 30_720
DESK_THUMB_SOURCE_MAX_BYTES = 20 * 1024 * 1024
ISLAND_PAD_ACTIVE_S = 2.0
ISLAND_PEEK_S = 3.0
ISLAND_SHELF_MAX_ITEMS = 40
ISLAND_IDLE_TICK_S = 1.0
CLIP_MAX_ITEMS = 25
CLIP_MAX_CHARS = 2000

# --- Debug overlay output (Section 8, Section 11) ---
DEBUG_INTERVAL_S = 1.0
JITTER_WINDOW = 1024

# --- tools/udp_test.py defaults (M1 acceptance test) ---
TEST_SEND_HZ = 125
TEST_SECONDS = 5.0
TEST_RADIUS_PX = 200
TEST_REVOLUTIONS = 3.0
TEST_SPIN_S = 0.0015     # sleep until this close to the deadline, then spin
