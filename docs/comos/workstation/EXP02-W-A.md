# EXP02-W-A — Native Workstation Foundation

Versão: 0.1.0-alpha.3-w-native. Base: EXP01-W-A publicado em
`experiment/exp02-w-a` (mesmo conteúdo da tag v0.1.0-alpha.2-wa).

**Simples e leve. Sempre pronto. Sempre incompleto.**

## Objeto

Boot independente do Linux COMOS-W em QEMU, sem Fedora no guest, preservando
as interações experimentais já comprovadas. Qt Widgets/LinuxFB (renderização
por CPU), sem X11, compositor Wayland, Qt Quick, contêiner ou serviço de rede.
O Buildroot 2026.08.1 desativa Tk no Python alvo; por isso reutilizamos a lógica
Python via pipe JSON limitado e uma interface C++/Qt. C++17 é o mínimo de
compatibilidade deste bootstrap, não abandono da investigação C++26/Rust.
Recuperação conceitual dos perfis gráficos ELO-OS e raiz RO/data do EXP00 COMOS.
Não se aplica nenhum patch nativo antigo em reserva. Não altera o Server.

## Construção no laptop Fedora

Requisitos: dependências usuais do Buildroot (gcc/g++, make, git, patch, diffutils,
perl com módulos de host, python3, rsync, cpio, tar, unzip, wget, file, bc,
findutils, gawk, sed, flex, bison, ncurses-devel, openssl-devel, elfutils-libelf-devel),
e2fsprogs e QEMU x86 com backend GTK. Use o ambiente autorizado existente;
não desative proxy nem reinstale o Fedora. O pacote Fedora `qemu-system-x86`
normalmente fornece a VM; confirme `qemu-system-x86_64 -display help`.

```sh
cd ~/dev/cpp/SIS-COMOS-W
make native-test
# Opcional: export BUILDROOT_DIR=/caminho/para/buildroot-2026.08.1
# Opcional: export BR2_DL_DIR=/caminho/para/cache-de-fontes-existente
make native-config
make native-source
JOBS=4 make native-build
make native-data
make native-run
```

`OUTPUT_DIR` pode apontar a um diretório de build dedicado. Sem `BR2_DL_DIR`,
o Buildroot utiliza seu cache habitual. `native-source` permite verificar a
obtenção de fontes antes da compilação; pode falhar sob restrição de rede.
O script não muda o kernel/bootloader do host. A imagem root é aberta em
snapshot, o disco de dados é um arquivo regular separado de 512 MiB com
marcador COMOS_W_DATA_V1. A criação recusa sobrescrever um disco existente.

## Aceitação no guest

A VM offline deve apresentar o console serial em paralelo ao framebuffer.
No console `root` (somente neste ensaio sem NIC):

```sh
cat /etc/os-release
cat /proc/mounts
comos-w --inspect /local/memory
ls -l /dev/fb0 /dev/dri /dev/input
id comosw
ps
```

O boot deve montar /dev/vda RO, /dev/vdb RW,nosuid,nodev,noexec e executar a
GUI com UID 1000, não root. Se a interface não abrir, o console deve permanecer
operacional; `comos-w-start` permite uma tentativa explícita após diagnóstico.
A autorização aos dispositivos de entrada e display é exclusiva do seat
virtual, não uma política multiusuário para hardware físico. Não há passthrough.

Selecionar `/local/memory` na lista, inserir e selecionar `/local/cpu` nas notas,
Ctrl+I para observar; selecionar `local | sh` deve ser recusado. Importar
`/usr/share/comos-w/node-synthetic.json` deve indicar observação não autenticada
e disponibilidade desconhecida. Ctrl+S salva; fechar e reabrir o seat deve
recuperar notas. Fazer shutdown com `sync; poweroff` no console convidado e
repetir o boot para verificar persistência. Em caso de erro, coletar logs e não
apagar o disco de dados. O script não automatiza desligamento nem instalação.

## Limites e gates

- Perfil/bridge testados estaticamente e em host; compilação Qt/Buildroot,
  boot, acesso não-root aos dispositivos e persistência em VM são gates reais.
- O framebuffer direto é um ensaio de uma sessão; não constitui proteção
  entre múltiplos clientes gráficos. O console root é deliberado apenas na VM.
- Sem UEFI físico, Live USB, instalador, Wi-Fi, suspensão ou áudio validado.
- Sem LLM, computação distribuída, FUSE/9P ou execução de jobs; manter como
  agenda posterior, não falsificar funcionalidades com mocks.
- A versão 6.18.7 replica a fundação histórica; não é uma afirmação de que
  esteja atualizada em segurança. Revisar manutenção antes de uso conectado.
- A GUI nativa preserva seleção/observação, importação e notas; o comando
  explícito, zoom e demais detalhes do protótipo Tk ainda não foram portados.
  O CLI Unix permanece disponível. Sem execução automática de texto.
- Próximo gate: boot e teste do seat em VM. Depois, mídia Live UEFI isolada,
  preservando o Fedora e todos os discos físicos do laptop.
