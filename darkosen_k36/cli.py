"""
Command-line interface parser and entrypoint for darkosen-k36.
"""

from __future__ import annotations

import argparse
from typing import Iterable, Optional

from . import __version__
from .builder import (
    cmd_build,
    cmd_check,
    cmd_detect_dtb,
    cmd_patch,
    cmd_prepare_overlay,
    cmd_ram_mode,
    cmd_resize,
)
from .config import BOARD_PROFILES, PANEL_CHOICES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="darkosen_k36.py",
        description=(
            "Unified hybrid dArkOSen (Debian 13) + ArkOS K36 (Kernel 5.10.160) "
            "SD card tool for R36S-V20 (2549) / K36 / Clone Type 1 (RK3326 & RK3326-S + Xinyuwei RAM)."
        ),
    )
    parser.add_argument("-V", "--version", action="version", version=f"darkosen-k36 {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Verify Linux/WSL tools, kernel btrfs support, and repository assets")
    p_check.set_defaults(func=cmd_check)

    p_detect = sub.add_parser(
        "detect-dtb",
        help="Identify real board profile (v20-amp vs rk3326-noamp) and screen panel (panel1..6) from an original DTB or BOOT folder",
    )
    p_detect.add_argument("path", help="Path to original .dtb file or extracted BOOT directory")
    p_detect.set_defaults(func=cmd_detect_dtb)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("-d", "--device", required=True, help="Target SD card block device (e.g. /dev/sda or /dev/sdb)")
        sp.add_argument(
            "--allow-non-removable",
            action="store_true",
            help="Allow flashing devices where sysfs removable=0 (e.g. some USB adapters / WSL2)",
        )
        sp.add_argument("--dry-run", action="store_true", help="Simulate all operations without modifying disks or files")

    def add_hardware_profile_args(sp: argparse.ArgumentParser, *, default_board: Optional[str]) -> None:
        sp.add_argument(
            "--board",
            choices=tuple(BOARD_PROFILES.keys()),
            default=default_board,
            help=(
                "Hardware audio/board profile: 'v20-amp' (V20 2549 / K36 with external speaker amp, spk 0x23) "
                "or 'rk3326-noamp' (Original RK3326 Clone Type 1 + Xinyuwei RAM without external amp, Class-D 0x03)"
            ),
        )
        sp.add_argument(
            "--panel",
            choices=PANEL_CHOICES,
            default="panel1" if default_board is not None else None,
            help="MIPI-DSI display panel variant (panel1 .. panel6). All 12 recovery DTBs are also placed in BOOT/panels/.",
        )
        sp.add_argument(
            "--from-dtb",
            help="Auto-detect --board and --panel directly from an original stock/clone .dtb file or BOOT folder",
        )
        sp.add_argument(
            "--ram-mhz",
            type=int,
            choices=(328, 450, 528),
            default=528,
            help="Post-boot runtime RAM frequency in MHz (boot always starts safely at 328 MHz; default: 528)",
        )
        sp.add_argument(
            "--experimental-ram",
            action="store_true",
            help="Also unlock unstable 666 MHz OPP in the DTB for temporary manual testing",
        )

    p_build = sub.add_parser("build", help="Build and flash a hybrid SD card from scratch (supports >= 16 GB cards)")
    add_common(p_build)
    p_build.add_argument("--k36", help="Path to ArkOS_K36 .img file (auto-detected if placed in cache/ or repo root)")
    p_build.add_argument("--darkos", help="Path to dArkOSen .img file (auto-detected if placed in cache/ or repo root)")
    p_build.add_argument("--rootfs-gb", type=float, default=9.5, help="ROOTFS ext4 partition size in GiB (default: 9.5)")
    p_build.add_argument("--timezone", help="Override target timezone (e.g. UTC, America/New_York). Defaults to host timezone.")
    add_hardware_profile_args(p_build, default_board="v20-amp")
    p_build.add_argument("-y", "--yes", action="store_true", help="Skip interactive confirmation prompt")
    p_build.set_defaults(func=cmd_build)

    p_patch = sub.add_parser(
        "patch",
        help="Apply latest kernel/DTB/audio/RAM-528/USB-tethering/controls patches to an existing hybrid SD card",
    )
    add_common(p_patch)
    p_patch.add_argument("--timezone", help="Override target timezone (default: host timezone)")
    add_hardware_profile_args(p_patch, default_board=None)
    p_patch.set_defaults(func=cmd_patch)

    p_ram = sub.add_parser(
        "ram-mode",
        help="Switch post-boot RAM clock profile on an existing SD card (safe=328 MHz, standard=528 MHz, experimental=666 MHz DTB)",
    )
    add_common(p_ram)
    p_ram.add_argument(
        "--mode",
        choices=["safe", "standard", "experimental"],
        required=True,
        help="RAM profile: 'safe' (328 MHz), 'standard' (328 boot -> 528 MHz), or 'experimental' (unlock 666 MHz DTB)",
    )
    p_ram.set_defaults(func=cmd_ram_mode)

    p_resize = sub.add_parser("resize", help="Resize ROOTFS ext4 partition and expand EASYROMS exFAT preserving data")
    add_common(p_resize)
    p_resize.add_argument("--rootfs-gb", type=float, default=9.5, help="New ROOTFS size in GiB (default: 9.5)")
    p_resize.set_defaults(func=cmd_resize)

    p_prep = sub.add_parser("prepare-overlay", help="Compile calibrated DTB and optionally extract K36 rootfs overlay")
    p_prep.add_argument("--dts", help="Source DTS file to calibrate (defaults to assets/dtb/rf3536k4ka_calibrated.dts)")
    p_prep.add_argument("--k36", help="Optional ArkOS K36 .img file to extract Kernel 5.10.160 modules/binaries from")
    p_prep.set_defaults(func=cmd_prepare_overlay)

    return parser


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    args.func(args)
