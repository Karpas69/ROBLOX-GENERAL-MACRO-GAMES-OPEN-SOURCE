---
name: hub-architecture-based-on-source
description: Arquitetura e jeito de escrever de um grande "script hub" Lua do Roblox (estudo do código do Aztup Hub), traduzidos para projetos próprios e legítimos (jogo, plugin do Studio, ferramenta). Use ao organizar um projeto Lua/Luau em módulos com build, ao escrever uma biblioteca de UI declarativa (abas, seções, toggles, sliders, teclas de atalho, cores, listas) com flags, callbacks e configurações salvas, ao usar Maid/Janitor, Signal, Services ou helpers de "escutar objetos", ou ao revisar código nesse estilo. Não serve para trapaça.
---

# Skill based on source: arquitetura de um script hub Lua (estudo do Aztup Hub)

## Para que serve e limites
- **O que é:** um estudo de **engenharia** do Aztup Hub, um dos maiores scripts de Roblox (2020-2023): como ele se organiza, monta, inicia, desenha a UI e chama os callbacks.
- **Para que serve:** como referência de estilo e arquitetura em projetos **próprios e legítimos**, como um jogo seu, um plugin do Studio ou uma ferramenta.
- **Fica de fora de propósito:**
  - a lógica de trapaça: aimbot, ESP, mira, ganchos nos jogos e `files/games/*`;
  - a licença, a ofuscação e a proteção contra outros exploits (`base-append.lua`, `SX_*`, `getServerConstant` como segredo);
  - as funções de executor, que não existem num jogo normal (tabela de equivalências no fim).

## Mapa do projeto
```text
index.ts                 compilador (Node/TypeScript + Express): junta tudo num script por jogo
package.json, tsconfig   dependências do compilador
gameList.json            GameId -> nome do jogo suportado
base-append.lua          cabeçalho de proteção e licença (fora do escopo)
script-loader.lua        tela de carregamento e status antes do hub
files/
  source.lua             ENTRYPOINT: ordem de inicialização do hub
  UILibrary.lua          biblioteca de UI (~3.700 linhas): janela, abas, opções, configs, tema
  utils/
    Services.lua         cache preguiçoso de game:GetService
    Maid.lua             limpeza de conexões, threads e objetos
    Signal.lua           eventos Lua (com BindableEvent por baixo)
    Utility.lua          helpers: listenToChildAdded/DescendantAdded/TagAdded, find, map...
    toCamelCase.lua      "Auto Farm" -> "autoFarm" (gera o nome das flags)
    prettyPrint.lua      imprime tabelas de forma legível (debug)
    AudioPlayer.lua      toca áudio e restaura o volume do jogador
  classes/
    ToastNotif.lua       avisos que aparecem, empilham, sobem/descem e somem
    TextLogger.lua       janela de log (texto rolando, botões)
    KeyBindVisualizer.lua  painel que mostra as teclas de atalho ativas
    ControlModule.lua    leitura de movimento (frente/trás/lados) com ContextActionService
    AnalyticsAPI.lua     relatório de erros e uso (ver "riscos")
  games/<Jogo>.lua ou games/<Jogo>/main.lua   um módulo por jogo (fora do escopo)
```

## Build: escrever em pedaços, entregar um arquivo só
O `index.ts` lê `files/source.lua` e resolve, **em tempo de build**, quatro diretivas.

| Diretiva no código Lua | O que o compilador faz |
| :--- | :--- |
| `require('caminho.lua')` | Cola o arquivo no lugar, dentro de `(function() ... end)()`. Cada uso vira uma cópia. |
| `sharedRequire('caminho.lua')` | Inclui o módulo **uma vez só**. Gera um id (sha256 do caminho), coloca `sharedRequires['id'] = (function() ... end)()` no topo do arquivo final e troca a chamada por `sharedRequires['id']`. |
| `sharedRequire('@utils/X.lua')` | O `@` quer dizer "a partir da raiz `files/`" (sem `../../`). |
| `sharedRequire('../gameList.json')` | JSON vira texto Lua (`return [[...]]`) e é decodificado em tempo de execução. |
| `GAMES_SETUP();` | É trocado por `if gameName == 'X' then require('games/X.lua') end`: o script de cada jogo só leva o módulo dele. |

