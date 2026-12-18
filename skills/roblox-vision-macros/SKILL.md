---
name: roblox-vision-macros
description: Como criar, calibrar e publicar macros externos de visão computacional (Python + OpenCV) para QTEs de jogos Roblox no repositório ROBLOX-GENERAL-MACRO-GAMES-OPEN-SOURCE (Miku, Kokushibo, Nanami, ASTD). Use ao criar um macro novo, ao ajustar um macro que erra no jogo, ao ler os registros debug_* de um teste ou ao publicar no GitHub. Traz o fluxo que deu certo e os erros já cometidos, para não repetir.
---

# Macros de visão para Roblox: fluxo de trabalho e lições

## Contexto fixo
- **GitHub (público):** `Karpas69/ROBLOX-GENERAL-MACRO-GAMES-OPEN-SOURCE`.
- **Pastas:**

  | Pasta | Versão | Estado |
  | :--- | :--- | :--- |
  | `ABA/MIKU MACRO_ABA/` | v8.1 | publicado |
  | `ABA/KOKUSHIBO MACRO_ABA/` | v1.0 | publicado, 39 acertos em 39 |
  | `ASTD/` | v2.0 | publicado |
  | `STAND OUT/` | sem mudanças | publicado |
  | `ABA/NANAMI MACRO_ABA/` | v1.1 | beta, em teste |

- **Quem usa:** muitas vezes não programa. Explique simples, com os números reais dos testes.
- **Idioma do repositório:** código, comentários e textos do programa em inglês; README em inglês com resumo em PT-BR.
- **Bibliotecas:** só `opencv-python numpy mss pydirectinput keyboard`, nenhuma nova. Windows, Python 3.8+.
- **Cada macro é um arquivo único e independente.** Quem baixa leva só uma pasta.

## Fluxo que funcionou
1. **Plano curto antes de codar** (Plan Mode num macro novo).
   - Escrito para leigo: contexto, como funciona em palavras simples, o que muda para quem usa, etapas "quem faz o quê", riscos e verificação.
   - Pergunte ao usuário a mecânica do jogo quando ela não estiver clara. As respostas dele mudaram o projeto: luas azuis = acerto; só o primeiro clique conta.
2. **Entenda a mecânica com dados reais antes de escrever a lógica.**
   - **Fotos do usuário:** meça cores (HSV), tamanhos e posições com um script.
   - **Vídeo do Streamable:**
     1. `curl -sL -A "Mozilla/5.0" https://streamable.com/<id>` e extraia a URL `.mp4` da página.
     2. Baixe numa pasta separada, fora do repositório.
     3. Leia com `cv2.VideoCapture`.
   - **Economize tokens com imagens:**
     - use uma folha de contato 4x4 em vez de 16 imagens;
     - recorte só a região de interesse;
     - analise com números (perfis, contagens) sempre que der.
   - **Procure um sinal de acerto na tela:**
     - Kokushibo: as luas ficam azuis;
     - barra: a tela fica quase preta por ~5 quadros, com brilho ~8 contra ~180 normal.

     Com ele o macro conta acertos e erros sozinho e a calibração não depende do usuário contar.
3. **Escreva o programa reaproveitando a estrutura padrão** (seção abaixo).
4. **Teste offline numa pasta temporária, nunca dentro do repositório:**
   - telas sintéticas;
   - as fotos reais do usuário;
   - **replay** de registros e vídeos pelo `App` com relógio falso.
5. **Modo Observe no jogo.**
   - O programa não clica; registra tudo, inclusive os cliques do próprio usuário.
   - Ofereça ligar o programa pelo usuário, mas **nunca deixe duas instâncias rodando juntas**: isso polui os registros e já aconteceu.
6. **Calibre com os dados.**
   - Analise lote por lote e olhe as imagens dos casos estranhos.
   - Depois de mudar o código, **refaça o replay da sessão real** antes de pedir um novo teste.
7. **Modo Play no jogo.** O placar automático diz a taxa de acerto.
8. **Publique só com permissão explícita.** README em EN e PT-BR, commit e push (seção Git).

## Estrutura padrão (copie de `ABA/KOKUSHIBO MACRO_ABA/kokushibo_macro.py`)
- **Janela e foco:**
  - `WindowsTiming`: DPI-aware e `timeBeginPeriod(1)`.
  - `find_roblox_window` + `window_client_region`: qualquer monitor, janela ou tela cheia.
  - `foreground_is_roblox`: nunca o Roblox Studio.
  - `point_inside(region, cursor_position())`: o clique do mouse vai para onde o mouse está.
- **`PressScheduler`:**
  - roda numa thread própria e aperta no instante exato (`perf_counter` + espera ativa nos últimos 3 ms);
  - chama `check(info)` logo antes de clicar e cancela se o alvo sumiu (`MOON_STALE_S`/`BAR_STALE_S`). Isso evita, por exemplo, soltar o Blood Demon Art sem querer;
  - segura o botão ~35 ms.
