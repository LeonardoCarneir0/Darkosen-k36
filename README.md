# dArkOSen-K36

[🇧🇷 Leia em Português (README.pt-BR.md)](README.pt-BR.md)

Hybrid OS builder, calibrated Device Trees (`DTS`/`DTB`), and hardware overlay specifically built for **R36S / K36 clones equipped with Xinyuwei (`XY6C256M32DM-H2`) RAM** — supporting both **Rockchip `RK3326-S`** (`R36S-V20 2025-05-18` batch `2549` / K36) and **original Rockchip `RK3326`** (`R36S Clone Type 1`, **Alpha**) boards — running **dArkOSen (Debian GNU/Linux 13 "Trixie", `glibc 2.41`, SDL2 `2.32.10`)** with safe **`328 MHz` boot → automatic `528 MHz` runtime RAM promotion**.

> **[ALPHA NOTICE]** Support for **Original `RK3326` + Xinyuwei RAM (`--board rk3326-noamp`)** and **`Panel 1..6` variants** is currently in **Alpha**. Please report your test results by **[opening an Issue on GitHub](https://github.com/LeonardoCarneir0/Darkosen-k36/issues)**!

---

## Is my console compatible? Check the RAM chip, not the batch number!

> [!IMPORTANT]
> **The deciding factor is the RAM chip, not the board revision or batch number.** Batch `2549` was simply the first unit we analyzed. Boards printed with **other dates, revisions, or batch numbers** (e.g. `2538`, `2541`, `2552`, `V20`, `V21`, `Type 1`...) use this same hardware stack as long as they carry a **`XINYUWEI` RAM chip**.

**How to check (takes 2 minutes):**
1. Remove the back shell screws and open the console.
2. Look at the RAM chip next to the Rockchip SoC.
3. If it reads **`XINYUWEI`** / **`XY6C256M32DM-H2`** (or another `XY...` Xinyuwei part), this project is for you, whether the SoC is **`RK3326-S`** or the **original `RK3326`**.
4. If your RAM is a different brand (Samsung, SK Hynix, Micron, Nanya, etc.), stick with standard ArkOS / dArkOS4Clone / ROCKNIX images instead.

Got a Xinyuwei board with a different batch number? Please **[open an Issue](https://github.com/LeonardoCarneir0/Darkosen-k36/issues)** with a photo so we can list it as confirmed!

---

## Why does this project exist?

Owners of **Xinyuwei RAM clones** (first analyzed on an **R36S-V20 `2025-05-18` batch `2549` / K36** unit) were stuck between two dead ends:

- **Modern images (dArkOSen, ArkOS, dArkOS4Clone on Kernel `4.4.189`):** Fail to boot (black screen or immediate freeze), even when using beta V20 `2025-05-18` DTBs.
- **Working stock / ArkOS K36 image (Kernel `5.10.160`):** Boots properly, but ships with an obsolete **Ubuntu 19.10 (`glibc 2.30`)** rootfs from 2019 — breaking almost all modern **PortMaster** ports and runtimes that require `glibc 2.34+` / `2.38+`.

**The solution:** Keep the proven low-level hardware layer (**`DDR V2.08 @ 333 MHz` bootloader + clean `5.10.160` kernel + calibrated DTB**) and run the full **dArkOSen Debian 13 (`glibc 2.41`)** root filesystem on top of it (`ext4`).

---

## Forensic Hardware Findings (Reference Unit: `R36S-V20 2025-05-18 2549`)

### Reference Motherboard Photo
This is the reference unit used during reverse engineering. **Your board's printed revision or batch number may differ.** What matters is the single **`XINYUWEI`** RAM chip next to the Rockchip SoC (`RK3326-S` or original `RK3326`) and the **`RK817`** PMIC:

<p align="center">
  <img src="docs/r36s-v20-2025-05-18-2549-motherboard.jpg" alt="R36S-V20 2025-05-18 (Batch 2549) Reference Motherboard" width="480" />
</p>

Collected directly from hardware registers (`rockchip-otp0`, `MIDR_EL1`, `/proc/iomem`, `idbloader`, and kernel `dmesg`):

| Component | Actual Hardware Detected | System Impact |
|---|---|---|
| **SoC / CPU** | **Rockchip `RK3326-S`** (Quad Cortex-A35, OTP `52 4b 33 26`, SoC ID `33260001`) | Safe ceiling is **1296 MHz @ `1.10V`** (`vdd_arm`). Legacy Kernel 4.4 DTBs pushed `1.35V` / `1.5 GHz`. |
| **GPU** | **ARM Mali-G31 MP1 r0p0** (`0x7093`, up to `520 MHz`) | Kernel `5.10.160` uses `g18p0` (**UK 11.38**); requires matching `libMali.so` (`r13p0` / UK 11.38). |
| **RAM** | **Xinyuwei `XY6C256M32DM-H2`** — **768 MB real physical RAM** (`0x00200000`–`0x2fffffff`, ~717 MB usable) | Only stable at **194 MHz and 328 MHz**. Scaling to `450/528/666/786 MHz` freezes the board immediately. |
| **Storage** | **No eMMC, no SPI Flash** (MicroSD only) | Kernel `5.10` keeps `mmc0` reserved in DTB aliases, so TF1 MicroSD is mapped to **`/dev/mmcblk1`**. |
| **PMIC / Audio** | **Rockchip `RK817`** (chip ID `0x8170` on I2C `0-0020`) | External speaker amplifier clips at `spk-volume = <0x0b>`. Calibrated to **`spk-volume = <0x03>`**. |
| **Gamepad** | Proprietary **`zed_joystick`** → **`play_joystick`** | SDL2 GUID `19000f6a706c61795f6a6f7973746900` (instead of `GO-Super Gamepad` expected by dArkOSen). |
| **Display** | MIPI-DSI **`640×480 @ 59 Hz`** (4 lanes) | Panel init sequence matches `rf3536k4ka.dtb` / `rf3536k3ka.dtb`. |

### Why stock/beta V20 `2025-05-18` DTBs on dArkOSen fail on this board
1. **Incompatible `idbloader` (DDR blob):** Standard dArkOSen images use an MBR bootloader designed for 1 GB @ 666 MHz boards, which fails to initialize the 768 MB Xinyuwei RAM before the kernel or DTB even loads.
2. **RAM frequency above 328 MHz:** Beta V20 DTBs target 1 GB units running at 528–666 MHz; batch `2549` Xinyuwei chips crash above `328 MHz`.
3. **Kernel & Partitioning mismatch:** dArkOSen expects Kernel `4.4.189`, `btrfs`, `/dev/mmcblk0p2`, and `GO-Super Gamepad`; this board's 5.10 stack uses `ext4`, `/dev/mmcblk1p2`, and `play_joystick`.

### Factory Kernel "Fake RAM" Discovery
Binary inspection of the factory `5.10.160` `Image` (`pangjianwen@git` / `bruce@zed`) revealed that the manufacturer patched `si_meminfo` / `/proc/meminfo` to report **`+256 MB` of fake RAM** (showing **973 MB** in RetroArch) or double the value (**~1.4 GB**), causing PortMaster games to crash when allocating non-existent RAM.
- **Fix:** We use the clean **ArkOS K36 `5.10.160-gc18be26ca0ba-dirty` (`lw@git`)** kernel binary, which keeps all hardware drivers intact and accurately reports the real **~717 MB RAM** + **512 MB ZRam (`lz4`)**.

---

## Supported SD Card Sizes

The partitioning scripts automatically read the exact sector count of your target SD card (`/sys/block/<dev>/size`) and dynamically allocate all remaining space to `EASYROMS` (`exFAT`). **Any MicroSD card from 16 GB up to 512 GB+ is supported out of the box:**

| SD Card Size | `BOOT` (FAT16) | `ROOTFS` (Debian 13 `ext4`) | `EASYROMS` (`exFAT`) |
|---|---|---|---|
| **16 GB** (~14.9 GiB) | 500 MB | 9.5 GB (~2 GB free) | ~4.9 GB |
| **32 GB** (~29.1 GiB) | 500 MB | 9.5 GB (~2 GB free) | **~19.1 GB** |
| **64 GB** (~59.5 GiB) | 500 MB | 9.5 GB (~2 GB free) | **~49.5 GB** |
| **128 GB** (~119 GiB) | 500 MB | 9.5 GB (~2 GB free) | **~109 GB** |
| **256 GB+** | 500 MB | 9.5 GB (~2 GB free) | **All remaining space** |

---

## Key Fixes Applied by the Hybrid Stack

1. **Debian 13 (`glibc 2.41`) over clean Kernel `5.10.160`:** `ROOTFS` converted from `btrfs` to `ext4` (without `orphan_file`/`metadata_csum_seed` for full compatibility with `uInitrd`'s `e2fsck`) + Kernel `5.10.160` modules transplanted into `/usr/lib/modules/`.
2. **`exFAT` mounting without `Emergency Mode`:** Transplants `libfuse.so.2.9.9` (`aarch64-linux-gnu`) required by `mount.exfat-fuse` on Debian 13 (which ships only `libfuse3.so.4`), plus `nofail` flags in `/etc/fstab`.
3. **Mali-G31 GPU (`UK 11.38`) alignment:** Points both 64-bit and 32-bit `libMali.so` symlinks to `libmali-bifrost-g31-rxp0-gbm.so` (`r13p0` / **UK 11.38**), fixing `file /dev/mali0 is not of a compatible version (user 10.6, kernel 11.38)`.
4. **Safe `328 MHz` RAM Boot → Automatic `528 MHz` Runtime Promotion (+ 512 MB `lz4` ZRam):** U-Boot and the kernel boot safely at `328 MHz`, then `k36-ram-autoset.service` gradually promotes the DMC clock (`328 → 450 → 528 MHz`, +61% memory bandwidth while keeping unstable `666 MHz` disabled) with SHA-256 verification and automatic anti-bootloop fallback to `328 MHz`.
5. **Multi-Board (`RK3326-S` & Original `RK3326` + Xinyuwei) & `Panel 1..6` Support:** Dedicated hardware profiles for external-amp boards (`--board v20-amp`, `spk-volume = 0x23`) and original-`RK3326` `R36S Clone Type 1` boards without external amp (`--board rk3326-noamp`, internal Class-D `0x03`), an authentic MIPI-DSI byte fingerprint detector (`detect-dtb` / `--from-dtb`) that never relies on fake OS labels, and **all 12 recovery DTBs pre-built in `BOOT/panels/`** for instant swap from Windows/Mac/Phone.
6. **Full `play_joystick` Mapping, A/B Fix & Live Calibrator:** Injects the `play_joystick` GUID into EmulationStation, RetroArch 64/32-bit, system/PortMaster `gamecontrollerdb.txt`, `buttonmon.sh`, `ogage`, and `fn_menu_watcher.sh`; includes `Calibrar_e_Testar_Analogicos.sh` on-device.
7. **Clean Audio (`RK817` + USB-C DAC) with Speaker Protection:** Per-board hardware gain calibration + automatic routing in `hp_autoswitch.service` (priority: USB-C DAC → 3.5 mm jack → internal speaker).
8. **Persistent Clock (No RTC Battery) & Host Timezone Auto-Detection:** Inherits your PC's timezone automatically (changeable on-device via **Options → System → Change Time**) and installs `save-clock.service`.
9. **dArkOSen Logos + USB Tethering (Android & iPhone) + USB Ethernet:** Custom `640×480` logos + Kernel `5.10.160` `.ko` modules (`usbnet`, `rndis_host`, `cdc_ncm`, `cdc_ether`, `ipheth`, `asix`, `ax88179_178a`) with plug-and-play DHCP on the OTG port (`dr_mode = "host"`).

---

## Repository Layout

```text
darkosen-k36/
├── pyproject.toml                  # PEP 621 package metadata & CLI script definition
├── darkosen_k36.py                 # CLI entrypoint wrapper (`python3 darkosen_k36.py ...`)
├── darkosen_k36/                   # Modular Python Package
│   ├── cli.py                      # ArgumentParser & subcommand routing
│   ├── config.py                   # Paths, GPT constants, and system templates
│   ├── disk.py                     # Block device safety validation & dynamic GPT layout
│   ├── patcher.py                  # BOOT, ROOTFS, RetroArch, audio, and clock patchers
│   ├── builder.py                  # High-level workflows (check, build, patch, ram-mode, resize)
│   ├── overlay_extractor.py        # DTS calibration compiler & K36 ext4 overlay extractor
│   └── utils.py                    # Logging, shell execution, WSL2/timezone helpers
├── assets/                         # Static hardware & OS assets organized cleanly by function
│   ├── audio/                      # RK817 ALSA state & automatic routing (hp_autoswitch + USB-C DAC)
│   ├── boot_logos/                 # 640×480 U-Boot splash & 220×110 battery charging BMPs
│   ├── controls/                   # play_joystick mappings (ES, RetroArch, PortMaster, and key daemons)
│   ├── device_tools/               # On-device tools (Calibrar_e_Testar_Analogicos.sh, Diagnostico_Hardware_Real.sh, Testar_RAM_Frequencia.sh)
│   ├── dtb/                        # Calibrated safe (328 MHz) & experimental (666 MHz) DTS/DTB files
│   ├── kernel/                     # Packed Kernel 5.10.160 modules archive (modules-5.10.160.tar.zst)
│   ├── network/                    # udev rule & DHCP hotplug script for USB Tethering & USB Ethernet
│   └── system/                     # System binaries, configs, and libs (libfuse2, exfat-fuse, ZRam, clock)
└── docs/                           # Reference hardware photos & documentation
```

---

## Usage (Linux & Windows WSL2)

> **Warning:** `darkosen_k36.py` blocks NVMe and root system drives, and asks for explicit device confirmation before erasing an SD card. Always double-check your SD card device with `lsblk` (e.g., `/dev/sda` or `/dev/sdb`). **Do not run official dArkOSen OTA updates that overwrite `/boot`**, as they will replace Kernel `5.10.160` with `4.4.189`.

### 1. Check Dependencies (Linux or Windows WSL2 + `usbipd-win`)
```bash
python3 darkosen_k36.py check
```
*(On Windows: install WSL2 + Ubuntu and `usbipd-win`, attach your USB SD card reader into WSL2, then run the commands below inside Ubuntu. If your USB adapter reports `removable=0` in WSL2, add `--allow-non-removable`.)*

### 2. Build & Flash a New SD Card in One Command (16 GB / 32 GB / 64 GB / 128 GB+)
Download and extract `ArkOS_K36_v2.0_08112025.img` and `dArkOSen_R36_11112026.img` anywhere on your PC (no need to copy them into this folder):
```bash
sudo ./darkosen-k36 build \
  --device /dev/sda \
  --k36 /path/to/ArkOS_K36_v2.0_08112025.img \
  --darkos /path/to/dArkOSen_R36_11112026.img
```
*(Optional flags: `--board v20-amp|rk3326-noamp`, `--panel panel1..panel6`, `--from-dtb /path/to/original_boot`, `--ram-mhz 528|450|328`, `--rootfs-gb 9.5`, `--timezone UTC`, `--dry-run`.)*

### 3. Patch an Existing Hybrid SD Card
```bash
sudo ./darkosen-k36 patch --device /dev/sda
```

### 4. How to Identify Your Board & Screen Panel (Even When Stock OS Lies!)
Clone firmwares often mislabel DTBs, **but the raw MIPI-DSI init sequence bytes inside a working DTB never lie**:
1. **If you have a backup of your original working `BOOT` folder (or `.dtb`):**
   ```bash
   # Instantly fingerprint real board (v20-amp vs rk3326-noamp) and panel (panel1..panel6)
   ./darkosen-k36 detect-dtb /path/to/original_boot_folder

   # Or build/patch auto-detecting everything directly from it:
   sudo ./darkosen-k36 patch --device /dev/sda --from-dtb /path/to/original_boot_folder
   ```
2. **If you have NO backup and get a black screen on first boot:**
   - All **12 pre-compiled DTBs** (`v20-amp` & `rk3326-noamp` × `panel1..panel6`) are placed inside `BOOT/panels/` (accessible on Windows, macOS, Linux, or an Android phone!).
   - Simply copy `rk3326-noamp_panel2.dtb` (or `panel3..6`) from `BOOT/panels/` to the root of `BOOT` as `rf3536k4ka.dtb`. On a booted handheld, you can also switch profiles anytime via **Options → Tools → `Trocar_Painel_e_Placa`**.

### 5. Resize an Existing 12 GB `ROOTFS` Card to 9.5 GB `ROOTFS`
```bash
sudo ./darkosen-k36 resize --device /dev/sda --rootfs-gb 9.5
```

### 6. Post-Boot RAM Clock Management (`328 MHz` Boot → `528 MHz` System)
By default, every card boots safely at **`328 MHz`** and automatically promotes RAM to **`528 MHz`** in userspace (with crash-loop protection). You can change the post-boot clock from your PC or handheld:

```bash
# Recommended default (328 MHz boot -> 528 MHz runtime)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode standard

# Conservative mode (locked 328 MHz)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode safe

# Experimental (also unlocks 666 MHz OPP in DTB for manual testing)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode experimental
```
> **Note:** You can also edit `BOOT/ram_freq.txt` in any text editor (`528000000`, `450000000`, or `328000000`) or open **Options → Tools → `Testar_RAM_Frequencia`** on the handheld.

---

## Credits & Special Thanks

- **Special thanks / Honorable mention to [`Plane-Customer3162`](https://www.reddit.com/user/Plane-Customer3162/)** for kindly providing the working stock boot files after I had lost the original SD card contents — without that dump, this reverse-engineering effort and hybrid build would not have been possible.
- **ArkOS** (`christianhaitian`), **ArkOS-K36** (`AeolusUX`), **dArkOSen**, and the **PortMaster** team for their incredible community projects.

## License

- All original build scripts, documentation, and custom assets in this repository are licensed under the **[MIT License](LICENSE)**.
- Linux Kernel `5.10.160` modules (`.ko`), Device Tree files (`.dts`/`.dtb`), and `exfat-fuse` binaries in `rootfs_overlay/` are licensed under **GPL-2.0**.
- `libfuse2` (`libfuse.so.2.9.9`) is licensed under **LGPL-2.1**.
