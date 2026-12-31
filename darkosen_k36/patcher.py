"""
Boot partition, ROOTFS modular asset transplant, RetroArch controller patching,
and EASYROMS population logic.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from .config import (
    AUDIO_DIR,
    BATTERY_BMPS_DIR,
    BOARD_PROFILES,
    CONTROLS_DIR,
    DEVICE_TOOLS_DIR,
    EXTLINUX_CONF,
    FIXVOLUME_SH,
    FSTAB_CONTENT,
    KERNEL_MODULES_ARCHIVE,
    LOGOS_DIR,
    NETWORK_DIR,
    PANEL_CHOICES,
    PJ_GCDB_LINE,
    SAVE_CLOCK_SERVICE,
    SPKTOGGLE_SH,
    SYSTEM_DIR,
    ZRAM_CONF,
    find_cached_file,
)
from .overlay_extractor import compile_configured_dtb
from .utils import (
    detect_host_timezone,
    info,
    run,
    safe_copy_file,
    safe_symlink,
    warn,
    write_text,
)

PANEL_RECOVERY_README = """========================================================================
 darkosen-k36 — RECUPERACAO RAPIDA DE TELA PRETA / PAINEL (SEM LINUX)
========================================================================
Se o seu R36S (RK3326 ou RK3326-S + RAM Xinyuwei) ligou o LED, deu som,
mas a tela ficou PRETA, BRANCA ou COM LISTRAS:

1. Abra a pasta "panels" aqui dentro da particao BOOT (no Windows/Mac/Celular).
2. Escolha um dos arquivos DTB abaixo conforme a sua placa:
   - Placa R36S Clone Type 1 (RK3326 sem amplificador externo):
       rk3326-noamp_panel1.dtb  ..  rk3326-noamp_panel6.dtb
   - Placa R36S-V20 2025-05-18 / K36 (com amplificador externo):
       v20-amp_panel1.dtb       ..  v20-amp_panel6.dtb
3. Copie o arquivo escolhido para a RAIZ da particao BOOT e renomeie para:
       rf3536k4ka.dtb
   (Se quiser, copie tambem como rf3536k3ka.dtb).
4. Ejete o cartao e ligue o console!

DICA DE CLOCK DA RAM (arquivo ram_freq.txt na raiz do BOOT):
- O console SEMPRE inicia o boot com seguranca em 328 MHz e sobe para
  528 MHz ao entrar no sistema (padrao em ram_freq.txt = 528000000).
- Caso o chip de RAM da sua unidade seja mais fraco e trave no menu,
  abra o arquivo "ram_freq.txt" no Bloco de Notas e mude para:
      450000000   (450 MHz)   ou   328000000   (328 MHz fixo)