- **`SessionLogger`:**
  - CSV por evento (`flush()` por linha, para não perder dados se a janela fechar);
  - imagens de diagnóstico com limite por sessão;
  - `*_summary.txt`;
  - rotação: guarda só as 10 últimas sessões;
  - a pasta de imagens só é criada quando a primeira imagem é salva.
- **`ButtonWatcher`/`RightButtonWatcher`:** lê `GetAsyncKeyState` a cada 2 ms para registrar os cliques do usuário no modo Observe, sem biblioteca nova.
- **Menu e atalhos:**
  - modo (Play/Observe) e faixa de ping (`0-50 … 250-300`, salva em `*_config.json`);
  - F6/F7 trocam a faixa, F8 pausa, F9 sai e mostra o resumo;
  - opções `--mode --ping --seconds`.
- **Adiantamento pelo ping:** `PING_FACTOR (1.0) × meio da faixa + 15 ms`. Validado na Miku e no Kokushibo.
  - Se o "momento perfeito" vier depois de um evento visual, use `PERFECT_DELAY = meio dos acertos do usuário + adiantamento da faixa dele` (Kokushibo: 310 ms).
- **Arquivos ao lado do programa:**
  - `INICIAR_<NOME>.bat` com fim de linha CRLF; se `python` falhar com 9009, tenta `py -3`; termina com `pause`;
  - `.gitignore` com `debug_*/`, `*_config.json` e `__pycache__/`.

## Regras de detecção aprendidas
- **Tudo em proporção.** Tamanhos relativos à altura da janela, e as partes de um objeto relativas ao próprio objeto.
  - A barra v1.0 falhou com barras pequenas (longe do alvo, golpe 2) porque usava distâncias fixas em pixels.
  - Medidas da barra:

    | Parte | Quanto sai para cada lado | Observação |
    | :--- | :--- | :--- |
    | Risquinhos | ~0,033 L | um a cada ~0,10 L |
    | Linha preta | ~0,09 L | |
    | Marca vermelha | ~0,037 L | |
    | A própria barra | ~0,01 L | |
- **Meça olhando o perfil transversal.** O borrão e a compressão do vídeo fazem a largura parecer maior. Na barra eu medi 0,045 L, mas o real era 0,033 L.
- **Branco sobre o chão claro do mapa (~205):** o limiar absoluto 220 falha quando o objeto está longe e borrado.
  - Use top-hat (linha fina clara em relação ao entorno), saturação baixa e brilho ≥ 170.
  - Painéis brancos grandes ficam de fora sozinhos.
- **Contra falsos positivos, combine forma, quantidade, área e contexto:**
  - Luas: caixa preenchida de 12% a 45%, pelo menos 8 luas, área ≥ 2,5% de H².
  - Barra: risquinhos com espaçamento regular e quase nada de vermelho em volta.
- **Falsos positivos já vistos:**
  - efeitos dos cortes do Kokushibo (3 a 8 luas amarelas pequenas);
  - bonecos amarelos (blocos cheios);
  - "PRESS G" (letras brancas sobre vermelho, parece barra com risquinhos);
  - números de dano vermelhos;
  - textos brancos da interface;
  - linhas do chão.
- **Siga o alvo no tempo (tracker).** Um alvo falso "ativo" bloqueia o verdadeiro: descarte o que não se move ou não tem a parte que se move.
- **Animação não linear:** a linha preta da barra vem rápida e freia perto da marca vermelha. Prever com a velocidade errava de 4 a 9 quadros. Use "clicar quando faltar X", com X medido nos acertos reais mais o adiantamento do ping convertido pela velocidade lenta final.
- **Só o primeiro clique conta** (Kokushibo): um clique cedo arruína a onda. Nunca clique cedo "por garantia"; dê um clique por onda.
- **Ondas seguidas:** a 3ª Forma traz uma segunda onda ~0,5 s depois.
  - Ela pode aparecer com o azul da primeira ainda na tela. O azul residual não é acerto da onda nova: acerto é o amarelo **desta** onda virar azul.
  - Ela pode aparecer por cima da primeira: a contagem salta 10 ou mais.
- **Cliques do usuário no Observe:** cada clique vale para um alvo só, e o primeiro clique do alvo é o que conta. Sem isso, o resumo mente (contei 457 ms como acerto quando o acerto era de outra onda).
- **Estatísticas por lado ou posição:** use o máximo da onda, não a primeira olhada (a onda aparece primeiro de um lado).

## Testes e verificação
- **Carregar o módulo nos testes:** `sys.dont_write_bytecode = True` e `sys.modules[nome] = módulo` antes de `exec_module` (por causa das dataclasses).
- **Sintaxe:** confira com `python -I -c "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8').read())" arquivo.py`. **Nunca** use `py_compile` no repositório: ele cria `__pycache__` lá, e isso aconteceu 2 vezes.
- **Replay** é o teste mais valioso: passe o CSV do Observe ou o vídeo pelo `App` com relógio falso e um scheduler falso que chama `_on_click_event("pressed", …)` na hora. Compare com o sinal de acerto real.
  - Modelos prontos em `exemplos/`:
    - `replay_log_kokushibo.py <macro.py> <observe.csv>`;
    - `replay_video_barra.py <macro.py> <video.mp4> <escala>`.
