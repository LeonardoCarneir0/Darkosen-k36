#!/bin/bash
# ==============================================================================
# Diagnostico_WiFi.sh
# Identifica o chip do adaptador Wi-Fi USB plugado no R36S / K36, tenta
# carregar o driver correto (mesmo com vermagic diferente do kernel) e mostra
# se a interface wlan0 subiu. Grava o relatorio em:
#       /roms/tools/RELATORIO_WIFI.txt
# ==============================================================================

if [ "$(id -u)" -ne 0 ]; then
    exec sudo -- "$0" "$@"
fi

export LC_ALL=C
export TERM=linux
CURR_TTY="/dev/tty1"
[ -w "$CURR_TTY" ] || CURR_TTY="/dev/null"

SELF_DIR="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")"
OUT_ROMS="$SELF_DIR/RELATORIO_WIFI.txt"
TMP_REPORT="/tmp/relatorio_wifi.txt"
UNAME_R="$(uname -r)"

printf "\033c" > "$CURR_TTY" 2>/dev/null
printf "====================================================\n" > "$CURR_TTY" 2>/dev/null
printf "  DIAGNOSTICO WI-FI USB - R36S / K36\n" > "$CURR_TTY" 2>/dev/null
printf "====================================================\n" > "$CURR_TTY" 2>/dev/null
printf "Procurando adaptador Wi-Fi USB...\n" > "$CURR_TTY" 2>/dev/null

{
    echo "========================================================================"
    echo " RELATORIO WI-FI USB - R36S / K36"
    echo " Data: $(date '+%Y-%m-%d %H:%M:%S')"
    echo " Kernel: $(uname -a)"
    echo "========================================================================"
    echo ""

    # 1. Lista os dispositivos USB presentes (VID:PID)
    echo ">>> [1] DISPOSITIVOS USB DETECTADOS (VID:PID)"
    if [ -r /proc/bus/usb/devices ]; then
        grep -E '^(P:|S:  Product=|I:)' /proc/bus/usb/devices 2>/dev/null
    else
        echo "AVISO: /proc/bus/usb/devices indisponivel."
    fi
    echo ""

    # 2. Identifica o chip pelo VID:PID
    echo ">>> [2] CHIP WI-FI IDENTIFICADO PELO VID:PID"
    USB_LINES="$(grep '^P:.*Vendor=' /proc/bus/usb/devices 2>/dev/null)"
    CHIP=""
    MODULE=""
    while IFS= read -r line; do
        vid="$(echo "$line" | grep -oE 'Vendor=[0-9a-fA-F]+' | cut -d= -f2 | tr 'A-F' 'a-f')"
        pid="$(echo "$line" | grep -oE 'ProdID=[0-9a-fA-F]+' | cut -d= -f2 | tr 'A-F' 'a-f')"
        [ -z "$vid" ] && continue
        echo "  USB: VID=$vid PID=$pid"
        case "$vid:$pid" in
            0bda:c811|0bda:c820|0bda:c82a|0bda:c82b|0bda:c821|0bda:2006)
                echo "    -> RTL8821CU / RTL8811CU  (driver: 8821cu)"; CHIP="RTL8821CU/RTL8811CU"; MODULE="8821cu" ;;
            0bda:8179|0bda:0179|0bda:f179|0bda:8176|0bda:8178)
                echo "    -> RTL8188EU / RTL8188ETV (driver: 8188eu)"; CHIP="RTL8188EU"; MODULE="8188eu" ;;
            0bda:b720|0bda:b82c)
                echo "    -> RTL8723BU (driver: 8723bu)"; CHIP="RTL8723BU"; MODULE="" ;;
            *)
                echo "    -> Chip nao catalogado. Anote o VID:PID acima." ;;
        esac
    done <<< "$USB_LINES"
    echo ""

    # 3. Estado do modulo no kernel
    echo ">>> [3] MODULOS WI-FI CARREGADOS (lsmod)"
    lsmod 2>/dev/null | grep -iE '8821|8188|8723|rtw|rtl|cfg80211|mac80211' || echo "(nenhum modulo Wi-Fi carregado)"
    echo ""

    # 4. Tentativa de carregar o driver (com force-load se vermagic nao bater)
    if [ -n "$MODULE" ]; then
        echo ">>> [4] CARREGANDO DRIVER '$MODULE'"
        KO="$(find "/lib/modules/$UNAME_R" -name "${MODULE}.ko" 2>/dev/null | head -n 1)"
        echo "  .ko encontrado: ${KO:-NAO ENCONTRADO}"
        if lsmod | grep -q "^${MODULE}"; then
            echo "  Modulo ja esta carregado."
        elif [ -n "$KO" ]; then
            if modprobe "$MODULE" 2>/dev/null; then
                echo "  Carregado via modprobe (vermagic OK)."
            elif insmod -f "$KO" 2>/dev/null; then
                echo "  Carregado via insmod -f (vermagic sobrescrito)."
            else
                echo "  FALHA ao carregar '$MODULE'. Veja o dmesg abaixo."
            fi
        fi
        echo ""
    fi

    # 5. Interface wlan
    echo ">>> [5] INTERFACES DE REDE SEM FIO (wlan*)"
    ip -br link show 2>/dev/null | grep -iE 'wlan|wlx' || echo "(nenhuma interface wlan0 ainda)"
    echo ""
    echo "--- Se wlan0 existe, estado e IP: ---"
    ip -br addr show 2>/dev/null | grep -iE 'wlan|wlx' || true
    echo ""

    # 6. Logs relevantes do driver
    echo ">>> [6] DMESG (driver Wi-Fi / cfg80211)"
    dmesg 2>/dev/null | grep -iE '8821|8188|8723|rtw|rtl|cfg80211|mac80211|wlan|firmware' | tail -n 40
    echo ""

} > "$TMP_REPORT" 2>&1

cp -f "$TMP_REPORT" "$OUT_ROMS" 2>/dev/null || true
sync

# Resumo na tela
CHIP_STR="${CHIP:-Nao identificado (veja VID:PID no relatorio)}"
WLAN_STR="$(ip -br link show 2>/dev/null | grep -iE 'wlan|wlx' | awk '{print $1}' | tr '\n' ' ')"
[ -z "$WLAN_STR" ] && WLAN_STR="nenhuma"

SUMMARY="DIAGNOSTICO WI-FI CONCLUIDO

• Chip detectado : $CHIP_STR
• Interface wlan : $WLAN_STR

Relatorio salvo em:
EASYROMS/tools/RELATORIO_WIFI.txt

Insira o cartao no PC para vermos o resultado."

if command -v dialog >/dev/null 2>&1 && [ "$CURR_TTY" != "/dev/null" ]; then
    dialog --backtitle "Diagnostico Wi-Fi USB R36S / K36" \
           --title "Wi-Fi USB" \
           --msgbox "$SUMMARY" 16 58 > "$CURR_TTY" 2>&1
    printf "\033c" > "$CURR_TTY" 2>/dev/null
else
    printf "\n%s\n\nAguardando 15 segundos...\n" "$SUMMARY" > "$CURR_TTY" 2>/dev/null
    sleep 15
fi

exit 0
