# EXP01-W-A — Text as Interface

Versão candidata: 0.1.0-alpha.2-wa. Base: 1bb68e736ac13939c091de67f931b77946b4c984,
tag v0.1.0-alpha.1-w2 (validação no sister-laptop em Fedora 45).

Objetivo: recuperar virtudes Acme/Oberon/Plan 9 sobre Linux, sem transformar a
estação em thin client dependente. O texto pode nomear um recurso; a ação de
inspecioná-lo exige seleção e solicitação explícita. Um texto nunca autoriza
execução. O caminho é um identificador lógico, não uma montagem FUSE nem um
acesso arbitrário ao filesystem. /nodes contém observações importadas, não
prova disponibilidade, identidade ou autorização. O servidor é dispensável.

## Recorte

- GUI Tk com recursos hierárquicos, nomes de nós legíveis e identificação curta
  para exibição; o caminho de inspeção preserva o identificador integral.
- Recursos locais: CPU, memória, capacidade do filesystem de home e quantidade
  de PIDs visíveis no procfs. Escopo local, sem prometer métricas host-wide.
- Duas notas editáveis, salvamento explícito, restauração e recusa de sobrescrita
  de estado inválido ou modificado por outra instância cooperante. O diretório
  de estado e seus ancestrais devem estar sob controle do usuário. Não é uma
  fronteira contra um processo malicioso com o mesmo UID. Sem criptografia.
- Rust opcional: primeira sonda local de uptime, biblioteca padrão, sem unsafe.
  Não pertence ao caminho obrigatório de inicialização ou da GUI.
- CLI anterior preservada; --inspect PATH acrescenta saída JSON estruturada.

## Gates

1. `make test`: regressões anteriores e testes do novo recorte.
2. `make smoke-gui`: seleção de caminho, recusa de texto executável, persistência
   em diretório temporário e zoom. Teste de GUI não equivale a uso físico.
3. `make test-rust`: opcional, compilar e verificar a sonda com rustc local.
4. No laptop: abrir GUI com snapshot sintético, observar memória, escrever duas
   notas, salvar e reabrir; verificar Ctrl+C sem traceback.
5. Só integrar após registrar evidências; manter tag anterior recuperável.

Futuro: FUSE/9P e sockets comparados por medidas; namespace cognitivo; Rust
para validação de contratos; LLM local; GUI nativa Linux. Nenhuma dessas
capacidades é declarada operacional aqui. Não há rede, root, daemon ou mudança
no kernel. A interface Tk continua experimental, não tecnologia definitiva.

Simples e leve. Sempre pronto. Sempre incompleto.