- **Simular alvo pequeno:** encolha o quadro e cole numa tela do tamanho original (escalas 0,5 e 0,35).
- **Velocidade de captura (PC de teste, 1080p):** `mss` leva ~5,5 ms fixos por captura + ~8,5 ms por megapixel, ~22 ms na tela 1080p. Diminuir a área quase não ajuda.
- **Smoke test:** copie o `.py` para uma pasta temporária e rode com `--seconds 3`. Com o Roblox fora de foco, nada é clicado.
- **Caminho de input:** se o usuário não vai testar antes do push, use o caminho já provado no jogo.
  - ASTD: `SendInput` absoluto, depois +1 px absoluto, depois clique, como na v1.
  - Para qualquer monitor: `MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK`, com coordenada `((x - left) * 65536) // largura + 1`.
- **Mouse ou teclado de verdade em teste:** avise o usuário, não clique e devolva o cursor para onde estava.

## Erros que cometi (não repetir)
1. **ASTD v2:** troquei o clique comprovado por `SetCursorPos` + movimento relativo sem testar no jogo. Só percebi na revisão antes do push. Revise o caminho de input antes de publicar algo não testado.
2. **`py_compile` dentro do repositório** criou `__pycache__` duas vezes.
3. **Kokushibo v1:**
   - `MIN_MOONS = 3` deixou os efeitos virarem "ondas";
   - a primeira versão do resumo creditava o primeiro clique da onda, não o que a deixou azul;
   - o azul residual contou como acerto da 2ª onda;
   - um efeito com exatamente 8 luas passou, e foi preciso criar a regra de área.
4. **Barra v1.0:**
   - distâncias fixas em pixels;
   - medida errada dos risquinhos;
   - pulei o modo Observe para economizar e não salvei imagens, então não deu para diagnosticar as falhas do primeiro teste;
   - não detectava o sinal de acerto;
   - barras falsas ("PRESS G") bloqueavam a real;
   - gatilho de clique estrito demais (0,015 da barra; os acertos do usuário eram de 0,015 a 0,03);
   - previsão linear numa animação que freia.
5. **Regras rígidas demais** (v1.1, primeira versão): recusaram a barra real. Valide toda regra nova no replay antes de confiar nela.
6. **Pedir teste ao usuário antes de esgotar os dados que eu já tinha.** Rode o replay primeiro.
7. **Esquecer de salvar imagens de diagnóstico.** Todo macro novo salva recortes do momento da decisão e dos alvos recusados, com o motivo.

## Git e publicação
- **Permissão:** commit e push no repositório de macros só com permissão explícita do usuário.
- **Atribuição:** no repositório de macros, termine a mensagem com `Co-Authored-By: Claude ... <noreply@anthropic.com>`.
- **Stage com arquivos nomeados.** Antes do commit, confira `git status --short --ignored`: logs e config devem aparecer como ignorados (`!!`).
- **README:**
  - seção EN: How It Works, How to Run, Hotkeys, Tested in game;
  - item no resumo PT-BR;
  - árvore de pastas, tabela e linha de créditos (Gemini; o que foi feito com o Claude);
  - o README tem fim de linha CRLF: mantenha.
- **Line endings:** `.py` em LF; `.bat` e `.gitignore` em CRLF.

## Como o Nanami macro (barra de timing, v1.1 beta) detecta
1. Marca vermelha pequena com branco colado nela.
2. Direção da linha clara pelos ângulos dos pixels claros em volta (janela de 0,06 H).
3. Uma faixa endireitada ao longo da barra (`warpAffine`), com máscara "branco ou linha fina clara" (top-hat).
4. Confere risquinhos regulares (~0,10 L) e pouco vermelho em volta.
5. Procura a linha preta e clica faltando `0,02 + 0,12 × adiantamento` da barra (0,025 no ping 0-50).

Leva ~12-23 ms por olhada. Num vídeo de teste (720p), os 8 acertos reais receberam o clique de 2 a 7 quadros antes da tela preta. Barras menores que ~100 px ainda podem falhar. Para testar: leia `debug_bar/play_*_summary.txt` (placar e motivos de recusa) e as fotos `refused_*.jpg` e `bar###_click.jpg`.

## Comunicação com o usuário
- **PT-BR simples,** com o porquê em números reais ("39 de 39", "falta 2% da barra").
- **Aprovação:** pergunte antes de ações externas ou irreversíveis (push, desligar o PC, apagar arquivos), em parágrafo próprio no fim da mensagem.
- **Limite de uso:** sugira um esforço menor no `/model`, reaproveitamento de código e menos imagens. Lembre que os arquivos ficam no PC e nada se perde.
- **Interrupção sem querer:** quando ele disser "continua", siga de onde parou sem refazer.
