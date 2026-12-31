#!/bin/bash
# ==============================================================================
# Trocar_Painel_e_Placa.sh — darkosen-k36
# Permite trocar no proprio portatil (ou pelo PC copiando o DTB em /boot/panels/):
#   - Painel MIPI-DSI (panel1 .. panel6)
#   - Perfil de Audio da Placa (v20-amp vs rk3326-noamp)
# ==============================================================================

if [ "$(id -u)" -ne 0 ]; then
    exec sudo -- "$0" "$@"
fi

export TERM=linux
CURR_TTY="/dev/tty1"
TMP_KEYS="/tmp/keys.gptk.$$"
GPTOKEYB_PID=""
PANELS_DIR="/boot/panels"

Start_GPTKeyb() {
    pkill -9 -f gptokeyb 2>/dev/null || true
    sleep 0.1
    /opt/inttools/gptokeyb -1 "$0" -c "$TMP_KEYS" > /dev/null 2>&1 &
    GPTOKEYB_PID=$!
}

Stop_GPTKeyb() {
    [ -n "$GPTOKEYB_PID" ] && kill "$GPTOKEYB_PID" 2>/dev/null || true
    GPTOKEYB_PID=""
    pkill -9 -f gptokeyb 2>/dev/null || true
}

Exit_Menu() {
    trap - EXIT
    printf "\033[H\033[2J\e[?25h" > "$CURR_TTY"
    Stop_GPTKeyb
    rm -f "$TMP_KEYS"
    exit 0
}

setfont /usr/share/consolefonts/Lat7-TerminusBold22x11.psf.gz 2>/dev/null || true
printf "\e[?25l" > "$CURR_TTY"

export SDL_GAMECONTROLLERCONFIG_FILE="/opt/inttools/gamecontrollerdb.txt"
chmod 666 /dev/uinput 2>/dev/null || true
cp /opt/inttools/keys.gptk "$TMP_KEYS" 2>/dev/null || true
if [ -f "$TMP_KEYS" ]; then
    sed -i 's/^b = .*/b = esc/' "$TMP_KEYS"
    sed -i 's/^a = .*/a = enter/' "$TMP_KEYS"
fi
Start_GPTKeyb
trap 'Exit_Menu' EXIT

read_active() {
    ACTIVE_BOARD="v20-amp"
    ACTIVE_PANEL="panel1"
    if [ -f /boot/k36_profile.txt ]; then
        # shellcheck disable=SC1091
        . /boot/k36_profile.txt 2>/dev/null || true
        [ -n "${BOARD:-}" ] && ACTIVE_BOARD="$BOARD"
        [ -n "${PANEL:-}" ] && ACTIVE_PANEL="$PANEL"
    fi
}

apply_profile() {
    local board="$1" panel="$2"
    local src="${PANELS_DIR}/${board}_${panel}.dtb"
    if [ ! -f "$src" ]; then
        dialog --title "ARQUIVO NAO ENCONTRADO" \
               --msgbox "DTB nao encontrado:\n${src}\n\nAtualize o cartao com 'darkosen-k36 patch'." 9 54 < "$CURR_TTY" > "$CURR_TTY" 2>&1
        return
    fi
    cp -f "$src" /boot/rf3536k4ka.dtb
    cp -f "$src" /boot/rf3536k3ka.dtb
    printf 'BOARD=%s\nPANEL=%s\n' "$board" "$panel" > /boot/k36_profile.txt

    if [ "$board" = "rk3326-noamp" ]; then
        printf 'HPAS_MAX_SPK_VOL=245\n' > /etc/default/hp_autoswitch
    else
        printf 'HPAS_MAX_SPK_VOL=220\n' > /etc/default/hp_autoswitch
    fi
    systemctl restart hp_autoswitch.service 2>/dev/null || true
    sync

    dialog --backtitle "darkosen-k36 — Perfil de Placa e Painel" \
           --title "PERFIL APLICADO!" \
           --msgbox "Placa : ${board}\nPainel: ${panel}\n\nReinicie o console para carregar o novo DTB!" 10 52 < "$CURR_TTY" > "$CURR_TTY" 2>&1
}

while true; do
    [ -z "$(pgrep -f gptokeyb)" ] && Start_GPTKeyb
    read_active

    CHOICE=$(dialog \
        --clear \
        --no-collapse \
        --cancel-label "Sair" \
        --backtitle "darkosen-k36 — Placa (RK3326 / RK3326-S) & Tela (Panel 1..6)" \
        --title "Ativo: ${ACTIVE_BOARD} + ${ACTIVE_PANEL}" \
        --menu "Escolha o perfil de audio/placa ou troque o painel:" 18 60 9 \
        "1" "Placa: V20 / K36 (Com Amp Externo - spk 0x23)" \
        "2" "Placa: RK3326 Clone Type 1 (Sem Amp - Class-D 0x03)" \
        "P1" "Tela: Panel 1 (ST7703 - Padrao V20 / Type1)" \
        "P2" "Tela: Panel 2 (NV3051D - Variante A)" \
        "P3" "Tela: Panel 3 (NV3051D - Variante B)" \
        "P4" "Tela: Panel 4 (ST7703 - 32 MHz)" \
        "P5" "Tela: Panel 5 (NV3051D - Pinos Alt)" \
        "P6" "Tela: Panel 6 (ST7703 - Wake 0x11)" \
        "S" "Sair" \
        2>&1 < "$CURR_TTY" > "$CURR_TTY")

    [[ $? -ne 0 ]] && Exit_Menu

    case "$CHOICE" in
        1)  apply_profile "v20-amp" "$ACTIVE_PANEL" ;;
        2)  apply_profile "rk3326-noamp" "$ACTIVE_PANEL" ;;
        P1) apply_profile "$ACTIVE_BOARD" "panel1" ;;
        P2) apply_profile "$ACTIVE_BOARD" "panel2" ;;
        P3) apply_profile "$ACTIVE_BOARD" "panel3" ;;
        P4) apply_profile "$ACTIVE_BOARD" "panel4" ;;
        P5) apply_profile "$ACTIVE_BOARD" "panel5" ;;
        P6) apply_profile "$ACTIVE_BOARD" "panel6" ;;
        *)  Exit_Menu ;;
    esac
done
