# dArkOSen-K36

[🇺🇸 Read in English (README.md)](README.md)

Solução híbrida, scripts automatizados e Device Trees (`DTS`/`DTB`) calibrados projetados especificamente para **clones R36S / K36 equipados com memória RAM Xinyuwei (`XY6C256M32DM-H2`)** — suportando tanto placas com **Rockchip `RK3326-S`** (`R36S-V20 2025-05-18` lote `2549` / K36) quanto placas com **Rockchip `RK3326` original** (`R36S Clone Type 1`, **em Alpha**) — rodando o **dArkOSen (Debian GNU/Linux 13 "Trixie", `glibc 2.41`, SDL2 `2.32.10`)** com **boot seguro em `328 MHz` → promoção automática para `528 MHz` no sistema**.

> **[AVISO ALPHA]** O suporte para placas **`RK3326` Original + RAM Xinyuwei (`--board rk3326-noamp`)** e variantes de tela **`Panel 1..6`** está em fase **Alpha**. Por favor, envie seu feedback **[abrindo uma Issue no GitHub](https://github.com/LeonardoCarneir0/Darkosen-k36/issues)**!

---

## Meu console é compatível? Olhe o chip de RAM, não o número do lote!

> [!IMPORTANT]
> **O que define a compatibilidade é o chip de memória RAM, não a revisão da placa nem o número do lote.** O lote `2549` foi só a primeira unidade analisada. Placas com **outras datas, revisões ou números de lote** (ex.: `2538`, `2541`, `2552`, `V20`, `V21`, `Type 1`...) usam a mesma base de hardware desde que tenham um **chip de RAM `XINYUWEI`**.

**Como conferir (leva 2 minutos):**
1. Tire os parafusos da tampa traseira e abra o console.
2. Olhe o chip de memória ao lado do processador Rockchip.
3. Se estiver escrito **`XINYUWEI`** / **`XY6C256M32DM-H2`** (ou outro código `XY...` da Xinyuwei), o projeto é para você, seja o processador **`RK3326-S`** ou o **`RK3326` original**.
4. Se a RAM for de outra marca (Samsung, SK Hynix, Micron, Nanya etc.), use as imagens padrão do ArkOS / dArkOS4Clone / ROCKNIX.

Tem uma placa Xinyuwei com outro número de lote? **[Abra uma Issue](https://github.com/LeonardoCarneir0/Darkosen-k36/issues)** com a foto para a gente listar como confirmada!

---

## Por que este projeto existe?

Quem tem **clones com memória Xinyuwei** (analisado primeiro numa unidade **R36S-V20 `2025-05-18` lote `2549` / K36**) ficava preso entre dois extremos:

- **Sistemas novos (dArkOSen, ArkOS, dArkOS4Clone com Kernel `4.4.189`):** Não dão boot (tela preta ou travamento imediato), mesmo usando os DTBs beta da placa V20 `2025-05-18`.
- **Sistema funcional (ArkOS K36 / fábrica com Kernel `5.10.160`):** Dá boot normalmente, mas usa um *rootfs* do **Ubuntu 19.10 (`glibc 2.30`)**, descontinuado em 2020 — impedindo a execução de quase todos os jogos recentes do **PortMaster**.

**A solução:** Manter a camada física que funciona nesta placa (**Bootloader `DDR V2.08 @ 333 MHz` + Kernel `5.10.160` limpo + DTB calibrado**) e rodar por cima o **sistema operacional completo Debian 13 (`glibc 2.41`) do dArkOSen** em `ext4`.

---

## Raio-X Forense do Hardware (Unidade de Referência: `R36S-V20 2025-05-18 2549`)

### Foto de Referência da Placa-Mãe
Esta é a unidade usada na engenharia reversa. **A revisão ou o número de lote impresso na sua placa pode ser diferente.** O que importa é o chip de RAM **`XINYUWEI`** ao lado do processador Rockchip (`RK3326-S` ou `RK3326` original) e do PMIC **`RK817`**:

<p align="center">
  <img src="docs/r36s-v20-2025-05-18-2549-motherboard.jpg" alt="Placa-mãe de referência R36S-V20 2025-05-18 (Lote 2549)" width="480" />
</p>

Dados coletados diretamente do hardware (`rockchip-otp0`, `MIDR_EL1`, `/proc/iomem`, `idbloader` e `dmesg`):

| Componente | Especificação Real Detectada | Impacto no Sistema |
|---|---|---|
| **SoC / CPU** | **Rockchip `RK3326-S`** (4× Cortex-A35, OTP `52 4b 33 26`, SoC ID `33260001`) | Teto seguro de **1296 MHz @ `1.10V`** (`vdd_arm`). DTBs de Kernel 4.4 tentavam aplicar `1.35V` / `1.5 GHz`. |
| **GPU** | **ARM Mali-G31 MP1 r0p0** (`0x7093`, até `520 MHz`) | Driver do Kernel `5.10.160` é `g18p0` (**UK 11.38**); exige `libMali.so` compatível (`r13p0` / UK 11.38). |
| **Memória RAM** | **Xinyuwei `XY6C256M32DM-H2`** — **768 MB físicos reais** (`0x00200000`–`0x2fffffff`, ~717 MB utilizáveis) | Opera de forma estável apenas em **194 MHz e 328 MHz**. Escalar para `450/528/666/786 MHz` trava o console. |
| **Armazenamento** | **Sem eMMC e sem SPI Flash** (apenas MicroSD) | Como o DTB do Kernel `5.10` mantém o nó `mmc0` reservado, o slot TF1 é mapeado em **`/dev/mmcblk1`**. |
| **PMIC / Áudio** | **Rockchip `RK817`** (chip ID `0x8170` via I2C `0-0020`) | Amplificador externo satura com `spk-volume = <0x0b>`. Calibrado para **`spk-volume = <0x03>`**. |
| **Controles** | Driver proprietário **`zed_joystick`** → **`play_joystick`** | GUID SDL2 `19000f6a706c61795f6a6f7973746900` (diferente do `GO-Super Gamepad` esperado pelo dArkOSen). |
| **Tela** | Painel MIPI-DSI **`640×480 @ 59 Hz`** (4 lanes) | Sequência DSI compatível com `rf3536k4ka.dtb` / `rf3536k3ka.dtb`. |

### Por que os DTBs beta da `V20 2025-05-18` no dArkOSen não funcionam nesta placa?
1. **Bootloader incompatível:** O `idbloader` da imagem padrão do dArkOSen (MBR) não inicializa a RAM Xinyuwei de 768 MB a `333 MHz` — a placa trava antes mesmo de carregar o kernel ou o DTB.
2. **Frequência de RAM acima de 328 MHz:** Os DTBs beta da V20 foram feitos para unidades com 1 GB de RAM a `528/666 MHz`, enquanto o lote `2549` com Xinyuwei 768 MB congela acima de `328 MHz`.
3. **Diferença de Kernel (`4.4.189` vs `5.10.160`) e Particionamento:** O dArkOSen espera `root=/dev/mmcblk0p2` em `btrfs` e controles `GO-Super Gamepad`, enquanto esta revisão usa `mmcblk1p2` em `ext4` e `play_joystick`.

### Descoberta sobre o Kernel de fábrica ("RAM falsa")
Na análise do binário `Image` de fábrica (`5.10.160`, compilado por `pangjianwen@git` / `bruce@zed`), verificamos que o fabricante adulterou o reporte de memória (`si_meminfo` / `/proc/meminfo`) para somar **`+256 MB` falsos** (mostrando **973 MB** no RetroArch) ou dobrar a leitura (mostrando **~1,4 GB**), fazendo jogos do PortMaster sofrerem crash ao tentar alocar memória inexistente.
- **Correção:** Utilizamos o kernel **`5.10.160-gc18be26ca0ba-dirty` limpo do ArkOS K36 (`lw@git`)**, que mantém todos os drivers do hardware e reporta fielmente os **~717 MB reais** + **512 MB de Swap ZRam (`lz4`)**.

---

## Tamanhos de Cartão SD Suportados

Os scripts de particionamento leem automaticamente o total exato de setores do seu cartão (`/sys/block/<dev>/size`) e destinam todo o espaço restante à partição `EASYROMS` (`exFAT`). **Qualquer cartão MicroSD de 16 GB até 512 GB+ é suportado automaticamente:**

| Cartão MicroSD | `BOOT` (FAT16) | `ROOTFS` (Debian 13 `ext4`) | `EASYROMS` (`exFAT`) |
|---|---|---|---|
| **16 GB** (~14,9 GiB) | 500 MB | 9,5 GB (~2 GB livres) | ~4,9 GB |
| **32 GB** (~29,1 GiB) | 500 MB | 9,5 GB (~2 GB livres) | **~19,1 GB** |
| **64 GB** (~59,5 GiB) | 500 MB | 9,5 GB (~2 GB livres) | **~49,5 GB** |
| **128 GB** (~119 GiB) | 500 MB | 9,5 GB (~2 GB livres) | **~109 GB** |
| **256 GB+** | 500 MB | 9,5 GB (~2 GB livres) | **Todo o espaço restante** |

---

## Principais Correções Aplicadas

1. **Debian 13 (`glibc 2.41`) sobre Kernel `5.10.160` limpo:** `ROOTFS` convertido de `btrfs` para `ext4` (sem `orphan_file`/`metadata_csum_seed` para compatibilidade total com o `e2fsck` do `uInitrd`) + módulos do Kernel `5.10.160` transplantados para `/usr/lib/modules/`.
2. **Montagem de `/roms` (`exFAT`) sem cair em `Emergency Mode`:** Transplante da `libfuse.so.2.9.9` (`aarch64-linux-gnu`) necessária para o `mount.exfat-fuse` rodar no Debian 13 (que traz apenas `libfuse3.so.4`), somado à flag `nofail` no `/etc/fstab`.
3. **Aceleração Gráfica Mali-G31 (`UK 11.38`):** Alinhamento dos links `libMali.so` (64-bit e 32-bit) para `libmali-bifrost-g31-rxp0-gbm.so` (`r13p0` / **UK 11.38**), eliminando o erro `file /dev/mali0 is not of a compatible version (user 10.6, kernel 11.38)`.
4. **Boot Seguro de RAM em `328 MHz` → Promoção Automática para `528 MHz` no Sistema (+ ZRam `512 MB` `lz4`):** O U-Boot e o Kernel iniciam com segurança em `328 MHz`, e o serviço `k36-ram-autoset.service` promove a RAM em etapas (`328 → 450 → 528 MHz`, +61% de banda, sem o `666 MHz` instável) com teste SHA-256 e proteção anti-bootloop (se travar, reverte sozinho para `328 MHz`).
5. **Suporte Multi-Placa (`RK3326-S` e `RK3326` Original + Xinyuwei) & Painéis `Panel 1..6`:** Perfis dedicados para placas com amplificador externo (`--board v20-amp`, `spk-volume = 0x23`) e placas `R36S Clone Type 1` com `RK3326` original sem amp externo (`--board rk3326-noamp`, Class-D interno `0x03`), detector automático de DTB (`detect-dtb` / `--from-dtb`) que lê os bytes reais MIPI-DSI sem depender de nomes falsos do sistema, e **12 DTBs prontos em `BOOT/panels/`** para recuperação rápida no Windows/Mac/Celular.
6. **Controles (`play_joystick`), Botões A/B e Calibrador ao Vivo:** Injeta o GUID do `play_joystick` no EmulationStation, RetroArch 64/32-bit, `gamecontrollerdb.txt` do sistema e PortMaster, `buttonmon.sh`, `ogage` e `fn_menu_watcher.sh`; inclui `Calibrar_e_Testar_Analogicos.sh` direto no console.
7. **Áudio Calibrado (`RK817` + USB-C DAC) sem Estourar:** Atenuação calibrada por perfil de placa + roteamento automático no `hp_autoswitch.service` (prioridade: DAC USB-C → Fone P2 3,5 mm → Alto-falante interno).
8. **Relógio Persistente (sem Bateria RTC) e Fuso Automático:** Herda automaticamente o fuso horário do PC onde você rodar o script (também pode ser alterado no portátil em **Options → System → Change Time**) e instala o `save-clock.service`.
9. **Logos do dArkOSen + USB Tethering (Android & iPhone) + USB Ethernet:** Logos `640×480` + módulos `.ko` compilados para o Kernel `5.10.160` (`usbnet`, `rndis_host`, `cdc_ncm`, `cdc_ether`, `ipheth`, `asix`, `ax88179_178a`) com DHCP plug-and-play na porta OTG (`dr_mode = "host"`).

---

## Arquitetura do Projeto

```text
darkosen-k36/
├── pyproject.toml                  # Metadados PEP 621 e definição do pacote Python
├── darkosen_k36.py                 # Wrapper CLI (`python3 darkosen_k36.py ...`)
├── darkosen_k36/                   # Pacote Python Modular
│   ├── cli.py                      # ArgumentParser e roteamento de subcomandos
│   ├── config.py                   # Caminhos, constantes GPT e templates de configuração
│   ├── disk.py                     # Validação de segurança de disco e particionamento GPT
│   ├── patcher.py                  # Patchers de BOOT, ROOTFS, RetroArch, áudio e relógio
│   ├── builder.py                  # Fluxos principais (check, build, patch, ram-mode, resize)
│   ├── overlay_extractor.py        # Compilador de calibração DTS e extrator de overlay do K36
│   └── utils.py                    # Logs, execução de comandos e detecção de WSL2/fuso horário
├── assets/                         # Recursos estáticos organizados por função (sem pastas profundas)
│   ├── audio/                      # Estado ALSA RK817 e roteamento automático (hp_autoswitch + USB-C DAC)
│   ├── boot_logos/                 # Logos de boot 640×480 e ícones de carregamento de bateria 220×110
│   ├── controls/                   # Mapeamentos play_joystick (ES, RetroArch, PortMaster e daemons)
│   ├── device_tools/               # Ferramentas no portátil (Calibrar_e_Testar_Analogicos.sh, Diagnostico_Hardware_Real.sh, Testar_RAM_Frequencia.sh)
│   ├── dtb/                        # Arquivos DTS/DTB calibrados (328 MHz seguro e 666 MHz experimental)
│   ├── kernel/                     # Módulos do Kernel 5.10.160 compactados (modules-5.10.160.tar.zst)
│   ├── network/                    # Regra udev e script hotplug/DHCP para USB Tethering & USB Ethernet
│   └── system/                     # Binários, configs e libs de sistema (libfuse2, exfat-fuse, ZRam, relógio)
└── docs/                           # Fotos de referência da placa-mãe e documentação
```

---

## Como Usar (Linux & Windows WSL2)

> **Aviso:** O `darkosen_k36.py` bloqueia SSDs NVMe e o disco do sistema, além de pedir confirmação explícita antes de formatar o cartão SD. Sempre confira o dispositivo correto com `lsblk` (ex.: `/dev/sda` ou `/dev/sdb`). **Não execute atualizações OTA oficiais do dArkOSen que sobrescrevam `/boot`**, pois elas trocam o Kernel `5.10.160` pelo `4.4.189`.

### 1. Verificar Dependências (Linux ou Windows WSL2 + `usbipd-win`)
```bash
python3 darkosen_k36.py check
```
*(No Windows: instale WSL2 + Ubuntu e `usbipd-win`, conecte o leitor USB de cartão SD no WSL2 e rode os comandos abaixo dentro do Ubuntu. Se o adaptador USB reportar `removable=0` no WSL2, passe `--allow-non-removable`.)*

### 2. Gravar um cartão SD do zero em um único comando (16 GB / 32 GB / 64 GB / 128 GB+)
Baixe e descompacte `ArkOS_K36_v2.0_08112025.img` e `dArkOSen_R36_11112026.img` em qualquer pasta do seu PC (não precisa copiar para dentro do projeto):
```bash
sudo ./darkosen-k36 build \
  --device /dev/sda \
  --k36 /caminho/para/ArkOS_K36_v2.0_08112025.img \
  --darkos /caminho/para/dArkOSen_R36_11112026.img
```
*(Flags opcionais: `--board v20-amp|rk3326-noamp`, `--panel panel1..panel6`, `--from-dtb /caminho/para/boot_original`, `--ram-mhz 528|450|328`, `--rootfs-gb 9.5`, `--timezone UTC`, `--dry-run`.)*

### 3. Aplicar apenas as correções mais recentes em um cartão já gravado
```bash
sudo ./darkosen-k36 patch --device /dev/sda
```

### 4. Como saber qual é a sua Placa e Painel de Tela (mesmo quando o sistema original mente!)
Sistemas clones costumam renomear DTBs de forma genérica, mas **os bytes hexadecimais da sequência MIPI-DSI dentro do DTB que dava vídeo nunca mentem**:
1. **Se você tem backup da pasta `BOOT` (ou `.dtb`) original que funcionava:**
   ```bash
   # Descobre na hora a placa real (v20-amp vs rk3326-noamp) e o painel real (panel1..panel6)
   ./darkosen-k36 detect-dtb /caminho/para/pasta_boot_original

   # Ou já grava/atualiza detectando tudo automaticamente:
   sudo ./darkosen-k36 patch --device /dev/sda --from-dtb /caminho/para/pasta_boot_original
   ```
2. **Se você NÃO tem backup nenhum e a tela ficou preta ao ligar:**
   - Todos os **12 DTBs** (`v20-amp` e `rk3326-noamp` × `panel1..panel6`) já ficam salvos prontos dentro da partição `BOOT/panels/` (visível no Windows, Mac, Linux ou até no celular!).
   - Basta abrir `BOOT/panels/`, copiar `rk3326-noamp_panel2.dtb` (ou `panel3..6`) para a raiz da `BOOT` renomeando para `rf3536k4ka.dtb` (veja `LEIA-ME_PAINEIS_TELA.txt` na partição `BOOT`). No console com tela ligada, você também pode trocar a qualquer momento em **Options → Tools → `Trocar_Painel_e_Placa`**.

### 5. Redimensionar um cartão de 12 GB `ROOTFS` para 9.5 GB `ROOTFS`
```bash
sudo ./darkosen-k36 resize --device /dev/sda --rootfs-gb 9.5
```

### 6. Gerenciamento de Clock da RAM (`328 MHz` no Boot → `528 MHz` no Sistema)
Por padrão, todo cartão inicia o boot com segurança em **`328 MHz`** e sobe automaticamente para **`528 MHz`** ao entrar no sistema (com guarda anti-bootloop). Se quiser ajustar pelo PC ou pelo portátil:

```bash
# Padrão recomendado (boot 328 MHz -> sistema 528 MHz)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode standard

# Modo conservador (328 MHz fixo)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode safe

# Experimental (também destrava 666 MHz no DTB para testes manuais)
sudo ./darkosen-k36 ram-mode --device /dev/sda --mode experimental
```
> **Nota:** Você também pode editar o número dentro de `BOOT/ram_freq.txt` no Bloco de Notas (`528000000`, `450000000` ou `328000000`) ou abrir **Options → Tools → `Testar_RAM_Frequencia`** no portátil.

---

## Créditos e Menção Honrosa

- **Menção honrosa e agradecimento especial a [`Plane-Customer3162`](https://www.reddit.com/user/Plane-Customer3162/)** por ter disponibilizado os arquivos originais de boot do cartão que funcionava depois que eu havia perdido o conteúdo do meu cartão original — sem esse dump, a engenharia reversa e esta compilação híbrida não teriam sido possíveis.
- **ArkOS** (`christianhaitian`), **ArkOS-K36** (`AeolusUX`), **dArkOSen** e à equipe do **PortMaster** pelos projetos incríveis para a comunidade.

## Licença

- Todos os scripts originais, documentação e assets próprios deste repositório estão sob a **[Licença MIT](LICENSE)**.
- Os módulos do Kernel Linux `5.10.160` (`.ko`), arquivos Device Tree (`.dts`/`.dtb`) e o binário `exfat-fuse` em `rootfs_overlay/` são regidos pela licença **GPL-2.0**.
- A biblioteca `libfuse2` (`libfuse.so.2.9.9`) é regida pela licença **LGPL-2.1**.
