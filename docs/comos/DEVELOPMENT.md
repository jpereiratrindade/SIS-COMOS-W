# SIS-COMOS — Plano e Registro de Desenvolvimento Integrado

**Documento:** COMOS-DEV-001  
**Branch:** `feature/operational-foundation`  
**Base validada:** commit `5242597e3e43574d78a5edc93ed18a57b5b53328` (`tag: v0.1.0-alpha.3-w-native`, `experiment/exp02-w-a`)  
**Lema:** Simples e leve. Sempre pronto. Sempre incompleto.

---

## 1. Baseline observada

- Repositório local: `/home/jpereiratrindade/dev/cpp/SIS-COMOS-W`
- Árvore de partida: limpa em `experiment/exp02-w-a`, sincronizada com `origin/experiment/exp02-w-a`.
- `main` preservado em `1bb68e7` (`v0.1.0-alpha.1-w2`); `experiment/exp01-w-a` em `bcaf16b` (`v0.1.0-alpha.2-wa`); `experiment/exp02-w-a` em `5242597` (`v0.1.0-alpha.3-w-native`).
- Base nativa QEMU preservada: Buildroot `2026.08.1`, Linux `6.18.7`, BusyBox `1.38.0`, Qt `6.11.2` Widgets/LinuxFB (CPU), Python 3 + backend `native_bridge.py`.
- Documentos históricos preservados intactos: `docs/comos/FOUNDATION.md`, `docs/comos/WORKPLAN-EXP01-C.md`, `docs/comos/workstation/EXP00-W.md`, `EXP01-W-A.md`, `EXP02-W-A.md`.
- Artefatos pré-existentes em `output/qemu-x86_64-comos-w/images/` preservados; `comos-w-data.ext4` não é sobrescrito.

---

## 2. Inventário de hardware observado (`sister-laptop`)

Coletado de forma somente leitura (`lspci -nnk`, `lsusb`, `lsblk`, `/sys/firmware/efi`, `/sys/class/dmi/id/`, `/sys/class/power_supply/`):

- **Equipamento:** Dell Inc. Inspiron 5537 (`sister-laptop`)
- **CPU / Memória:** Intel Haswell-ULT (`8086:0a04`), 4 cores, 15 GiB RAM.
- **GPU primária:** Intel Haswell-ULT Integrated Graphics (`8086:0a16`), driver `i915` (software livre, sem dependência de blobs proprietários para modeset básico).
- **GPU discreta:** AMD Sun XT Radeon HD 8670M (`1002:6660`, `amdgpu`/`radeon`) — **intencionalmente excluída** do kernel Live UEFI inicial para evitar firmware não-livre (`linux-firmware`) e complexidade desnecessária no bootstrap.
- **Armazenamento e USB:**
  - Intel 8 Series SATA AHCI (`8086:9c03`, `ahci`)
  - Intel 8 Series USB xHCI (`8086:9c31`, `xhci_pci`) e EHCI (`8086:9c26`, `ehci_pci`)
  - Disco interno `sda`: WD Blue SA510 1000GB (`931,5G`), `sda1` (1M), `sda2` (1G ext4), `sda3` (930,5G btrfs) — Fedora 45 em produção (**NÃO TOCAR**).
- **Entrada e dispositivos USB:**
  - Teclado/touchpad PS/2 (`i8042`/`atkbd`/`psmouse`)
  - Elan Microelectronics Touchscreen (`04f3:0034`, USB HID)
  - Leitor SD Realtek (`0bda:0129`), webcam (`064e:812e`), Bluetooth (`0cf3:0036`)
- **Rede (inventário apenas; offline nesta entrega Live UEFI v1):**
  - Ethernet: Realtek RTL810xE (`10ec:8136`, `r8169`)
  - Wi-Fi: Qualcomm Atheros QCA9565 / AR9565 (`168c:0036`, `ath9k`)
- **Descoberta crítica de boot UEFI:**
  - `/sys/firmware/efi` está **ausente** no boot atual do Fedora (`sda1` é partição BIOS boot de 1M). O `sister-laptop` está atualmente inicializando em modo **Legacy BIOS/CSM**.
  - Implicação operacional: o teste físico do pendrive Live UEFI neste laptop exigirá habilitar/selecionar boot UEFI no firmware Setup (sem alterar o disco do Fedora), somente após aprovação do operador e validação prévia em QEMU + OVMF.

---

## 3. Fundação compartilhável (`comos.foundation.v1`)

Implementada em `board/comos-common/`, consumida pelo perfil QEMU (`board/comos-w/`) e pelo perfil Live UEFI (`board/comos-w-live/`), pronta para reutilização pelo `COMOS-S`:

