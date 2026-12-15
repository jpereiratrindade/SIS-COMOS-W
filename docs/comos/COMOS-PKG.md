# COMOS-PKG — Arquitetura de Pacotes e Extensões do SIS-COMOS

**Componente:** `COMOS-PKG` (compartilhado entre `COMOS-S` e `COMOS-W`)  
**Lema:** Simples e leve. Sempre pronto. Sempre incompleto.

---

## 1. Avaliação de mecanismos maduros

Antes de definir o `COMOS-PKG`, foram avaliadas alternativas existentes frente às restrições do SIS-COMOS:

- **Buildroot (mantido para a fundação do sistema-base):** excelente para gerar o kernel, libc e imagem raiz `ro` auditável e reproduzível; inadequado como gerenciador de extensões pós-instalação no target (não possui gerenciamento transacional de pacotes em execução e não oferece `gcc`/`rustc`/`ninja` no target na versão `2026.08.1`).
- **APK (Alpine):** modelo simples de arquivo compacto, verificável e rápido. Inspiração direta na leveza e foco sem daemon permanente.
- **FreeBSD (`pkg` / base-vs-ports):** separação clara entre sistema-base e pacotes/extensões adicionais.
- **Nix (gerações imutáveis):** store imutável por conteúdo (`store/<nome>-<versao>-<sha12>/`) e diretório de geração (`generations/<N>/`) trocado atomicamente pelo symlink `current`. Evita-se o daemon permanente e a linguagem Nix neste estágio.
- **`opkg` / `dpkg` / `rpm`:** não adotados como núcleo porque incentivam mutação direta da raiz (`/usr`, `/etc`), dependem de scripts `preinst`/`postinst` executados como `root` e dificultam rollback atômico sem snapshots de filesystem.
- **Criptografia madura reutilizada:** assinaturas **Ed25519** via `openssl pkeyutl -rawin` (OpenSSL já maduro e disponível no host/Buildroot) e integridade **SHA-256** — nenhuma criptografia própria.

---

## 2. Separação em três camadas

| Camada | Localização | Política de escrita/execução | Atualização / Ciclo |
|---|---|---|---|
| **1. Sistema-base** | `/` (`rootfs`) | Somente leitura (`ro`) | Imagem versionada Buildroot (futuro A/B assinado) |
| **2. Extensões e SDK (`COMOS-PKG`)** | `/opt/comos-pkg` (ou `COMOS_PKG_ROOT`) | Store imutável + gerações atômicas (`nosuid,nodev`) | `comos-pkg install / activate / deactivate / rollback` |
| **3. Dados e Projetos** | `/data` (`noexec`) e `/opt/comos-dev` (`nosuid,nodev`) | Estado pessoal separado; projetos de usuário | Git, Makefiles, `Cargo.toml`, `pyproject.toml` locais |

A instalação de compiladores, ferramentas, aplicações ou kernels SIS **não exige** reconstruir a imagem-base nem tornar `/` gravável.

---

## 3. Contratos, verificação e fronteira Rust

1. **Formato de pacote (`.comos-pkg.tar`):** arquivo tar contendo estritamente três membros regulares:
   - `manifest.json` (`comos.pkg.manifest.v1`)
   - `manifest.sig` (assinatura Ed25519 sobre `manifest.json`)
   - `payload.tar.gz` (árvore regular limpa: sem symlinks, hardlinks, dispositivos, `setuid`/`setgid` ou `..`)
2. **Sem scripts privilegiados:** o manifesto possui conjunto fechado de 12 campos; `postinst`, `preinst` ou qualquer campo extra são explicitamente recusados.
3. **Compatibilidade de ABI/arquitetura/perfil:** `manifest.json` declara `abi` (`comos-abi-1`), `arch` (`x86_64` ou `noarch`) e `role` (`shared`, `workstation` ou `server`).
4. **Fronteira em Rust (`tools/comos-pkg-verify.rs`):** `#![forbid(unsafe_code)]`, zero dependências externas; valida sintaxe JSON estrita (sem chaves duplicadas), campos obrigatórios/proibidos, caminhos de `exports` (`bin/`, `lib/`, `share/`, `include/`) e arquivos `generation.json` (`comos.pkg.generation.v1`).
5. **Operação offline e repositórios locais:** `comos-pkg repo-index <dir>` valida todos os pacotes locais assinados e gera `index.json` (`comos.pkg.index.v1`) consumível sem rede.
6. **Namespace textual da Workstation:** `native_bridge.py` expõe `/pkg`, `/pkg/installed` e `/pkg/generations` como observação somente leitura.

---

## 4. Primeiro conjunto funcional: COMOS Development Kit (`comos-cdk-core`)

`scripts/comos-pkg-build-cdk.sh` constrói e assina o pacote `comos-cdk-core` (`role: shared`, `category: cdk`), exportando `bin/comos-cdk-ext` e demonstrando instalação verificada, atualização entre versões, desativação e rollback atômico entre gerações sem reiniciar ou tocar na raiz `ro`.

