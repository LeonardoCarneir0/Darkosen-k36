#!/bin/bash
# k36_ram_autoset.sh — Safe post-boot RAM frequency promotion for darkosen-k36
# Bootloader + kernel start safely at 328 MHz (system-status-freq = 328000 kHz).
# Once userspace is up, this service promotes DMC to 528 MHz (or the target set
# in /boot/ram_freq.txt or /etc/dmc-settings.conf) with crash-loop protection!

export LC_ALL=C
PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
DMC="/sys/class/devfreq/dmc"
STAMP="/boot/.ram_oc_inflight"

log() { echo "k36_ram_autoset: $*"; }

if [ ! -d "$DMC" ]; then
    log "DMC devfreq node not present; skipping."
    exit 0
fi

# Determine target frequency (default: 528 MHz)
TARGET_HZ="528000000"
GOV="performance"

if [ -f /etc/dmc-settings.conf ]; then
    # shellcheck disable=SC1091
    . /etc/dmc-settings.conf 2>/dev/null || true
    [ -n "${FREQ:-}" ] && TARGET_HZ="$FREQ"
    [ -n "${DMC_GOV:-}" ] && GOV="$DMC_GOV"
fi

if [ -f /boot/ram_freq.txt ]; then
    BOOT_FREQ="$(tr -d '\r\n ' < /boot/ram_freq.txt 2>/dev/null || true)"
    case "$BOOT_FREQ" in
        328|328000000) TARGET_HZ="328000000"; GOV="dmc_ondemand" ;;
        450|450000000) TARGET_HZ="450000000"; GOV="performance" ;;
        528|528000000) TARGET_HZ="528000000"; GOV="performance" ;;
        666|666000000) TARGET_HZ="666000000"; GOV="performance" ;;
    esac
fi

# Crash-loop guard: if a previous promotion froze within the first 8 seconds of applying,
# fall back automatically to safe 328 MHz and persist 328000000 so the console never bootloops!
if [ -f "$STAMP" ] && [ "$TARGET_HZ" != "328000000" ]; then
    PREV="$(tr -d '\r\n ' < "$STAMP" 2>/dev/null || echo '?')"
    rm -f "$STAMP" 2>/dev/null || true
    echo "328000000" > /boot/ram_freq.txt 2>/dev/null || true
    sync
    log "WARNING: previous RAM promotion ($PREV Hz) interrupted! Falling back to safe 328 MHz."
    TARGET_HZ="328000000"
    GOV="dmc_ondemand"
fi

AVAIL="$(cat "$DMC/available_frequencies" 2>/dev/null || true)"
if [ -n "$AVAIL" ] && ! printf ' %s ' "$AVAIL" | grep -q " ${TARGET_HZ} "; then
    log "Target ${TARGET_HZ} Hz not in available_frequencies ($AVAIL); keeping current clock."
    exit 0
fi

if [ "$TARGET_HZ" = "328000000" ]; then
    echo "194000000" > "$DMC/min_freq" 2>/dev/null || true
    echo "328000000" > "$DMC/max_freq" 2>/dev/null || true
    echo "dmc_ondemand" > "$DMC/governor" 2>/dev/null || true
    CUR="$(cat "$DMC/cur_freq" 2>/dev/null || echo 328000000)"
    log "RAM running in safe mode: $((CUR / 1000000)) MHz (dmc_ondemand)"
    exit 0
fi

# Mark transition in-flight on /boot before raising clock above 328 MHz
if mountpoint -q /boot 2>/dev/null; then
    printf '%s\n' "$TARGET_HZ" > "$STAMP" 2>/dev/null || true
    sync
fi

# Step up gradually (328 -> 450 -> 528) for clean PLL/FSP voltage settling
if [ "$TARGET_HZ" -gt 450000000 ] && printf ' %s ' "$AVAIL" | grep -q " 450000000 "; then
    echo "performance" > "$DMC/governor" 2>/dev/null || true
    echo "450000000" > "$DMC/max_freq" 2>/dev/null || true
    echo "450000000" > "$DMC/min_freq" 2>/dev/null || true
    sleep 0.3
fi

echo "$GOV" > "$DMC/governor" 2>/dev/null || true
echo "$TARGET_HZ" > "$DMC/max_freq" 2>/dev/null || true
echo "$TARGET_HZ" > "$DMC/min_freq" 2>/dev/null || true

CUR="$(cat "$DMC/cur_freq" 2>/dev/null || echo 0)"
log "Promoted RAM from 328 MHz boot clock to $((CUR / 1000000)) MHz (target=$((TARGET_HZ / 1000000)) MHz, gov=$GOV)"

# Hold watch window for 5s and verify 8 MB RAM integrity before clearing crash-loop stamp
dd if=/dev/urandom of=/dev/shm/.k36_ram_chk1 bs=1M count=8 status=none 2>/dev/null || true
H1="$(sha256sum /dev/shm/.k36_ram_chk1 2>/dev/null | awk '{print $1}')"
cp /dev/shm/.k36_ram_chk1 /dev/shm/.k36_ram_chk2 2>/dev/null || true
H2="$(sha256sum /dev/shm/.k36_ram_chk2 2>/dev/null | awk '{print $1}')"
rm -f /dev/shm/.k36_ram_chk1 /dev/shm/.k36_ram_chk2 2>/dev/null || true

if [ -n "$H1" ] && [ "$H1" != "$H2" ]; then
    log "ERROR: SHA-256 mismatch at $((CUR / 1000000)) MHz! Reverting to 328 MHz."
    echo "194000000" > "$DMC/min_freq" 2>/dev/null || true
    echo "328000000" > "$DMC/max_freq" 2>/dev/null || true
    echo "dmc_ondemand" > "$DMC/governor" 2>/dev/null || true
    echo "328000000" > /boot/ram_freq.txt 2>/dev/null || true
fi

sleep 4
if [ -f "$STAMP" ]; then
    rm -f "$STAMP" 2>/dev/null || true
    sync
fi
exit 0