### 3.1 Contratos de armazenamento e estado (`comos.storage.state.v1`)
- Arquivo de estado gravado atomicamente (`fsync` + `mv` + `fsync` do diretório pai) em `/run/comos/storage.state`.
- Estados explícitos: `READY`, `VOLATILE` (somente live explícito quando sem `PARTUUID` configurado), `UNAVAILABLE` (com `CAUSE` explícita).
- Montagem persistente sempre com `rw,nosuid,nodev,noexec`.
- Sem formatação automática no boot: ausência de disco, colisão com disco raiz, `PARTUUID` ambíguo ou ausente, label/FS inválido ou marcador corrompido falham fechado sem escrever no volume.
- Layout v1: `/data` (`0:0`, `0755`), `/data/.comos-w-layout` (arquivo regular não-symlink, exatos 16 bytes `COMOS_W_DATA_V1\n`), `/data/workstation` (`1000:1000`, `0700`), `/data/identity` (`0:0`, `0755`).
- Migração: alterações futuras de layout exigem marcador versionado (`COMOS_W_DATA_V2`) e ferramenta offline explícita.

### 3.2 Contrato de identidade por nó (`comos.identity.state.v1`)
- Arquivo de estado em `/run/comos/identity.state`.
- Em armazenamento `READY`: gera/valida `/data/identity/node.id` (`0:0`, `0644`, 33 bytes = 32 hex minúsculos + `\n`, via `/proc/sys/kernel/random/uuid`). Nunca embutido na imagem rootfs compartilhada. Se corrompido, falha fechado sem sobrescrever.
- Em armazenamento `VOLATILE`: gera `NODE_ID` efêmero (`STATE=EPHEMERAL`, `SCOPE=ephemeral`).
- Em armazenamento `UNAVAILABLE`: `STATE=UNAVAILABLE`, `SCOPE=none`, `NODE_ID=none`.
- Compatível com `comos.node.snapshot.v1` (`node_id` de 32 caracteres hexadecimais minúsculos).

### 3.3 Isolamento de seat: VM offline vs hardware físico
- **Perfil QEMU (`comos-w-qemu`):** `COMOS_STORAGE_MODE=virtio-dedicated` (`/dev/vdb`), console serial `root` sem senha restrito à bancada offline (`-nic none`).
- **Perfil Live UEFI (`comos-w-live-uefi`):** `COMOS_STORAGE_MODE=partuuid-explicit` (`comos.data_partuuid=<UUID>` ou fallback explícito para `tmpfs` em sessão Live RO; nunca busca disco por label arbitrária). `BR2_TARGET_ENABLE_ROOT_LOGIN` desativado (sem root sem senha). Sessão gráfica `comosw` (UID 1000) recebe permissão temporária (`0:1000`, `0660`) restrita ao display ativo e aos dispositivos teclado/ponteiro/touch do seat, com revogação (`0:0`, `0600`) no encerramento via trap `EXIT`.

### 3.4 Integração Server (`COMOS-S`)
- **Status:** `BLOQUEADO` para testes integrados diretos nesta estação: o repositório `jpereiratrindade/SIS-COMOS` não está presente localmente nem acessível remotamente (404 reportado no handoff).
- **Preparação entregue:** `board/comos-common/` isola armazenamento, identidade, diagnóstico (`comos-status`) e validação de contratos (`tools/comos-contract-check.rs`) fora de `board/comos-w/`, preservando `comos.node.snapshot.v1`. Quando os fontes/commit do Server forem fornecidos, o Server poderá consumir `board/comos-common/install-foundation.sh` com seu próprio `profile.conf`.

---

## 4. Matriz de prioridades e evidências

Legenda estrita: `PASS`, `FAIL`, `SKIP`, `PENDENTE`, `BLOQUEADO`.

| Prioridade | Bloco | Escopo atual | Estado | Observação / Evidência |
|---|---|---|---|---|
| P0 | Fundação compartilhável (`board/comos-common/`) | Contratos `comos.foundation.v1`, `storage.state.v1`, `identity.state.v1`, validador Rust `comos-contract-check`, integração no perfil QEMU | PASS | 31 testes `make native-test` + 6 testes Rust `make test-rust` + 5 testes reais QEMU/KVM `make vm-verify` (persistência em 2 boots, UID 1000, 4 falhas fechadas) |
| P0 | Live UEFI (`comos_w_live_x86_64_defconfig`) — Config & Fontes | Defconfig `6.18.55` LTS, Kconfig expandido, fontes e hashes verificados (`make live-config`, `make live-source`) | PASS | Policy estática no `.config` expandido + download/SHA-256 verificados (`linux-6.18.55`, `grub-2.14`, `eudev-3.2.14`, `genimage-20`, `dosfstools-4.2`, `mtools-4.0.49`) |
| P0 | Live UEFI — Build `disk.img`, OVMF & Hardware | Compilação integral (`JOBS=4 make live-build`), boot OVMF (`make live-run`) e boot USB físico após ajuste UEFI no `sister-laptop` | PENDENTE | Depende de execução da compilação completa (~Qt6 + kernel `6.18.55` + GRUB2 EFI) e testes em OVMF/pendrive pelo operador |
| P0 | Identidade e comunicação (rede/SSH/firewall) | Rede desligada no bootstrap Live UEFI v1 | PENDENTE | Próximo incremento após boot Live UEFI |
| P0 | Instalação e recuperação | Instalador não destrutivo e backup/restauração | PENDENTE | Depende de validação Live UEFI |
| P0 | Atualização e manutenção | Artefatos assinados, rollback, compatibilidade de dados | PENDENTE | Após P0 instalação |
| P0/P1 | Sistema de pacotes e extensões (`COMOS-PKG`) | Store imutável, Ed25519/SHA-256, validador Rust `comos-pkg-verify`, gerações atômicas e rollback, `comos-cdk-core` como primeira extensão (`docs/comos/COMOS-PKG.md`) | PASS (host/offline) | Validado em `feature/native-development` (`pkg-manager-test.py`, `comos-pkg-verify`); integração em imagem Buildroot target pendente após build Live UEFI |
| P1 | Workstation cotidiana | Terminal, áudio, Wi-Fi (`ath9k`), energia/suspensão no hardware | PENDENTE | Pós-P0 |
| P1 | Execução computacional | Jobs UID/FS/namespaces/cgroups v2/timeout | PENDENTE | Pós-P0 |
| P1 | Server e Workstation integrados | Build/teste conjunto `COMOS-S` + `COMOS-W` | BLOQUEADO | Fontes Server (`jpereiratrindade/SIS-COMOS`) indisponíveis no ambiente atual |
| P2 | Computação distribuída | Identidade autenticada, falhas parciais, revogação | PENDENTE | Futuro |
| Pesquisa | Inteligência integrada | LLM local opcional sem autoridade implícita | PENDENTE | Futuro |