========================================================================
"""


def patch_retroarch_cfgs(mnt_root: Path, *, dry_run: bool = False) -> None:
    def load_k36_inputs(path: Path) -> dict[str, str]:
        inputs: dict[str, str] = {}
        for line in path.read_text().splitlines():
            line = line.strip()
            if (
                line.startswith(
                    (
                        "input_player1_",
                        "input_enable_hotkey",
                        "input_exit_emulator",
                        "input_menu_toggle",
                        "input_joypad_driver",
                    )
                )
                and "=" in line
            ):
                k, v = [x.strip() for x in line.split("=", 1)]
                inputs[k] = v
        return inputs

    cfg_map = {
        "retroarch": CONTROLS_DIR / "retroarch/retroarch.cfg.k36",
        "retroarch32": CONTROLS_DIR / "retroarch/retroarch32.cfg.k36",
    }
    for sub, k36_cfg in cfg_map.items():
        target_cfg = mnt_root / "home/ark/.config" / sub / "retroarch.cfg"
        if dry_run:
            info(f"[dry-run] patch {target_cfg} with {k36_cfg}")
            continue
        if not target_cfg.exists():
            warn(f"RetroArch config not found, skipping: {target_cfg}")
            continue
        k36_in = load_k36_inputs(k36_cfg) if k36_cfg.exists() else {}
        if (Path(str(target_cfg) + ".bak_cal")).exists():
            for cal_key in list(k36_in.keys()):
                if cal_key.endswith(
                    (
                        "_x_minus_axis",
                        "_x_plus_axis",
                        "_y_minus_axis",
                        "_y_plus_axis",
                        "_l3_btn",
                        "_r3_btn",
                        "_a_btn",
                        "_b_btn",
                        "_x_btn",
                        "_y_btn",
                    )
                ):
                    k36_in.pop(cal_key, None)
        else:
            k36_in["menu_swap_ok_cancel_buttons"] = '"false"'
        lines = target_cfg.read_text().splitlines(keepends=True)
        seen: set[str] = set()
        out: list[str] = []
        for line in lines:
            m = re.match(r"^\s*([a-zA-Z0-9_]+)\s*=", line)
            if m and m.group(1) in k36_in:
                k = m.group(1)
                out.append(f"{k} = {k36_in[k]}\n")
                seen.add(k)
            else:
                out.append(line)
        for k, v in k36_in.items():
            if k not in seen:
                out.append(f"{k} = {v}\n")
        target_cfg.write_text("".join(out))


def apply_boot_files(
    mnt_boot: Path,
    *,
    board: str = "v20-amp",
    panel: str = "panel1",
    ram_target_hz: int = 528000000,
    experimental_ram: bool = False,
    dry_run: bool = False,
) -> None:
    if not dry_run and (mnt_boot / "rf3536k4ka.dtb").exists():
        shutil.copy2(mnt_boot / "rf3536k4ka.dtb", mnt_boot / "rf3536k4ka.dtb.orig")

    # 1. Pre-generate all 12 board × panel DTBs into BOOT/panels/ so any Windows/Mac user
    #    can recover from a black screen by simply renaming a file on the FAT partition!
    panels_dir = mnt_boot / "panels"
    if dry_run:
        info(f"[dry-run] compile active DTB (board={board}, panel={panel}, experimental_ram={experimental_ram})")
        info(f"[dry-run] pre-generate 12 recovery DTBs in {panels_dir}/ (v20-amp & rk3326-noamp × panel1..6)")
    else:
        panels_dir.mkdir(parents=True, exist_ok=True)
        for b_id in BOARD_PROFILES:
            for p_id in PANEL_CHOICES:
                compile_configured_dtb(
                    board=b_id,
                    panel=p_id,
                    experimental_ram=experimental_ram,
                    out_dtb=panels_dir / f"{b_id}_{p_id}.dtb",
                )
        active_src = panels_dir / f"{board}_{panel}.dtb"
        safe_copy_file(active_src, mnt_boot / "rf3536k4ka.dtb", 0o644, dry_run=False)
        safe_copy_file(active_src, mnt_boot / "rf3536k3ka.dtb", 0o644, dry_run=False)

    write_text(mnt_boot / "k36_profile.txt", f"BOARD={board}\nPANEL={panel}\n", 0o644, dry_run=dry_run)
    write_text(mnt_boot / "LEIA-ME_PAINEIS_TELA.txt", PANEL_RECOVERY_README, 0o644, dry_run=dry_run)

    # Preserve existing user /boot/ram_freq.txt on patch unless absent
    ram_freq_file = mnt_boot / "ram_freq.txt"
    if dry_run or not ram_freq_file.exists():
        write_text(ram_freq_file, f"{ram_target_hz}\n", 0o644, dry_run=dry_run)

    # Optional clean kernel override if extracted locally in cache/ or root
    img_override = find_cached_file("Image_arkos_k36")
    if img_override is not None:
        safe_copy_file(img_override, mnt_boot / "Image", 0o644, dry_run=dry_run)

    initrd_override = find_cached_file("uInitrd_arkos_k36")
    if initrd_override is not None:
        safe_copy_file(initrd_override, mnt_boot / "uInitrd", 0o644, dry_run=dry_run)

    # dArkOSen U-Boot logos (640x480 24-bit BMP with K36 header)
    logo = LOGOS_DIR / "darkosen_logo_640x480.bmp"
    if logo.exists():
        safe_copy_file(logo, mnt_boot / "logo.bmp", 0o644, dry_run=dry_run)
        safe_copy_file(logo, mnt_boot / "logo_kernel.bmp", 0o644, dry_run=dry_run)
        bmps_dir = mnt_boot / "BMPs"
        if not dry_run:
            if bmps_dir.exists():
                for old in bmps_dir.glob("*.bmp"):
                    old.unlink()
            bmps_dir.mkdir(parents=True, exist_ok=True)
        safe_copy_file(logo, bmps_dir / "logo.bmp", 0o644, dry_run=dry_run)

    # Battery charging BMPs (220x110)
    if BATTERY_BMPS_DIR.is_dir():
        for bfile in sorted(BATTERY_BMPS_DIR.glob("battery_*.bmp")):
            safe_copy_file(bfile, mnt_boot / bfile.name, 0o644, dry_run=dry_run)

    write_text(mnt_boot / "extlinux/extlinux.conf", EXTLINUX_CONF, 0o644, dry_run=dry_run)


def install_kernel_modules(mnt_root: Path, *, dry_run: bool = False) -> None:
    if not KERNEL_MODULES_ARCHIVE.exists():
        warn(f"Kernel modules archive missing: {KERNEL_MODULES_ARCHIVE}")
        return

    mod_dst_root = mnt_root / "usr/lib/modules"
    if not dry_run:
        mod_dst_root.mkdir(parents=True, exist_ok=True)
    run(
        [
            "tar",
            "-I",
            "zstd",
            "--no-same-owner",
            "-xf",
            str(KERNEL_MODULES_ARCHIVE),
            "-C",
            str(mod_dst_root),
        ],
        dry_run=dry_run,
    )
    for kver in (
        "5.10.160-gc18be26ca0ba-dirty",
        "5.10.160-ge8de3988c23f-dirty",
        "5.10.160-g4c735a3db925-dirty",
    ):
        safe_symlink("5.10.160-gb9111f792d94-dirty", mod_dst_root / kver, dry_run=dry_run)


def apply_rootfs_patches(
    mnt_root: Path,
    *,
    board: str = "v20-amp",
    ram_target_hz: int = 528000000,
    timezone: Optional[str],
    full_transplant: bool,
    dry_run: bool = False,
) -> None:
    # 1. Kernel 5.10.160 modules (Wi-Fi + USB Tethering + USB Ethernet + DVB) + revision symlinks
    install_kernel_modules(mnt_root, dry_run=dry_run)

    if full_transplant:
        # 2. exfat-fuse binary
        if safe_copy_file(
            SYSTEM_DIR / "bin/mount.exfat-fuse",
            mnt_root / "usr/sbin/mount.exfat-fuse",
            0o755,
            dry_run=dry_run,
        ):
            safe_symlink("mount.exfat-fuse", mnt_root / "usr/sbin/mount.exfat", dry_run=dry_run)
            safe_symlink("/usr/sbin/mount.exfat-fuse", mnt_root / "sbin/mount.exfat", dry_run=dry_run)

        # 3. Control daemons & system helper binaries
        daemons_dir = CONTROLS_DIR / "daemons"
        if daemons_dir.is_dir():
            for item in sorted(daemons_dir.iterdir()):
                if item.is_file():
                    safe_copy_file(item, mnt_root / "usr/local/bin" / item.name, 0o755, dry_run=dry_run)

        sys_bin_dir = SYSTEM_DIR / "bin"
        if sys_bin_dir.is_dir():
            for item in sorted(sys_bin_dir.iterdir()):
                if item.is_file() and item.name not in ("change_time_k36.sh", "mount.exfat-fuse"):
                    safe_copy_file(item, mnt_root / "usr/local/bin" / item.name, 0o755, dry_run=dry_run)
        safe_copy_file(
            SYSTEM_DIR / "bin/zram-autostart.sh",
            mnt_root / "usr/local/bin/zram_autostart.sh",
            0o755,
            dry_run=dry_run,
        )

        # 4. Patch fn_menu_watcher.sh and mmcblk0p3 -> mmcblk1p3 scripts
        fn_watcher = mnt_root / "usr/local/bin/fn_menu_watcher.sh"
        if not dry_run and fn_watcher.exists():
            txt = fn_watcher.read_text()
            txt = txt.replace('Name="GO-Super Gamepad"', 'Name="play_joystick"')
            txt = re.sub(
                r'if \[\[ "\$LINE" == \*"BTN_TRIGGER_HAPPY5"\*.*\]; then',
                'if [[ "$LINE" == *"BTN_TRIGGER_HAPPY5"* || "$LINE" == *"KEY_FN"* || "$LINE" == *"BTN_MODE"* ]]; then',
                txt,
            )
            fn_watcher.write_text(txt)

        for sc_name in ("Scan_SD1p3.sh", "Switch to Main SD for Roms.sh"):
            sc = mnt_root / "usr/local/bin" / sc_name
            if not dry_run and sc.exists():
                sc.write_text(sc.read_text().replace("mmcblk0p3", "mmcblk1p3"))

        # 5. play_joystick configs
        safe_copy_file(
            CONTROLS_DIR / "es_input.cfg",
            mnt_root / "etc/emulationstation/es_input.cfg",
            0o644,
            dry_run=dry_run,
        )
        safe_copy_file(
            CONTROLS_DIR / "es_input.cfg",
            mnt_root / "home/ark/.quirks/es_input.cfg",
            0o644,
            dry_run=dry_run,
        )
        pmk36_src = CONTROLS_DIR / "pmk36"
        if pmk36_src.is_dir() and not dry_run:
            dst_pm = mnt_root / "home/ark/pmk36"
            if dst_pm.exists():
                shutil.rmtree(dst_pm)
            shutil.copytree(pmk36_src, dst_pm)

        for gcdb in (
            mnt_root / "opt/inttools/gamecontrollerdb.txt",
            mnt_root / "usr/bin/emulationstation/resources/gamecontrollerdb.txt",
        ):
            if not dry_run and gcdb.exists():
                cur = gcdb.read_text()
                if "19000f6a706c61795f6a6f7973746900" not in cur:
                    gcdb.write_text(cur.rstrip("\n") + "\n" + PJ_GCDB_LINE + "\n")

        # 6. CPU clocks, fstab, ZRam 512MB lz4
        write_text(mnt_root / "etc/cpu-settings.conf", "GOV=ondemand\nFREQ=1296000\n", 0o644, dry_run=dry_run)
        write_text(mnt_root / "etc/fstab", FSTAB_CONTENT, 0o644, dry_run=dry_run)
        write_text(mnt_root / "etc/zram.conf", ZRAM_CONF, 0o644, dry_run=dry_run)

        if not dry_run:
            for ob in (
                mnt_root / "etc/systemd/system/multi-user.target.wants/zram-swap.service",
                mnt_root / "etc/systemd/system/swap.target.wants/zram-swap.service",
                mnt_root / "etc/systemd/system/zram-swap.service",
                mnt_root / "etc/systemd/system/multi-user.target.wants/firstboot.service",
            ):
                if ob.is_symlink() or ob.exists():
                    ob.unlink()

        safe_symlink("/roms/themes", mnt_root / "home/ark/.emulationstation/themes", dry_run=dry_run)
        safe_symlink("/roms/themes", mnt_root / "etc/emulationstation/themes", dry_run=dry_run)

    # Always applied (both build & patch):
    # Post-boot automatic RAM promotion service (328 MHz boot -> 528 MHz runtime with crash-loop guard)
    dmc_gov = "dmc_ondemand" if ram_target_hz <= 328000000 else "performance"
    write_text(
        mnt_root / "etc/dmc-settings.conf",
        f"FREQ={ram_target_hz}\nDMC_GOV={dmc_gov}\n",
        0o644,
        dry_run=dry_run,
    )
    safe_copy_file(
        SYSTEM_DIR / "bin/k36_ram_autoset.sh",
        mnt_root / "usr/local/bin/k36_ram_autoset.sh",
        0o755,
        dry_run=dry_run,
    )
    if safe_copy_file(
        SYSTEM_DIR / "etc/k36-ram-autoset.service",
        mnt_root / "etc/systemd/system/k36-ram-autoset.service",
        0o644,
        dry_run=dry_run,
    ):
        safe_symlink(
            "/etc/systemd/system/k36-ram-autoset.service",
            mnt_root / "etc/systemd/system/multi-user.target.wants/k36-ram-autoset.service",
            dry_run=dry_run,
        )

    # Mali UK 11.38 symlinks
    safe_symlink(
        "libmali-bifrost-g31-rxp0-gbm.so",
        mnt_root / "usr/lib/aarch64-linux-gnu/libMali.so",
        dry_run=dry_run,
    )
    safe_symlink(
        "libmali-bifrost-g31-rxp0-gbm.so",
        mnt_root / "usr/lib/arm-linux-gnueabihf/libMali.so",
        dry_run=dry_run,
    )

    # libfuse.so.2 for Debian 13 exFAT mount
    if safe_copy_file(
        SYSTEM_DIR / "libs/aarch64/libfuse.so.2.9.9",
        mnt_root / "usr/lib/aarch64-linux-gnu/libfuse.so.2.9.9",
        0o644,
        dry_run=dry_run,
    ):
        safe_symlink(
            "libfuse.so.2.9.9",
            mnt_root / "usr/lib/aarch64-linux-gnu/libfuse.so.2",
            dry_run=dry_run,
        )

    # Audio state, board speaker ceiling, & automatic routing (RK817 + USB-C DAC)
    bprof = BOARD_PROFILES.get(board, BOARD_PROFILES["v20-amp"])
    max_spk_vol = int(bprof["max_spk_vol"])
    write_text(
        mnt_root / "etc/default/hp_autoswitch",
        f"HPAS_MAX_SPK_VOL={max_spk_vol}\n",
        0o644,
        dry_run=dry_run,
    )
    safe_copy_file(AUDIO_DIR / "asound.state.k36", mnt_root / "var/local/asound.state", 0o644, dry_run=dry_run)
    safe_copy_file(
        AUDIO_DIR / "asound.state.k36",
        mnt_root / "var/lib/alsa/asound.state",
        0o644,
        dry_run=dry_run,
    )
    write_text(mnt_root / "usr/local/bin/fixvolume.sh", FIXVOLUME_SH, 0o755, dry_run=dry_run)
    write_text(mnt_root / "usr/local/bin/spktoggle.sh", SPKTOGGLE_SH, 0o755, dry_run=dry_run)
    safe_copy_file(
        AUDIO_DIR / "hp_autoswitch.sh",
        mnt_root / "usr/local/bin/hp_autoswitch.sh",
        0o755,
        dry_run=dry_run,
    )
    if safe_copy_file(
        AUDIO_DIR / "hp_autoswitch.service",
        mnt_root / "etc/systemd/system/hp_autoswitch.service",
        0o644,
        dry_run=dry_run,
    ):
        safe_symlink(
            "/etc/systemd/system/hp_autoswitch.service",
            mnt_root / "etc/systemd/system/multi-user.target.wants/hp_autoswitch.service",
            dry_run=dry_run,
        )

    # USB Tethering & USB Ethernet udev hotplug
    safe_copy_file(
        NETWORK_DIR / "usb_tether_hotplug.sh",
        mnt_root / "usr/local/bin/usb_tether_hotplug.sh",
        0o755,
        dry_run=dry_run,
    )
    safe_copy_file(
        NETWORK_DIR / "91-k36-usb-tethering.rules",
        mnt_root / "etc/udev/rules.d/91-k36-usb-tethering.rules",
        0o644,
        dry_run=dry_run,
    )

    # A/B button orientation (A = Confirm, B = Back, unless user calibrated custom preference)
    es_cfg = mnt_root / "home/ark/.emulationstation/es_settings.cfg"
    has_custom_cal = (mnt_root / "etc/emulationstation/es_input.cfg.bak_cal").exists()
    if not dry_run and es_cfg.exists() and not has_custom_cal:
        es_cfg.write_text(
            es_cfg.read_text().replace(
                '<bool name="InvertButtons" value="true" />',
                '<bool name="InvertButtons" value="false" />',
            )
        )
    patch_retroarch_cfgs(mnt_root, dry_run=dry_run)

    # Timezone (auto-inherit host timezone unless --timezone specified) + persistent clock
    tz = timezone or detect_host_timezone()
    if tz:
        if dry_run or (mnt_root / "usr/share/zoneinfo" / tz).exists():
            safe_symlink(f"/usr/share/zoneinfo/{tz}", mnt_root / "etc/localtime", dry_run=dry_run)
            write_text(mnt_root / "etc/timezone", f"{tz}\n", 0o644, dry_run=dry_run)
        else:
            warn(f"Timezone '{tz}' not found in target /usr/share/zoneinfo, keeping existing.")

    clock_file = mnt_root / "var/lib/systemd/timesync/clock"
    if not dry_run:
        clock_file.parent.mkdir(parents=True, exist_ok=True)
        clock_file.touch()
    write_text(mnt_root / "etc/systemd/system/save-clock.service", SAVE_CLOCK_SERVICE, 0o644, dry_run=dry_run)
    wants_dir = (
        mnt_root / "etc/systemd/system/sysinit.target.wants"
        if (mnt_root / "etc/systemd/system/sysinit.target.wants").is_dir()
        else mnt_root / "etc/systemd/system/multi-user.target.wants"
    )
    safe_symlink("/etc/systemd/system/save-clock.service", wants_dir / "save-clock.service", dry_run=dry_run)

    safe_copy_file(
        SYSTEM_DIR / "bin/change_time_k36.sh",
        mnt_root / "opt/system/System/Change Time.sh",
        0o755,
        dry_run=dry_run,
    )

    # Cleanup duplicate temporary folders & fix /home/ark ownership
    if not dry_run:
        shutil.rmtree(mnt_root / "tempthemes", ignore_errors=True)
        if (mnt_root / "roms.tar").exists():
            (mnt_root / "roms.tar").unlink()
        if (mnt_root / "home/ark").is_dir():
            run(["chown", "-R", "1000:1000", str(mnt_root / "home/ark")], check=False)


def populate_easyroms(
    mnt_roms: Path,
    tmp_src: Path,
    *,
    experimental_ram: bool = False,
    dry_run: bool = False,
) -> None:
    if not dry_run and (tmp_src / "roms.tar").exists():
        run(
            [
                "tar",
                "--warning=no-timestamp",
                "--no-same-permissions",
                "--no-same-owner",
                "--hard-dereference",
                "--strip-components=1",
                "-xf",
                str(tmp_src / "roms.tar"),
                "-C",
                str(mnt_roms),
            ],
            check=False,
        )
    if not dry_run and (tmp_src / "tempthemes").is_dir():
        (mnt_roms / "themes").mkdir(parents=True, exist_ok=True)
        run(
            ["cp", "-rf", *[str(x) for x in (tmp_src / "tempthemes").iterdir()], str(mnt_roms / "themes")],
            check=False,
        )

    for tool_name in (
        "Calibrar_e_Testar_Analogicos.sh",
        "Diagnostico_Hardware_Real.sh",
        "Diagnostico_WiFi.sh",
        "Testar_RAM_Frequencia.sh",
        "Trocar_Painel_e_Placa.sh",
    ):
        safe_copy_file(
            DEVICE_TOOLS_DIR / tool_name,
            mnt_roms / "tools" / tool_name,
            0o755,
            dry_run=dry_run,
        )

    for pm_sub in ("tools/PortMaster", "ports/PortMaster"):
        safe_copy_file(
            CONTROLS_DIR / "pmk36/control.txt",
            mnt_roms / pm_sub / "control.txt",
            dry_run=dry_run,
        )
        safe_copy_file(
            CONTROLS_DIR / "pmk36/gamecontrollerdb.txt",
            mnt_roms / pm_sub / "gamecontrollerdb.txt",
            dry_run=dry_run,
        )
