#!/bin/bash
# ==============================================================================
# Testar_RAM_Frequencia.sh — darkosen-k36
# Permite testar e salvar a frequencia pos-boot da RAM (328 / 450 / 528 / 666 MHz).
# O boot SEMPRE inicia com seguranca em 328 MHz e o servico k36-ram-autoset
# promove automaticamente para a frequencia escolhida (padrao: 528 MHz) com
# protecao anti-bootloop!
# ==============================================================================

if [ "$(id -u)" -ne 0 ]; then
    exec sudo -- "$0" "$@"
fi

export TERM=linux
CURR_TTY="/dev/tty1"
TMP_KEYS="/tmp/keys.gptk.$$"
GPTOKEYB_PID=""
DMC="/sys/class/devfreq/dmc"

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
    printf "\033[H\033[2J" > "$CURR_TTY"
    printf "\e[?25h" > "$CURR_TTY"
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

save_default_freq() {
    local hz="$1" gov="$2" label="$3"
    printf 'FREQ=%s\nDMC_GOV=%s\n' "$hz" "$gov" > /etc/dmc-settings.conf 2>/dev/null || true
    if [ -d /boot ]; then
        printf '%s\n' "$hz" > /boot/ram_freq.txt 2>/dev/null || true
    fi
    sync
    dialog --backtitle "darkosen-k36 — Clock Pos-Boot da RAM" \
           --title "SALVO COMO PADRAO!" \
           --msgbox "Padrao pos-boot definido para: ${label}\n\nO console sempre dara boot em 328 MHz e subira automaticamente para ${label} ao entrar no sistema (com protecao anti-travamento)." 11 54 < "$CURR_TTY" > "$CURR_TTY" 2>&1
}

test_freq() {
    local target="$1"
    local label="$2"
    local can_persist="${3:-yes}"
    dialog --backtitle "Teste de Frequencia RAM (DMC)" \
           --title "Aplicando $label" \
           --infobox "\nMudando RAM para $label...\nSe travar, reinicie (protecao ativa).\n\nRodando teste de memoria (64 MB)..." 9 52 < "$CURR_TTY" > "$CURR_TTY" 2>&1

    echo "performance" > "$DMC/governor" 2>/dev/null || true
    echo "$target" > "$DMC/max_freq" 2>/dev/null || true
    echo "$target" > "$DMC/min_freq" 2>/dev/null || true
    sleep 0.5
    local cur="$(cat "$DMC/cur_freq" 2>/dev/null || echo 0)"
    local cur_mhz=$((cur / 1000000))

    dd if=/dev/urandom of=/dev/shm/ramtest.bin bs=1M count=64 status=none 2>/dev/null
    local h1="$(sha256sum /dev/shm/ramtest.bin | awk '{print $1}')"
    cp /dev/shm/ramtest.bin /dev/shm/ramtest2.bin
    local h2="$(sha256sum /dev/shm/ramtest2.bin | awk '{print $1}')"
    rm -f /dev/shm/ramtest.bin /dev/shm/ramtest2.bin

    if [ "$h1" = "$h2" ] && [ -n "$h1" ]; then
        if [ "$can_persist" = "yes" ] && [ "$cur_mhz" -ge 400 ]; then
            if dialog --backtitle "Teste de Frequencia RAM (DMC)" \
                      --title "PASSOU (${cur_mhz} MHz)!" \
                      --yes-label "Salvar Padrao" \
                      --no-label "So nesta sessao" \
                      --yesno "Frequencia real ativa: ${cur_mhz} MHz\nTeste de 64 MB SHA-256: 100% OK!\n\nDeseja salvar ${cur_mhz} MHz como padrao automatico pos-boot?" 12 54 < "$CURR_TTY" > "$CURR_TTY" 2>&1; then
                save_default_freq "$target" "performance" "${cur_mhz} MHz"
            fi
        else
            dialog --backtitle "Teste de Frequencia RAM (DMC)" \
                   --title "RESULTADO" \
                   --msgbox "Frequencia real ativa: ${cur_mhz} MHz\nTeste de 64 MB SHA-256: 100% OK!\n\n(Nota: 666 MHz requer o DTB experimental e nao e recomendado para uso diario na RAM Xinyuwei.)" 11 54 < "$CURR_TTY" > "$CURR_TTY" 2>&1
        fi
    else
        echo "328000000" > "$DMC/max_freq" 2>/dev/null || true
        echo "dmc_ondemand" > "$DMC/governor" 2>/dev/null || true
        dialog --title "ERRO DE INTEGRIDADE" \
               --msgbox "Corrupcao detectada em ${cur_mhz} MHz!\nRevertido para 328 MHz." 8 48 < "$CURR_TTY" > "$CURR_TTY" 2>&1
    fi
}

while true; do
    [ -z "$(pgrep -f gptokeyb)" ] && Start_GPTKeyb
    CUR="$(cat "$DMC/cur_freq" 2>/dev/null || echo 0)"
    CUR_MHZ=$((CUR / 1000000))
    AVAIL="$(cat "$DMC/available_frequencies" 2>/dev/null | sed 's/000000/M/g')"
    SAVED_HZ="$(tr -d '\r\n ' < /boot/ram_freq.txt 2>/dev/null || echo 528000000)"
    SAVED_MHZ=$((SAVED_HZ / 1000000))

    CHOICE=$(dialog \
        --clear \
        --no-collapse \
        --cancel-label "Sair" \
        --backtitle "darkosen-k36 — Gerenciador de Clock da RAM (Boot 328 MHz -> Sistema)" \
        --title "Atual: ${CUR_MHZ} MHz | Padrao Pos-Boot: ${SAVED_MHZ} MHz" \
        --menu "Disponiveis no DTB: ${AVAIL}\nEscolha uma opcao:" 17 58 7 \
        "1" "528 MHz (Padrao Recomendado: +61% banda)" \
        "2" "450 MHz (Intermediario Estavel: +37% banda)" \
        "3" "328 MHz (Modo Ultra-Conservador / Sem OC)" \
        "4" "666 MHz (Experimental - apenas teste temporario)" \
        "5" "Ver status detalhado (dmc + vdd_logic)" \
        "6" "Sair" \
        2>&1 < "$CURR_TTY" > "$CURR_TTY")

    [[ $? -ne 0 ]] && Exit_Menu

    case "$CHOICE" in
        1) test_freq 528000000 "528 MHz" "yes" ;;
        2) test_freq 450000000 "450 MHz" "yes" ;;
        3)
            echo "194000000" > "$DMC/min_freq" 2>/dev/null || true
            echo "328000000" > "$DMC/max_freq" 2>/dev/null || true
            echo "dmc_ondemand" > "$DMC/governor" 2>/dev/null || true
            save_default_freq "328000000" "dmc_ondemand" "328 MHz (Conservador)"
            ;;
        4) test_freq 666000000 "666 MHz" "no" ;;
        5)
            VLOG="$(cat /sys/class/regulator/regulator.3/microvolts 2>/dev/null || echo '?')"
            GOV="$(cat "$DMC/governor" 2>/dev/null || echo '?')"
            dialog --title "Status DMC" \
                   --msgbox "Atual: ${CUR_MHZ} MHz\nPadrao Pos-Boot: ${SAVED_MHZ} MHz\nGovernor: ${GOV}\nvdd_logic: ${VLOG} uV\nTabela: ${AVAIL}" 11 54 < "$CURR_TTY" > "$CURR_TTY" 2>&1
            ;;
        6|*) Exit_Menu ;;
    esac
done