---

## 5. Evidências registradas neste ciclo

- **`make native-test`:** PASS — `workstation-test.py` (10), `text-workspace-test.py` (10), `foundation-storage-test.py` (4), `native-bridge-test.py` (7), `native-profile-test.py --profile live` (PASS), `native-profile-test.py --profile qemu` (PASS).
- **`make test-rust`:** PASS — `comos-observe` (2 testes + execução `/proc/uptime`), `comos-contract-check` (4 testes + validação de `examples/node-synthetic.json`).
- **`JOBS=4 make native-build` (QEMU incremental):** PASS (22s; sem recompilar Qt6/Linux; `comos-w-data.ext4` preservado):
  - `bzImage` SHA-256: `f73923ddc6386a5f66394671f96daa245189f14edaca3ca626de88d5bc4587b2`
  - `rootfs.ext4` SHA-256: `a6f20599ca45ae90ad143c6d37acbd0178421bbeca53fbb188abbc2f76516c0b`
- **`make vm-verify` (KVM QEMU real, discos temporários descartáveis):** PASS (5 testes em 27,207s):
  - `test_01_happy_path_persistence_and_uid1000_seat`: raiz `ro`, `/data` `ext4 rw,nosuid,nodev,noexec`, `storage.state` `READY` e `identity.state` `READY` validados pelo binário Rust `comos-contract-check`, `comos-w-ui` ativo como `comosw` (UID 1000), `comos-w --inspect /local/memory`, persistência de `notes.json` e `NODE_ID` idêntico após `sync; poweroff` e segundo boot, recusa de `{"op":"exec","command":"id"}`.
  - `test_02_absent_disk_fails_closed`: `STATE=UNAVAILABLE`, `CAUSE=absent-device`, `/data` desmontado, `comos-w-ui` ausente, console operacional.
  - `test_03_invalid_marker_fails_closed`: `STATE=UNAVAILABLE`, `CAUSE=marker-invalid`, `/data` desmontado sem reformatação.
  - `test_04_wrong_label_fails_closed`: `STATE=UNAVAILABLE`, `CAUSE=fs-or-label-mismatch`, `/data` desmontado.
  - `test_05_bad_workstation_perms_fails_closed`: `STATE=UNAVAILABLE`, `CAUSE=workstation-dir-invalid`, `/data` desmontado.
- **`make live-config`:** PASS — `.config` expandido em `output/live-uefi-x86_64-comos-w/.config` aprovado por `native-profile-test.py --profile live`.
- **`make live-source`:** PASS (3m44s) — tarballs baixados e verificados por SHA-256 (ex.: `linux-6.18.55.tar.xz` `f410638061a165c12f42ab871d2f3fcd525515359b5faeee80969cff84524df9`, `grub-2.14.tar.xz` `bc8d3c73535b8838d8c8e2654d73edc4e6ae8c8acdb45d5df5dc9a1547446d43`, `eudev-3.2.14.tar.gz` `8da4319102f24abbf7fff5ce9c416af848df163b29590e666d334cc1927f006f`, `genimage-20.tar.xz` `397545be2fa52d482c5fba9a11897c61324bfc559ea0efb700b9edba7a807b55`, `dosfstools-4.2.tar.gz` `64926eebf90092dca21b14259a5301b7b98e7b1943e8a201c7d726084809b527`, `mtools-4.0.49.tar.lz` `76dfea98d923dfc9806ce34bd1786aa9b5a39d70f56f26c0670a348c664f1d2a`).
- **Pendências explícitas:** compilação completa da imagem Live UEFI (`JOBS=4 make live-build`), validação em OVMF (`make live-run` / `./scripts/live-w-qemu.sh --control-disk`) e gravação/boot em pendrive físico após revisão de modo UEFI no firmware do `sister-laptop`.