- **Saída:** `bundled/<versão aleatória>/<Jogo>.lua`, mais `bundled/latest/`, mais `metadata.json` com a lista de jogos e a versão.
- **Consequência importante:** `sharedRequire` **não é uma função que roda no jogo**. É uma marca que o compilador substitui. Colocar uma URL nele, ou rodar os arquivos soltos sem o build, não funciona.
- **Como copiar a ideia:**
  - num jogo Roblox: Rojo + ModuleScripts (o `require` nativo já faz o papel do `sharedRequire`);
  - para distribuir um arquivo único (plugin, script de ferramenta): um bundler pequeno como esse;
  - fora do Roblox, por exemplo em macros Python: módulos compartilhados + um script de build que gera um arquivo por programa.

## Ordem de inicialização (`source.lua`)
1. Espera o jogo carregar (`game.Loaded:Wait()`).
2. Carrega os módulos base: `library`, `Services`, `ToastNotif`, `Utility` etc.
3. **Modo debug:** substitui `print`/`warn` por versões com prefixo `[DEBUG]`, ou por funções vazias na versão final, e cria `printf(fmt, ...)`. Assim dá para medir o tempo de cada etapa: `printf('[Script] [Game] Took %.02f', tick() - t)`.
4. Descobre o jogo: `gameList[tostring(game.GameId)]`. Se for suportado, cria a aba do jogo com 2 colunas e guarda em `library.columns`, `library.window` e `library.gameName`.
5. Captura de erros: escuta `ScriptContext.ErrorDetailed`, filtra só os erros do próprio script, ignora repetidos e reporta.
6. Carrega os módulos universais e depois `GAMES_SETUP()`, o módulo do jogo, que só **declara** abas, seções e opções.
7. Gera a aba **Keybinds** automaticamente (seção abaixo).
8. `library:Init(silent)`: só aqui a janela é construída de verdade (construção adiada).
9. Aviso de "carregou em X s" (`ToastNotif`).

**Lição:** primeiro tudo é declarado, depois é montado de uma vez, e cada etapa é medida e registrada.

## Utilitários base
### Services: cache preguiçoso
```lua
setmetatable(Services, {__index = function(self, name)
    local service = game:GetService(name)
    rawset(self, name, service)   -- da próxima vez já está na tabela
    return service
end})
function Services:Get(...)        -- vários de uma vez
    local list = {}
    for _, name in next, {...} do table.insert(list, self[name]) end
    return unpack(list)
end
local Players, RunService = Services:Get('Players', 'RunService')
```

### Maid: limpeza garantida
- **`maid.nome = tarefa`:** guarda com nome. Atribuir outra coisa ao mesmo nome **limpa a anterior sozinho**, e `maid.nome = nil` limpa sem trocar. É ótimo para "só pode existir uma conexão desta por vez", como a tecla de atalho atual.
- **`maid:GiveTask(tarefa)`:** guarda com número e devolve o id.
- **`maid:DoCleaning()` / `maid:Destroy()`:** limpa tudo. Primeiro desconecta as conexões (o mais seguro), depois o resto, num laço `next` que também pega tarefas adicionadas durante a limpeza.
- **O que ele sabe limpar:**

  | Tipo de tarefa | Como é limpa |
  | :--- | :--- |
  | função | é chamada |
  | `RBXScriptConnection` | `:Disconnect()` |
  | `Signal` | `:Destroy()` |
  | thread | `task.cancel` |
  | objeto | `:Destroy()` ou `:Remove()` |
- **Nomes reservados:** os nomes dos métodos (`maid.GiveTask = ...` dá erro).
- **Versão moderna:** Janitor ou Trove (mesma ideia, mais rápidos e tipados).

