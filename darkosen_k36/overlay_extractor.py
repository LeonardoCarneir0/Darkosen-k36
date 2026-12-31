"""
Device Tree (.dts) calibration compiler, multi-board / multi-panel DTB builder,
original stock/clone DTB hardware detector, and ArkOS K36 ext4 asset extractor.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Tuple

from .config import (
    AUDIO_DIR,
    BOARD_PROFILES,
    CONTROLS_DIR,
    DTB_DIR,
    KERNEL_MODULES_ARCHIVE,
    P2_START,
    PANELS_JSON,
    SYSTEM_DIR,
)
from .utils import die, info, ok, warn


def load_panel_profiles() -> dict[str, dict]:
    if not PANELS_JSON.exists():
        die(f"Panel profiles JSON not found: {PANELS_JSON}")
    return json.loads(PANELS_JSON.read_text())


def detect_board_and_panel_from_dtb(ref_path: Path) -> Tuple[str, str]:
    """
    Inspect an existing stock/ArkOS/dArkOS4Clone DTB file (or extracted BOOT directory)
    and automatically identify:
      - board profile ('v20-amp' vs 'rk3326-noamp')
      - exact MIPI-DSI screen panel ('panel1' .. 'panel6')
    by matching the raw panel-init-sequence bytes and RK817 speaker amplifier flags.
    """
    if not ref_path.exists():
        die(f"Reference DTB or boot directory not found: {ref_path}")

    dtb_file: Path
    if ref_path.is_dir():
        # Check boot.ini or extlinux.conf first to see which DTB the card actually booted
        candidates: list[Path] = []
        for cfg_rel in ("boot.ini", "extlinux/extlinux.conf"):
            cfg_p = ref_path / cfg_rel
            if cfg_p.exists():
                txt = cfg_p.read_text(errors="ignore")
                for m in re.findall(r"([A-Za-z0-9_./-]+\.dtb)", txt):
                    cand = (ref_path / m.lstrip("/")).resolve()
                    if cand.exists():
                        candidates.append(cand)
        if not candidates:
            candidates = sorted(p for p in ref_path.glob("*.dtb") if p.is_file())
        if not candidates:
            die(f"No .dtb file found in directory: {ref_path}")
        dtb_file = candidates[0]
    else:
        dtb_file = ref_path

    res = subprocess.run(
        ["dtc", "-I", "dtb", "-O", "dts", str(dtb_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout:
        die(f"Failed to decompile reference DTB with dtc: {dtb_file}")
    dts = res.stdout

    # 1. Match MIPI-DSI panel-init-sequence against known Clone Type 1 panels
    panels = load_panel_profiles()
    m_seq = re.search(r"panel-init-sequence\s*=\s*\[(.*?)\];", dts, re.S)
    detected_panel = "panel1"
    if m_seq:
        norm_seq = " ".join(m_seq.group(1).split()).lower()
        # Check reset-gpios to distinguish panel2 vs panel5 (which share NV3051D init bytes)
        is_alt_reset = bool(re.search(r"reset-gpios\s*=\s*<0x[0-9a-fA-F]+\s+0x1b\s+", dts))
        matched = False
        for pid, pdata in panels.items():
            if pdata["init_sequence"].lower() == norm_seq:
                if pid in ("panel2", "panel5"):
                    detected_panel = "panel5" if is_alt_reset else "panel2"
                else:
                    detected_panel = pid
                matched = True
                break
        if not matched:
            warn(f"Unknown panel-init-sequence in {dtb_file.name}; defaulting to 'panel1'.")
    else:
        warn(f"No panel-init-sequence found in {dtb_file.name}; defaulting to 'panel1'.")

    # 2. Detect external speaker amplifier vs direct RK817 Class-D speaker drive
    has_ext_amp = any(
        tok in dts
        for tok in (
            "use-ext-amplifier",
            "spk-ctl-gpios",
            "spk-con-gpio",
        )
    )
    detected_board = "v20-amp" if has_ext_amp else "rk3326-noamp"

    info(
        f"Auto-detected from '{dtb_file.name}': board='{detected_board}' "
        f"({'external amp' if has_ext_amp else 'internal RK817 Class-D'}), panel='{detected_panel}'"
    )
    return detected_board, detected_panel


def render_customized_dts(
    base_dts_text: str,
    *,
    board: str,
    panel: str,
) -> str:
    if board not in BOARD_PROFILES:
        die(f"Unknown board profile '{board}'. Valid: {', '.join(BOARD_PROFILES)}")
    panels = load_panel_profiles()
    if panel not in panels:
        die(f"Unknown panel '{panel}'. Valid: {', '.join(panels)}")

    bprof = BOARD_PROFILES[board]
    pprof = panels[panel]
    dts = base_dts_text

    # 1. Apply board audio profile (RK817 spk-volume + external vs internal Class-D amp)
    spk_hex = str(bprof["spk_volume_hex"])
    dts = re.sub(r"spk-volume\s*=\s*<0x[0-9a-fA-F]+>;", f"spk-volume = <{spk_hex}>;", dts)
    if not bprof["use_ext_amp"]:
        # Remove external amp GPIO switch on boards whose speaker is wired to RK817 SPKP/SPKN
        dts = re.sub(r"\n\t\tspk-con-gpio\s*=\s*<[^>]+>;", "", dts)

    # 2. Apply MIPI-DSI panel init sequence, display timings, and reset/power GPIOs
    dts = re.sub(
        r"(panel-init-sequence\s*=\s*\[).*?(\];)",
        rf"\g<1>{pprof['init_sequence']}\g<2>",
        dts,
        count=1,
        flags=re.S,
    )
    dts = re.sub(
        r"(panel@0\s*\{.*?\n\t\t\treset-gpios\s*=\s*)<[^>]+>(;)",
        rf"\g<1>{pprof['reset_gpios']}\g<2>",
        dts,
        count=1,
        flags=re.S,
    )
    dts = re.sub(
        r"(vcc18-lcd-n\s*\{[^}]*?\n\t\tgpio\s*=\s*)<[^>]+>(;)",
        rf"\g<1>{pprof['vcc_lcd_gpio']}\g<2>",
        dts,
        count=1,
        flags=re.S,
    )

    tim = pprof["timing"]

    def _patch_timing_block(match: re.Match) -> str:
        blk = match.group(0)
        for k, val in tim.items():
            if val is not None:
                blk = re.sub(rf"({re.escape(k)}\s*=\s*)<[^>]+>(;)", rf"\g<1><{val}>\g<2>", blk)
        return blk

    dts = re.sub(r"timing0\s*\{[^}]+\};", _patch_timing_block, dts, count=1, flags=re.S)
    return dts


def compile_configured_dtb(
    *,
    board: str,
    panel: str,
    experimental_ram: bool,
    out_dtb: Path,
) -> None:
    """
    Compile a Kernel 5.10.160 DTB tailored to the chosen board, screen panel,
    and RAM frequency ceiling (default: 328 MHz boot -> 528 MHz system; experimental: up to 666 MHz).
    """
    # Fast path: default v20-amp + panel1 already has precompiled binaries in assets/dtb/
    if board == "v20-amp" and panel == "panel1":
        prebuilt = DTB_DIR / ("rf3536k4ka_ram_test_666.dtb" if experimental_ram else "rf3536k4ka.dtb")
        if prebuilt.exists():
            out_dtb.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(prebuilt, out_dtb)
            return

    src_dts = DTB_DIR / ("rf3536k4ka_ram_test_666.dts" if experimental_ram else "rf3536k4ka_calibrated.dts")
    if not src_dts.exists():
        die(f"Base DTS source missing: {src_dts}")

    customized = render_customized_dts(src_dts.read_text(), board=board, panel=panel)
    out_dtb.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".dts", delete=False) as tf:
        tf.write(customized)
        tmp_dts = Path(tf.name)
    try:
        subprocess.run(
            ["dtc", "-I", "dts", "-O", "dtb", "-o", str(out_dtb), str(tmp_dts)],
            check=True,
            stderr=subprocess.DEVNULL,
        )
    finally:
        tmp_dts.unlink(missing_ok=True)


def calibrate_dts(source_dts: Path, out_dts: Path, out_dtb: Path) -> None:
    if not source_dts.exists():
        die(f"Source DTS file not found: {source_dts}")

    dts = source_dts.read_text()

    # 1. Boot safely at 328 MHz (freq_0 = 0x148) while keeping FSP slots for 450/528 MHz runtime promotion
    dts = re.sub(
        r"(lpddr3-params\s*\{[^}]*?freq_0\s*=\s*)<0x[0-9a-fA-F]+>;(\s*freq_1\s*=\s*)<0x[0-9a-fA-F]+>;(\s*freq_2\s*=\s*)<0x[0-9a-fA-F]+>;(\s*freq_3\s*=\s*)<0x[0-9a-fA-F]+>;",
        r"\1<0x148>;\2<0x1c2>;\3<0x210>;\4<0x210>;",
        dts,
        flags=re.S,
    )

    # 2. Cap boot/system-status-freq at 328000 kHz (0x50140) and auto-min-freq at 194000 kHz (0x2f5d0)
    dts = dts.replace(
        "system-status-freq = <0x01 0x80e80 0x08 0x80e80 0x02 0x2f5d0 0x20 0x80e80 0x1000 0x80e80 0x4000 0x80e80 0x2000 0x80e80>;",
        "system-status-freq = <0x01 0x50140 0x08 0x50140 0x02 0x2f5d0 0x20 0x50140 0x1000 0x50140 0x4000 0x50140 0x2000 0x50140>;",
    )
    dts = dts.replace("auto-min-freq = <0x6ddd0>;", "auto-min-freq = <0x2f5d0>;")
    dts = dts.replace("auto-freq-en = <0x00>;", "auto-freq-en = <0x01>;")

    # 3. Keep 666 MHz disabled in default profile (unstable on Xinyuwei 768 MB); enable up to 528 MHz
    dts = re.sub(
        r"(px30s-dmc-opp-table\s*\{.*?\n\t\topp-666000000\s*\{\n\t\t\topp-hz = <0x00 0x27b25a80>;\n\t\t\topp-microvolt = <0x[0-9a-fA-F]+>;\n)(?!\t\t\tstatus)(\t\t\};)",
        r'\1\t\t\tstatus = "disabled";\n\2',
        dts,
        flags=re.S,
    )

    # 4. Calibrate battery table (2808 mAh) and speaker attenuation (0x23 = -13.125 dB for V20 external amp)
    dts = dts.replace(
        "ocv_table = <0xdac 0xdc1 0xdda 0xded 0xdfc 0xe08 0xe12 0xe1f 0xe2e 0xe49 0xe69 0xe82 0xe9f 0xec0 0xee4 0xf0d 0xf39 0xf6a 0xfa1 0xfe5 0x1054>;\n\t\t\t\tdesign_capacity = <0xb10>;\n\t\t\t\tdesign_qmax = <0xc2b>;",
        "ocv_table = <0xdac 0xdcb 0xde6 0xdfa 0xe0b 0xe1b 0xe2c 0xe41 0xe5b 0xe86 0xeb7 0xee2 0xf09 0xf2e 0xf4f 0xf76 0xfa6 0xfd3 0xff1 0x1009 0x104c>;\n\t\t\t\tdesign_capacity = <0xaf8>;\n\t\t\t\tdesign_qmax = <0xc11>;",
    )
    dts = dts.replace("spk-volume = <0x0b>;", "spk-volume = <0x23>;")
    dts = dts.replace("spk-volume = <0x03>;", "spk-volume = <0x23>;")

    # 5. Lock USB-C OTG controller (usb@ff300000) to Host mode so USB-C DACs and
    #    phone USB tethering / USB Ethernet adapters work reliably without relying
    #    on the OTG ID pin. Loose-contact recovery is handled at runtime by
    #    hp_autoswitch.sh (recover_usb_otg).
    dts = dts.replace('dr_mode = "otg";', 'dr_mode = "host";')

    out_dts.parent.mkdir(parents=True, exist_ok=True)
    out_dts.write_text(dts)
    subprocess.run(
        ["dtc", "-I", "dts", "-O", "dtb", "-o", str(out_dtb), str(out_dts)],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    shutil.copy2(out_dtb, DTB_DIR / "rf3536k3ka.dtb")
    ok(f"Compiled calibrated DTB: {out_dtb} ({out_dtb.stat().st_size} bytes)")


def extract_k36_rootfs_overlay(k36_img: Path) -> None:
    if not k36_img.exists():
        die(f"ArkOS K36 image not found: {k36_img}")

    offset_bytes = P2_START * 512
    img_off = f"{k36_img}?offset={offset_bytes}"

    for folder in (
        AUDIO_DIR,
        CONTROLS_DIR / "daemons",
        CONTROLS_DIR / "pmk36",
        CONTROLS_DIR / "retroarch",
        KERNEL_MODULES_ARCHIVE.parent,
        SYSTEM_DIR / "bin",
    ):
        folder.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="k36_mod_extract_") as tmp_dir:
        tmp_stage = Path(tmp_dir) / "lib/modules"
        tmp_stage.mkdir(parents=True, exist_ok=True)

        if KERNEL_MODULES_ARCHIVE.exists():
            subprocess.run(
                ["tar", "-I", "zstd", "-xf", str(KERNEL_MODULES_ARCHIVE), "-C", str(tmp_stage)],
                check=True,
            )

        cmds = [
            f"rdump /lib/modules/5.10.160-gb9111f792d94-dirty {tmp_stage}",
            f"dump /home/ark/pmk36/control.txt {CONTROLS_DIR}/pmk36/control.txt",
            f"dump /home/ark/pmk36/gamecontrollerdb.txt {CONTROLS_DIR}/pmk36/gamecontrollerdb.txt",
            f"dump /usr/sbin/mount.exfat-fuse {SYSTEM_DIR}/bin/mount.exfat-fuse",
            f"dump /usr/local/bin/ogage {CONTROLS_DIR}/daemons/ogage",
            f"dump /usr/local/bin/fix_power_led {SYSTEM_DIR}/bin/fix_power_led",
            f"dump /usr/local/bin/checkbrightonboot {SYSTEM_DIR}/bin/checkbrightonboot",
            f"dump /usr/local/bin/fixvolume.sh {AUDIO_DIR}/fixvolume.sh",
            f"dump /etc/emulationstation/es_input.cfg {CONTROLS_DIR}/es_input.cfg",
            f"dump /home/ark/.config/retroarch/retroarch.cfg {CONTROLS_DIR}/retroarch/retroarch.cfg.k36",
            f"dump /home/ark/.config/retroarch32/retroarch.cfg {CONTROLS_DIR}/retroarch/retroarch32.cfg.k36",
        ]
        for c in cmds:
            subprocess.run(["/sbin/debugfs", "-R", c, img_off], check=True, stderr=subprocess.DEVNULL)

        depmod_bin = shutil.which("depmod") or "/usr/sbin/depmod"
        if Path(depmod_bin).exists():
            subprocess.run([depmod_bin, "-a", "-b", tmp_dir, "5.10.160-gb9111f792d94-dirty"], check=True)

        subprocess.run(
            f"tar -C {tmp_stage} --owner=0 --group=0 -cf - 5.10.160-gb9111f792d94-dirty "
            f"| zstd -19 -T0 -f -o {KERNEL_MODULES_ARCHIVE}",
            shell=True,
            check=True,
        )

    for exe in (
        SYSTEM_DIR / "bin/mount.exfat-fuse",
        SYSTEM_DIR / "bin/fix_power_led",
        SYSTEM_DIR / "bin/checkbrightonboot",
        CONTROLS_DIR / "daemons/ogage",
        AUDIO_DIR / "fixvolume.sh",
    ):
        os.chmod(exe, 0o755)

    ok(f"Extracted Kernel 5.10.160 modular assets from {k36_img}")
