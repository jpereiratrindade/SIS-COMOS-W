# COMOS-W — Native Development Environment (`feature/native-development`)

**Base:** `e3a90bf` (`feature/operational-foundation`)  
**Worktree independente:** `/home/jpereiratrindade/dev/cpp/SIS-COMOS-W-dev`  
**Lema:** Simples e leve. Sempre pronto. Sempre incompleto.

---

## 1. Arquitetura e separação de autoridade

A estação de desenvolvimento preserva a interface centrada em texto (inspirada em Acme, Oberon, Plan 9 e Lisp Machines), mantendo o sistema-base protegido e separando observação, edição, autorização e execução:

- **Sistema-base protegido (`/`):** somente leitura (`ro`).
- **Estado pessoal (`/data`):** `ext4` montado com `rw,nosuid,nodev,noexec` (notas e estado de sessão não executáveis).
- **Área de desenvolvimento autorizada (`/opt/comos-dev` ou `COMOS_W_DEV_ROOT`):** montada explicitamente por `/usr/sbin/comos-devarea-mount` com `rw,nosuid,nodev` (executável sem `suid`/`dev`, sem `mkfs` automático e sem colisão com `/` ou `/data`), gravando `/run/comos/devarea.state` (`comos.devarea.state.v1`).
- **Separação texto vs execução:** o painel de notas e o editor nunca executam código ao selecionar ou salvar texto. `Ctrl+I` realiza apenas inspeção observacional (`/local/*`, `/dev/*`, `/nodes/*`). Execução ocorre apenas no **Terminal (PTY)** ou no **Run / Processes**, ambos bloqueados para UID 0 e restritos a `source == "explicit-user-action"`.

---

## 2. Componentes implementados

1. **Interface gráfica nativa (`native/main.cpp`, `native/pty_terminal.{h,cpp}`):**
   - **Namespace (`/local/*`, `/dev/*`, `/nodes/*`):** observação somente leitura de sistema, projetos, toolchains, runs ativos e slot `/dev/ai` (`disabled`, `authority: none`).
   - **Files:** navegação confinada a `dev_root` (diretórios, criação de projetos/arquivos/pastas, rejeição de traversal/symlinks externos).
   - **Editor:** abertura/edição/salvamento atômico com `fsync` e compare-before-replace por SHA-256 (`expected_sha256`), preservando trabalho em `dev_session.json` (`comos.dev.session.v1`) para recuperação ao reiniciar sem reexecução automática.
   - **Terminal (PTY):** PTY POSIX real (`posix_openpt`, `grantpt`, `unlockpt`, `setsid`, `TIOCSCTTY`), fechamento de FDs herdados antes do `exec`, `QSocketNotifier`, `Ctrl+C`/`Ctrl+D`/restart e guarda anti-root.
   - **Run / Processes & Job Plan:** execução não privilegiada em grupo de processos (`start_new_session=True`), captura limitada de saída, timeout e `Stop` (`SIGTERM` -> `SIGKILL`), além de geração de planos `comos.job.plan.v1` com digests SHA-256 para execução local ou futura delegação ao `COMOS-S`.

2. **Backend e protocolo (`workstation/dev_workspace.py`, `workstation/native_bridge.py`):**
   - Protocolo JSON delimitado por linha (`<= 1 MiB`), mantendo 100% de compatibilidade com `EXP02-W-A`.

3. **Fronteira de segurança em Rust (`tools/comos-dev-policy.rs`):**
   - `#![forbid(unsafe_code)]`, zero dependências externas; valida `comos.devarea.state.v1`, `comos.exec.request.v1` (rejeitando `source: "document-text"` ou `"llm-proposal"`), `comos.cdk.manifest.v1` e confinamento canônico de caminhos (`check-path`).

4. **COMOS Development Kit opcional (`package/comos-cdk/`, `tools/comos-cdk`, `configs/fragments/comos_cdk.fragment`):**
   - CLI `comos-cdk` (`status`, `init`, `plan`) compartilhável entre `COMOS-W` e `COMOS-S`.
   - Fragmento Buildroot opcional habilitando `git`, `make`, `cmake`, `gdb`, `strace`, `binutils`, `pkgconf`, `patch`, `diffutils` e `comos-cdk`.
   - **Limitação explícita do Buildroot 2026.08.1:** o Buildroot não disponibiliza `BR2_PACKAGE_GCC_TARGET`, `rustc` target ou `ninja` target (apenas variantes `host-*`); portanto, compiladores nativos no target (`gcc`/`g++`/`rustc`/`cargo`) deverão ser instalados como bundle relocável em `<dev_root>/toolchains/` na área executável dedicada, consumido automaticamente pelo `PATH` de `dev_workspace.py` e `comos-cdk`.

---

## 3. Evidências de verificação e limitações

- **Pendente após término do build Live UEFI:** reconstrução integral de imagem target com `comos-w-ui` atualizado e `comos_cdk.fragment` em Buildroot (este worktree manteve a árvore e build principal em `/home/jpereiratrindade/dev/cpp/SIS-COMOS-W` intocados).
- **Evidências executadas no worktree independente (`SIS-COMOS-W-dev`):** registradas na execução final de `make test-rust`, `make native-test` e `make host-ui-test`.