### Signal: eventos próprios
- **API:** `Signal.new()`, `:Fire(...)`, `:Connect(fn)` (devolve a conexão), `:Wait()`, `:Destroy()`, `Signal.isSignal(x)`.
- **O truque:** um `BindableEvent` copiaria as tabelas passadas. Por isso os argumentos ficam guardados em `self._argData`/`self._argCount` durante o `Fire` e cada handler os lê por referência. O `select('#', ...)` preserva até `nil` no fim dos argumentos.
- **Versão moderna:** GoodSignal (Lua puro, sem BindableEvent, mais rápido).

### Utility: tratar o que já existe e escutar o que vier
- **`Utility.listenToChildAdded(pasta, criar, {listenToDestroying = true})`:**
  1. chama `criar(filho)` para cada filho que já existe, cada um em `task.spawn`;
  2. conecta o `ChildAdded` para os próximos;
  3. com a opção ligada, quando o filho é destruído, chama `Destroy`/`Remove` do objeto criado.
- **O `criar` pode ser uma função ou uma classe** (`tabela.new`).
- **Mesmo padrão:** `listenToDescendantAdded`, `listenToTagAdded(tag, fn)` (CollectionService) e os `...Removing`.
- **`Utility.find(t, predicado)` e `Utility.map(t, fn)`:** helpers de tabela.
- **`debug.profilebegin/profileend`:** marca os trechos pesados com nome, e eles aparecem no MicroProfiler.

## Biblioteca de UI
### Hierarquia
```lua
local tab = library:AddTab('Meu Jogo')          -- aba
local column = tab:AddColumn()                    -- coluna
local section = column:AddSection('Música')       -- seção (caixa com título)
local toggle = section:AddToggle({text = 'Tocar', tip = 'Liga a música', callback = function(on) end})
toggle:AddSlider({text = 'Volume', min = 0, max = 100, value = 50, callback = function(v) end})  -- sub-opção presa ao toggle
section:AddButton({text = 'Pular', callback = function() end})
section:AddList({text = 'Faixa', values = {'A', 'B'}, callback = function(v) end})
section:AddBind({text = 'Atalho', key = 'F', mode = 'toggle', callback = function(state) end})
section:AddColor({text = 'Cor', color = Color3.new(1, 0, 0), callback = function(c) end})
section:AddBox({text = 'Nome', callback = function(text, enter) end})
section:AddLabel('texto'); section:AddDivider('título', 'dica')
```

### Anatomia de uma opção
Cada opção é uma **tabela** que vira o objeto. Campos que o `Add*` preenche:

| Campo | O que guarda |
| :--- | :--- |
| `text` | texto exibido |
| `tip` | dica ao passar o mouse |
| `type` | `'toggle'`, `'slider'`, `'list'`... |
| `position` | ordem na seção (`LayoutOrder`) |
| `section` | a seção dona da opção |
| `flag` | nome do valor. Vem de `toCamelCase(flag or text)`, então "Auto Farm" vira `autoFarm`, com prefixo opcional `library.flagprefix` |
| `state` / `value` / `color` / `keys` | o valor atual |
| `callback` | função chamada quando o valor muda (vazia por padrão) |
| `main` | o Frame raiz desenhado |
| `hasInit`, `Init` | controle da construção adiada |

Além disso, o `Add*`:
- registra a opção em **`library.options[flag]`** (o registro de todas as opções);
- grava o valor inicial em **`library.flags[flag]`** (a fonte única de valores).

### Construção adiada
- Se a biblioteca ainda não foi iniciada, o `Add*` só guarda `option.Init = createToggle`.
- O `library:Init()` percorre `tab:Init()` → colunas → seções → `option:Init(parent)` e monta tudo de uma vez.
- Se já foi iniciada, monta na hora.
- Depois de montar, `task.defer(function() option:SetState(option.state) end)` aplica o valor inicial, inclusive chamando o callback uma vez.

