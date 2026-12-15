# SIS-COMOS-W — EXP00-W2 / v0.1.0-alpha.1-w2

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
O texto das notas não executa comandos e não é salvo ao sair. Somente a entrada
explícita aceita as operações acima. Ajuste do tamanho do texto pelos botões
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

Próximos ensaios: interface textual inspirada em Acme/Oberon (seleção e comandos
explícitos); comparação de arquivos/sockets/FUSE/9P; fronteira de confiança em
Rust; namespace cognitivo; LLM local opcional. Preservar autonomia offline,
compatibilidade Linux e a separação entre observação e autoridade. Medir antes
de escolher tecnologia definitiva de GUI. Boot gráfico próprio é futuro.
