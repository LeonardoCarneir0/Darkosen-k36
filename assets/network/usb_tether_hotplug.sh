#!/bin/bash
# usb_tether_hotplug.sh - Automatic USB Tethering & USB Ethernet handler for darkosen-k36
# Supports Android (RNDIS / CDC-NCM / CDC-ECM), iPhone (ipheth), and USB-C/USB-A Ethernet adapters.

export LC_ALL=C
PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

MODE="${1:-}"
TARGET="${2:-}"

log() {
    logger -t usb_tether_hotplug "$*" 2>/dev/null || true
}

case "$MODE" in
    usb-modload)
        [ -n "$TARGET" ] || exit 0
        # Fast path: standard modprobe when uname -r matches vermagic (5.10.160-gc18be26ca0ba-dirty)
        if modprobe -q -b "$TARGET" 2>/dev/null; then
            exit 0
        fi
        # Fallback for out-of-tree drivers whose vermagic differs from the running
        # kernel (e.g. 8821cu/8188eu Wi-Fi built against another 5.10.160-g*-dirty).
        # CONFIG_MODVERSIONS is OFF in this kernel, so insmod -f only bypasses the
        # vermagic *string* check and the module is safe to force-load when it is
        # the same 5.10.160 base. Firmware for these Realtek drivers is embedded
        # in the .ko (no /lib/firmware file needed).
        while read -r kind kopath _; do
            [ "$kind" = "insmod" ] && [ -f "$kopath" ] || continue
            modname="$(basename "$kopath" .ko)"
            if insmod -f "$kopath" 2>/dev/null; then
                log "force-loaded $modname (vermagic override)"
            else
                modprobe -f "$modname" 2>/dev/null && \
                    log "force-loaded $modname via modprobe -f" || \
                    log "FAILED to force-load $modname"
            fi
        done < <(modprobe --show-depends "$TARGET" 2>/dev/null)
        ;;

    net-up)
        IFACE="$TARGET"
        [ -n "$IFACE" ] && [ -e "/sys/class/net/$IFACE" ] || exit 0

        # Skip wireless interfaces (USB Wi-Fi dongles are managed via Wi-Fi menu)
        if [ -d "/sys/class/net/$IFACE/wireless" ] || [ -d "/sys/class/net/$IFACE/phy80211" ]; then
            exit 0
        fi

        log "USB network interface detected: $IFACE"

        # Prevent USB autosuspend from dropping the phone/adapter link
        for p in "/sys/class/net/$IFACE/device/../power/control" \
                 "/sys/bus/usb/devices/usb1/power/control"; do
            [ -w "$p" ] && echo on > "$p" 2>/dev/null || true
        done

        ip link set dev "$IFACE" up 2>/dev/null || true

        # Prefer NetworkManager (Debian 13 default in dArkOSen). A brand-new USB
        # interface has no connection profile, so create a DHCP auto-connect one
        # before trying to bring it up (nmcli device connect alone would fail).
        if command -v nmcli >/dev/null 2>&1 && systemctl is-active --quiet NetworkManager 2>/dev/null; then
            nmcli device set "$IFACE" managed yes >/dev/null 2>&1 || true
            con="k36-$IFACE"
            nmcli connection add type ethernet ifname "$IFACE" con-name "$con" \
                autoconnect yes ipv4.method auto ipv6.method auto >/dev/null 2>&1 || true
            nmcli connection up "$con" >/dev/null 2>&1 || \
                nmcli device connect "$IFACE" >/dev/null 2>&1 || true
        fi

        # Wait up to 6s for an IPv4 address
        for _ in 1 2 3 4 5 6; do
            if ip -4 addr show dev "$IFACE" 2>/dev/null | grep -q "inet "; then
                log "$IFACE connected via DHCP"
                exit 0
            fi
            sleep 1
        done

        # Fallback DHCP clients: dhclient -> udhcpc -> dhcpcd
        if command -v dhclient >/dev/null 2>&1; then
            log "Running dhclient fallback on $IFACE"
            dhclient -1 "$IFACE" >/dev/null 2>&1 || true
        elif command -v udhcpc >/dev/null 2>&1; then
            log "Running udhcpc fallback on $IFACE"
            udhcpc -i "$IFACE" -n -q >/dev/null 2>&1 || true
        elif command -v dhcpcd >/dev/null 2>&1; then
            log "Running dhcpcd fallback on $IFACE"
            dhcpcd -n "$IFACE" >/dev/null 2>&1 || true
        fi

        if ip -4 addr show dev "$IFACE" 2>/dev/null | grep -q "inet "; then
            log "$IFACE connected after DHCP fallback"
        else
            log "$IFACE up but no IPv4 address (no DHCP client available?)"
        fi
        ;;
esac
exit 0