### Fluxo de um toggle (do clique ao callback)
1. `option.interest.InputBegan` (`MouseButton1`) chama `option:SetState(not option.state)`.
2. `SetState(state, nocallback)`:
   1. grava `library.flags[self.flag] = state` e `self.state = state`;
   2. atualiza o visual (cor do texto, marcação);
   3. se `not nocallback`, chama **`task.spawn(self.callback, state)`**. O callback roda em outra thread, e um erro nele não trava a UI;
   4. `option.onStateChanged:Fire(state)`: sinal da própria opção (sub-opções e outras partes escutam);
   5. `library.OnFlagChanged:Fire(option)`: sinal global (auto-save e visualizador escutam).
3. O hover troca a cor de destaque e mostra `option.tip` no tooltip.

### Convenções de todas as opções
- **`SetX(valor, nocallback)`:** `SetState`, `SetValue`, `SetColor`, `SetKeys`, `SetTrans`. O `nocallback = true` é usado ao **carregar configurações**, para mudar o valor sem disparar a ação.
- **Propriedades reativas:** `setmetatable(option, {__newindex = function(t, k, v) if k == 'Text' then option.title.Text = v else rawset(t, k, v) end end})`. Escrever `option.Text = 'novo'` já atualiza a tela.
- **Callbacks por tipo:**

  | Tipo | Callback |
  | :--- | :--- |
  | toggle | `callback(state)` |
  | button | `callback()` |
  | slider | `callback(value)` |
  | list | `callback(value)`; com `multiselect`, uma tabela `{valor = true}` |
  | box | `callback(text, enterPressed)` |
  | color | `callback(Color3)` + transparência opcional (`SetTrans`) |
  | bind | `callback(state, step)` |

### Teclas de atalho (`AddBind`)
- **Capturar a tecla:** um clique no campo inicia um laço `RunService.Heartbeat` que junta as teclas e os botões do mouse apertados. Ao soltar (`InputEnded`), chama `SetKeys(teclas)`. `Backspace` ou `Escape` deixa sem tecla (`'none'`).
- **Combinações:** `option.keys` é uma lista, e `isKeybindPressed()` confere se **todas** estão apertadas.
- **Modos:**
  - `toggle`: inverte `flags[flag]` e chama `callback(estado, 0)`;
  - padrão: `callback(true, 0)` a cada aperto;
  - `hold`: enquanto segura, chama `callback(nil, dt)` a cada quadro; ao soltar, desliga e chama `callback(true, 0)`.
- **Eventos de teclado:** escuta `library.OnKeyPress` e `OnKeyRelease` (sinais globais alimentados uma vez pelo `UserInputService`), não um `InputBegan` por opção.
- **Conexões:** cada opção tem um `maid` próprio, e `maid.onKeyPress = ...` troca a conexão quando a tecla muda.
- **`library.disableKeyBind`:** desliga todos os atalhos, por exemplo enquanto o jogador digita.

### Aba Keybinds gerada sozinha
- Percorre `library.options`. Para cada toggle ou botão, cria um `AddBind` com `parentFlag = option.flag` e o callback `option:SetState(not option.state)` (toggle) ou `task.spawn(option.callback)` (botão).
- As seções são criadas sob demanda e distribuídas em 3 colunas com uma metatable:
  ```lua
  local sections = setmetatable({}, {__index = function(self, title)
      index = index % 3 + 1
      local section = columns[index]:AddSection(title)
      rawset(self, title, section)
      return section
  end})
  ```
- **Lição:** o registro central de opções permite gerar telas inteiras automaticamente.

