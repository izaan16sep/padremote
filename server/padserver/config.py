"""Every tunable and path on the PC side lives here (Rule 10). No magic numbers elsewhere."""

from __future__ import annotations

import os
import socket
from pathlib import Path

APP_NAME = "PadRemote"

# --- Ports and protocol (Section 3, Section 4.1) ---
TCP_PORT = 48650
UDP_PORT = 48651
PROTO_VERSION = 1

# --- Paths (Section 4.3, Section 8) ---
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
LOG_PATH = DATA_DIR / "log.txt"
TOKENS_PATH = DATA_DIR / "tokens.json"
APPS_PATH = DATA_DIR / "apps.json"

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

# --- Pairing (Section 4.3, M7) ---
PIN_DIGITS = 6
SESSION_MIN = 1
SESSION_MAX = (1 << 32) - 1
TOKEN_BYTES = 32               # random token issued after a successful PIN pairing
TOKEN_SALT_BYTES = 16          # per-token salt; only a salted hash is written to disk
PAIR_SCHEME = "padremote"      # QR payload: padremote://pair?host=..&port=..&pin=..&name=..

# --- Discovery (Section 4.3, M7) ---
MDNS_SERVICE_TYPE = "_padremote._tcp.local."
MDNS_PROTOCOL = 1

# --- Firewall (Section 8, M7) ---
FIREWALL_PROFILES = "private,public"
FIREWALL_REMOTE_IP = "LocalSubnet"
FIREWALL_TCP_RULE = "PadRemote TCP"
FIREWALL_UDP_RULE = "PadRemote UDP"
NETSH_TIMEOUT_S = 5.0          # a hung netsh must never stall startup

# --- Tray / Start with Windows (Section 8, M7) ---
REGISTRY_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE = "PadRemote"

# --- Peer policy (Section 8: private ranges only) ---
LAN_NETWORKS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")

# --- PC tab power buttons (Section 7.2) ---
POWER_DELAY_S = 30
HOLD_MS = 1000

# --- PC tab stats and power commands (Section 4.2, 7.2, M6) ---
STATS_INTERVAL_S = 1.0         # one `stats` line a second, only while the phone subscribes
POWER_CMD_TIMEOUT_S = 5.0      # a hung shutdown.exe / rundll32 must not stall the server

# --- Now tab and media (Section 4.2 `now` / `media`, 7.3, M8) ---
MEDIA_SAMPLE_S = 0.5           # the worker thread reads the Windows session this often
MEDIA_PUSH_S = 0.25            # how often the push loop checks for a change
MEDIA_POSITION_S = 1.0         # position refresh while playing
MEDIA_RETRY_S = 10.0           # retry a session manager that was unavailable
MEDIA_VOLUME_STEP = 5          # volup / voldown change
MEDIA_ART_MAX_BYTES = 30_000   # album art on the wire stays below ~30 KB
MEDIA_ART_MAX_PX = 320         # longest side of the resized cover
MEDIA_ART_SOURCE_MAX_BYTES = 8_000_000
MEDIA_ACTIONS = ("playpause", "next", "prev", "mute", "volup", "voldown")

# --- Debug overlay output (Section 8, Section 11) ---
DEBUG_INTERVAL_S = 1.0
JITTER_WINDOW = 1024

# --- tools/udp_test.py defaults (M1 acceptance test) ---
TEST_SEND_HZ = 125
TEST_SECONDS = 5.0
TEST_RADIUS_PX = 200
TEST_REVOLUTIONS = 3.0
TEST_SPIN_S = 0.0015     # sleep until this close to the deadline, then spin
