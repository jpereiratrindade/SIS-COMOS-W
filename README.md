# SIS-COMOS-W — EXP01-W-A / v0.1.0-alpha.2-wa

**Simples e leve. Sempre pronto. Sempre incompleto.**

Bancada independente da Workstation sobre Linux existente. Não é uma nova
imagem de OS nem um fork do kernel. O Server não é necessário para desenvolver,
testar ou executar esta experiência. Sem Buildroot, root, contêiner, GPU, rede,
serviço permanente ou dependência Cargo/PyPI. Python 3 + Tk (GUI opcional).

## Iniciar no Fedora

```sh
python3 --version
python3 -B tests/comos/workstation-test.py
./scripts/comos-w --cli
python3 -c 'import tkinter; print(tkinter.TkVersion)'
./scripts/comos-w
```

Em Fedora tradicional, se Tk estiver ausente, `sudo dnf install python3-tkinter`.
Não é necessário instalar Tk para a CLI. Em sistema imutável, prefira o ambiente
de desenvolvimento já autorizado ou a CLI; não force alterações/reboot.
`make test`, `make cli`, `make gui` são atalhos opcionais.

## Explorar sem servidor

`./scripts/comos-w --snapshot examples/node-synthetic.json` abre a GUI com
uma observação **sintética**, não um servidor real. Sem GUI, acrescente `--cli`.
A observação nunca prova identidade, disponibilidade ou autorização. Os campos
são compatíveis com comos-node snapshot v1 do COMOS-S EXP01-C1-S.

Comandos disponíveis: `help`, `list`, `local`, `show NODE_ID`, `forget NODE_ID`.
O texto das notas não executa comandos. Salve explicitamente com Save notes ou
Ctrl+S; a próxima sessão recupera as notas locais. A entrada explícita aceita
as operações acima e `inspect PATH`. Ajuste do tamanho do texto pelos botões
Text +/- ou Ctrl+= / Ctrl+-. A GUI utiliza rolagem e tamanho inicial limitado
pela tela. Não há shell executor, LLM, FUSE ou conexão remota nesta etapa.

## Continuidade

Extração do patch COMOS-W EXP00-W anterior para uma árvore Git autônoma de
experimentos. Os caminhos `workstation/`, `tests/comos/` e `docs/comos/` foram
preservados para posterior integração à Foundation. Não aplicar este patch
completo sobre uma árvore que já contém esses arquivos. A ancestralidade Git do
ELO-OS permanece na linha principal SIS-COMOS; esta extração não a reproduz.
Veja `docs/comos/workstation/EXP00-W.md` (histórico), `FOUNDATION.md` e
`WORKPLAN-EXP01-C.md` (constituição e plano comum). O Server mantém sua linha
própria. Referência documental COMOS-DOC-ARCH-001 v1.0.0.

Próximos ensaios: ampliar a interface textual inspirada em Acme/Oberon; comparação de arquivos/sockets/FUSE/9P; fronteira de confiança em
Rust; namespace cognitivo; LLM local opcional. Preservar autonomia offline,
compatibilidade Linux e a separação entre observação e autoridade. Medir antes
de escolher tecnologia definitiva de GUI. Boot gráfico próprio é futuro.

## EXP01-W-A — Text as Interface

`make test` preserva os testes EXP00 e acrescenta os testes de namespace e notas.
`./scripts/comos-w --inspect /local/memory` observa um recurso local por caminho.
`./scripts/comos-w --snapshot examples/node-synthetic.json` permite testar nós.
Na GUI, dê duplo clique em um recurso ou escreva `/local/cpu` em Research,
selecione exatamente o caminho e pressione Ctrl+I ou Inspect selected text.
A seleção apenas inspeciona caminhos conhecidos: não interpreta shell nem texto.
As duas abas Research e Hypotheses são salvas em `notes.json` no diretório
`${XDG_STATE_HOME:-$HOME/.local/state}/sis-comos-w` (XDG deve ser absoluto).
Use `--state-dir /caminho/privado` para um espaço alternativo. Notas são texto
local não criptografado, com limites, permissões privadas, gravação atômica e
recusa de sobrescrita concorrente. Não há persistência de snapshots remotos,
layout, ou histórico de comandos. Não guarde segredos nas notas.

Rust opcional (sem Cargo): `make test-rust` compila e testa uma sonda de uptime.
Exige `rustc` disponível; não é usado pela GUI e não é necessário para os testes
Python. A sonda lê somente `/proc/uptime`, sem aceitar caminhos ou privilégios.
`make smoke-gui` usa Xvfb e notas temporárias, sem alterar o estado pessoal.
Ver `docs/comos/workstation/EXP01-W-A.md` para critérios e limitações.

## EXP02-W-A — Native Workstation Foundation

Novo perfil Buildroot isolado, exclusivamente QEMU nesta etapa. A GUI mantém a
interação textual, agora com Qt Widgets/C++ diretamente em LinuxFB; o backend
Python existente é reutilizado por pipes locais. O protótipo Tk no Fedora
continua disponível como referência. Ver `docs/comos/workstation/EXP02-W-A.md`.

```sh
make native-test
make native-config
make native-source
JOBS=4 make native-build
make native-data
make native-run
```

O console serial root sem senha existe exclusivamente na VM offline, nunca
como política para instalação física. A interface gráfica usa UID 1000.
Não há instalação física, rede, desktop de terceiros nem execução remota.