### Configurações
- **`library:SaveConfig(nome)` / `LoadConfig(nome)` / `GetConfigs()`:** JSON com **uma chave por jogo** (`getConfigForGame`), num arquivo só.
- **`configVersion`:** se a versão gravada for diferente, ele recomeça do zero em vez de quebrar com um formato antigo.
- **Ao salvar:** pula botões, opções sem `flag` e as marcadas `skipflag`/`noSave`. Toggles são gravados como `1`/`0` e cores em hex.
- **Ao carregar:** para cada opção com `flag`, aplica o valor com `task.spawn(option.SetX, option, valor)`. O nome da config carregada fica em `library.loadedConfig`.
- **Pasta global ou por usuário:** um arquivo `globalConf` diz se a pasta é compartilhada ou separada por `UserId`.
- **No `Init`:** carrega a última config e, depois, escuta `OnLoad` para ligar o auto-save.

### Janela, tema e extras
- **Janela:**
  - barra de título arrastável (`InputBegan`/`Changed`/`Ended` + `library.draggable`);
  - abas (`selectTab`);
  - **busca** que filtra as opções de todas as abas pelo texto;
  - modais `ShowConfirm(texto)` → true/false e `ShowMessage(texto)`;
  - `AddWarning`;
  - `SetTitle`.
- **Tema:**
  - todo elemento que usa a cor de destaque entra em `library.theme`, e a cor vem de `library.flags.menuAccentColor`. Mudar a cor numa opção de cor repinta tudo;
  - a cor arco-íris (`chromaColor`) é um laço `task.spawn` registrado no `unloadMaid`.
- **`library:Create(classe, props)`:** cria a instância, aplica as propriedades e registra em `library.instances`.
- **`library:AddConnection(sinal, [nome], fn)`:** conecta, registra no `unloadMaid` e guarda em `library.connections`.
- **`library:Unload()`:**
  1. desliga todos os toggles (exceto "panic" e auto-save), para cada recurso parar do jeito certo;
  2. limpa o `unloadMaid`.
- **Rodar duas vezes:** no início, `if getgenv().library then getgenv().library:Unload() end`. Num projeto normal, guarde a instância num singleton e descarregue a anterior.

## Classes de interface (mesmo molde)
- **Molde de classe:** `local C = {}; C.__index = C; function C.new(options) local self = setmetatable({_options = options}, C) ... return self end`.
- **Métodos privados** começam com `_`: `_init`, `_tweenProperty`, `_getTextBounds`.
- **Cada objeto** tem um `_maid` e um sinal `Destroying`. O `Destroy()` cancela os tweens e limpa o maid.
- **`ToastNotif`:**
  - lista global `Notifications`, espaço `NotifGap = 40`;
  - `MoveUp`/`MoveDown` reorganizam a pilha quando um aviso entra ou sai;
  - tweens de 0,2 s com `Quad`;
  - `MouseInFrame` e `GetHovered`: clicar ou passar o mouse.
- **`KeyBindVisualizer`:** `AddText`/`RemoveText` das teclas ativas, `UpdateColor` com o tema, `SetEnabled`.
- **`TextLogger`:** janela com linhas (`AddText`), `SetVisible`, `SetSize`, `SetPosition`, `UpdateCanvas` (rolagem) e presets (ex.: log de chat).

## Jeito de escrever (o estilo)
- **Guard clauses e retorno cedo:** `if (not x) then return end`.
- **`assert`** para validar argumentos de helpers públicos, com mensagem clara.
- **Callbacks do usuário sempre em `task.spawn`** (isolam erros). Use `task.defer` para "depois que terminar de montar".
- **Construção declarativa e adiada:** declare, depois monte, depois aplique os valores.
- **Uma fonte de verdade por coisa:** valores em `flags`, opções em `options`, limpeza no `unloadMaid`.
- **Medir cada etapa** (`printf` com tempo, `debug.profilebegin`) e ter um modo debug que liga ou desliga os logs.
- **Nomes:**
  - flags em camelCase gerado do texto;
  - classes em PascalCase;
  - privados com `_`;
  - sinais `OnAlgo`/`Destroying`.

