# COMOS-EXP01-C — retomada da fundação

2026-12-14. Plano de trabalho, não declaração de implantação.

## Estado preservado

- EXP00-A: Linux 6.18.7, Buildroot 2026.08.1, raiz RO, dados EXT4 RW,
  comos-core, mount/UTS/PID namespaces demonstrados em VM isolada.
- EXP00-B: mesma imagem em hosts AMD e Intel (169), retomada 10+40 versus
  50 iterações contínuas; cmp exit 0 e SHA-256 dos checkpoints finais:
  `80914da8a89e39232fb16de7c406fd35839d574f06ef92c4e121dd55d721bed6`.
  Medições em repouso reportadas: 19 MiB e 17 MiB usados respectivamente.
  Não generalizar para modelos reais, aceleradores ou execução hostil.
- EXP01-A alpha.2 / EXP01-B alpha.3 / combinado AB: em reserva; testes de
  scripts e políticas não equivalem a build integral, boot ou instalação.
- O 169 ainda roda Fedora 42; a operação COMOS observada foi virtual.
  Não apagar discos físicos, não assumir identidade de /dev/sda ou /dev/sdb.

## Retomada Git sem destruição

Preservar a árvore atual, incluindo alterações locais, arquivos não rastreados,
output, caches e logs. Inspecionar `git status --short --branch`, `git log -5
--oneline` e `git worktree list`. Não usar reset --hard, clean -fd ou reversão
indiscriminada. Criar worktree irmã no commit ELO original
`f5f27210eea6cfd51ac29345cb9beb49fc4bd83e` e aplicar somente o EXP00-A e
este patch documental. Se houver alterações locais úteis após o EXP00,
revisá-las separadamente antes de portá-las. Reutilizar cache de fontes e
Buildroot em leitura/construção serial; output novo e independente.

## Gates em ordem de integração

| Gate | Entrega mínima | Aceitação | Estado inicial |
|---|---|---|---|
| C0 | Constituição e trilha limpa | base EXP00 preservada, documentação e revisão | proposta |
| C1 | Base operacional e identidade | boot repetido, estado persistente identificado sem ambiguidade, usuários locais, falha fechada | pendente |
| C2 | Rede e operação | SSH por chave, root remoto negado, firewall, gestão de IP autorizada, reinício e reconexão | pendente |
| C3 | Execução e limites | job sem root, escopo FS, no_new_privs, namespaces e cgroups v2 verificados, timeout e coleta de filhos | pendente |
| C4 | Integridade e manutenção | fontes fixadas e atualizáveis, SBOM, assinatura de release, update/recovery e restore ensaiados | pendente |
| C5 | Boot nativo e instalador | UEFI em VM descartável, depois USB físico não destrutivo, identificação por serial, cancelamento sem escrita, confirmação explícita e recuperação | pendente |
| C6 | Servidor 169 | backup restaurável, console local, instalação exclusiva em disco escolhido, reboot, acesso remoto e segunda unidade preservada | pendente |
| C7 | SDK e computação | compilar/rodar kernel SIS em área autorizada; inventário, métricas e reprodução | pendente |

C1-C4 podem avançar em pequenos commits, em paralelo quando independentes.
Nenhuma etapa exige GPU física, integração SIS-IDENTITY ou serviço web.
O perfil virtual permanece disponível em toda a evolução; nunca expor o seu
login root sem senha. Para C5, um perfil de mídia independente pode surgir
antes da conclusão de C4, mas gravação definitiva no 169 exige C1-C6.
Não exigir um A/B automatizado perfeito para começar a desenvolver; antes da
instalação exclusiva, demonstrar uma estratégia funcional de atualização e
recuperação, inclusive falha durante escrita e restauração de dados.

## Primeiro ensaio Rust (opcional, após C0)

`COMOS-EXP01-C1-R`: validador local de um manifesto de execução, sem root,
sem escrita em dispositivos, sem rede e sem dependências externas de início.
Entrada com limite de tamanho, gramática explícita, campos obrigatórios e
rejeição de desconhecidos/duplicados. Resultado estruturado com erros, sem
executar comandos. Testes de entrada truncada, campos inválidos, limites,
valores fora de faixa e versão não suportada. Medir binário, RAM e build.
A aprovação do manifesto não concede autorização de execução: o futuro runtime
precisa aplicar o contrato e verificar a identidade de quem solicitou.
Não incluir Rust na imagem-base até qualificar build offline e toolchain.

## Critérios transversais de release

- Um incremento só é aceito com evidência real e mecanismo de retorno.
- Orçamento de tamanho/RAM/serviços medido a cada versão; sem números rígidos
  arbitrários. Diferenças justificadas, não metas de desempenho inventadas.
- Ensaio de interrupção, disco cheio, identidade de disco errada, entradas
  inválidas, falha de configuração e indisponibilidade de rede conforme escopo.
- Separar credenciais de compilação e equipamento; não embutir senhas comuns.
- Sem alteração de disco físico ou rede institucional sem identificação,
  autorização e procedimento de recuperação. Sem contêineres na arquitetura.
- Manter o Linux em ramo suportado e com correções aplicáveis, verificar antes
  de promover imagem de operação. Não afirmar segurança absoluta.