## Bugs e riscos encontrados (não copiar)
1. **`Maid.__newindex`:** testa `typeof(old) == 'table'` (e chama `:Remove()`) **antes** de testar `Signal.isSignal`. Um Signal é uma tabela sem `Remove`, então dá erro. Teste os tipos mais específicos primeiro.
2. **`listenToChildAdded`:** os filhos que já existem passam pelo tratamento de "destruído", mas os novos não (conecta `createListener` direto). A versão `Descendant` faz o certo.
3. **Arquivos gigantes:** um jogo tem 7.800 linhas, e a UI tem 3.700 com funções criadas dentro de funções para cada opção. É pesado e difícil de manter. Prefira um módulo por tipo de opção.
4. **Sem tipos:** opções são tabelas soltas com strings mágicas (`'toggle'`). Prefira `--!strict` + `export type`.
5. **`Signal` com BindableEvent:** é lento e tem o truque do `_argData`. Prefira GoodSignal.
6. **Rastreamento:** o `AnalyticsAPI` mandava o **nome de usuário** de quem usava para um serviço de estatísticas. Nunca envie dado pessoal sem aviso.
7. **Portas dos fundos:** havia comandos escondidos no chat para os donos do script expulsarem ou matarem quem o usava (`/e kick`), e um websocket que **executava qualquer código** enviado pelo servidor no PC do usuário. Nunca faça isso. Desconfie de qualquer script de terceiros com `loadstring` de rede.
8. **Lógica misturada com proteção e ofuscação** (`getServerConstant`, `SX_*`): dificulta ler e testar.

## Como aplicar num projeto legítimo
| No hub (executor) | Num jogo ou plugin normal |
| :--- | :--- |
| `getgenv()` (estado global entre execuções) | um ModuleScript singleton; no plugin, o estado do objeto `plugin` |
| `Drawing.new` (desenho por cima da tela) | `ScreenGui` + `Frame`/`TextLabel`/`UIStroke` no `PlayerGui`; no plugin, `DockWidgetPluginGui` |
| `isfile`/`readfile`/`writefile`/`makefolder` | jogo: `DataStoreService` (no servidor); plugin: `plugin:SetSetting`/`GetSetting` |
| `syn.request` / `game:HttpGet` | `HttpService:RequestAsync` (só no servidor, com HTTP liberado) |
| `syn.queue_on_teleport` | `TeleportService` com `TeleportData` |
| `CoreGui` | `PlayerGui` |
| `getconnections`, `getrawmetatable`, `hookmetamethod`, `newcclosure` | **não existe e não deve existir** num projeto legítimo |
| `sharedRequire` + compilador | Rojo + `require` de ModuleScripts; um bundler só para distribuir um arquivo único |

**Versão moderna do mesmo desenho:**
- Luau com tipos;
- iteração genérica (`for k, v in t do`) em vez de `next`/`pairs`;
- Janitor ou Trove no lugar do Maid;
- GoodSignal no lugar do Signal;
- `table.freeze` para constantes;
- um módulo por tipo de opção da UI (`Toggle.luau`, `Slider.luau`...), com a mesma API `Add*` + `flags` + `SetX(valor, nocallback)`.

## Checklist para escrever um módulo nesse estilo
1. **Classe:** `X.new(options)` com padrões, `_maid`, `Destroying`, `Destroy()`.
2. **Conexões:** toda conexão, thread e instância vai para um Maid ou Janitor. Para "só uma por vez", use tarefa com nome.
3. **Valores:** ficam num lugar só (`flags`), e quem muda chama `SetX(valor, nocallback)`.
4. **Callbacks do usuário:** em `task.spawn`.
5. **Objetos que surgem depois:** use `listen...Added`, que trata os que já existem e escuta os próximos.
6. **Primeiro declare, depois monte** (`Init`) e por fim aplique os valores salvos.
7. **Debug:** meça e registre as etapas; o modo debug liga ou desliga os logs.
8. **Desligar:** `Unload` desliga os recursos e limpa tudo; rodar de novo descarrega a versão anterior.
