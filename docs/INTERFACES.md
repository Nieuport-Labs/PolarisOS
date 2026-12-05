# PolarisOS – závazná rozhraní mezi komponentami

Plán a design: `../design/polaris-koncepty.html` (klikatelný vzor vzhledu).

## Komponenty a vlastnictví adresářů
| Adresář | Co dodává | Jazyk |
|---|---|---|
| `compositor/` | `polaris-compositor`, `polarisctl` | C, wlroots 0.20, meson |
| `shell/` | `polaris-shell`, `polaris-keyboard` | C++/QML, Qt6, layer-shell-qt, CMake |
| `webapps/` | `polaris-launch`, katalog, politiky prohlížeče, rozšíření | Python (jen stdlib), JS (MV3) |
| `inputd/` | `polaris-inputd` | Python (stdlib, evdev, aiohttp, libcec) |
| `accounts/` | služba účtů, přihlášení, prostředí (`ACCOUNTS.md`) | Python (jen stdlib) |
| `media/` | `polaris-media`: rozkoukaný obsah (`MEDIA.md`) | Python (jen stdlib) |
| `iso/` | archiso profil, balíčky (až po M1–M3) | shell |

Každá komponenta zapisuje **jen do svého adresáře**. Potřebuje-li změnu rozhraní, nahlásí ji, tento soubor sama nemění.

Každá komponenta má `README.md` a instalaci do `$DESTDIR` s `PREFIX=/usr` (meson/cmake install, nebo `Makefile` s cílem `install`). Binárky `/usr/bin`, data `/usr/share/polaris/<komponenta>/`, katalog `/usr/share/polaris/catalog/`.

## Konfigurace: `$XDG_CONFIG_HOME/polaris/config.json`
Chybějící soubor, klíč nebo vadný JSON = výchozí hodnota, nikdy pád. Zapisuje se atomicky (tmp + rename). Zapisovatel zachovává neznámé klíče.

```json
{
  "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
  "surround": {"mode": "black", "color": "#2a1d14", "image": ""},
  "ui": {"accent": "#4f8cff", "wallpaper": "graphite", "language": "cs",
         "favorites": [], "tileSize": "medium", "wallpaperImage": "", "hotCorner": "top-left"},
  "browser": {"engine": "auto", "adblock": true, "adblockProvider": "builtin"},
  "remote": {"phone": false, "port": 8787},
  "experimental": {"cec": false, "cecPowerSync": false}
}
```
- `overscan`: fyzické pixely výstupu. **Žádný umělý horní limit**; jediné omezení: vnitřní plocha zůstane aspoň 640×360.
- `surround.mode`: `black` | `color` | `blur` (`image` = cesta k PNG; prázdné nebo nečitelné = černá).
- `ui.wallpaperImage`: vlastní obrázek, má přednost před `ui.wallpaper`. Prázdné `ui.favorites` = výchozí nainstalované aplikace.
- `ui.theme`: `dark` (výchozí) | `light`. Světlý režim platí pro obrazovky, které zakrývají domovskou (nastavení, aplikace, Store); domovská a přihlašovací obrazovka leží na tmavých obrázcích a zůstávají tmavé.
- `ui.scale`: `small` | `medium` (výchozí) | `large` | `huge`. Velikost celého rozhraní (0,88 / 1 / 1,15 / 1,3 násobek), nezávisle na `tileSize`.
- `ui.performance`: `full` (výchozí) | `balanced` (kratší animace, bez rozmazání) | `lite` (bez animací a rozmazání). Pro slabý hardware.
- Kompositor sám obsluhuje klávesy hlasitosti (`wpctl`), po každé změně přečte novou hlasitost a nakreslí nad aplikacemi ukazatel (vlevo reproduktor, pruh, číslo; zmizí po 1,8 s).
- `ui.hotCorner`: `top-left` (výchozí) | `top-right` | `off`. Aktivní roh pro myš, viz níže. Compositor ho čte při startu, shell ho po připojení a po každé změně posílá příkazem `set_hot_corner`.
- `ui.wallpaper`: `graphite` (výchozí) | `midnight` | `lagoon`. `tileSize`: `small|medium|large`. Dřívější klíč `ui.layout` (dvě rozložení) se už nepoužívá a ignoruje.
- `browser.engine`: `auto` (Brave, jinak Chromium) | `brave` | `chromium`. `adblockProvider`: `builtin` (Brave Shields) | `ublock` (uBlock Origin Lite).
- `experimental.*` je vždy **výchozí vypnuté**. `cec` = ovládání TV ovladačem; `cecPowerSync` = probouzení/uspávání spolu s TV.

## Nastavení zařízení: `/var/lib/polaris/device.json`
Obraz je společný pro všechny účty. Soubor zapisuje jen služba účtů (`set_device`,
`set_surround_image`, viz `ACCOUNTS.md`), ostatní ho čtou; cestu pro vývoj přebíjí
`POLARIS_DEVICE_CONFIG`.

```json
{"version": 1,
 "overscan": {"top": 40, "right": 40, "bottom": 40, "left": 40},
 "surround": {"mode": "black", "color": "#2a1d14", "image": ""},
 "language": "cs"}
```
- **Compositor** při startu načte `config.json`; je-li `device.json` čitelný objekt s
  `"version": 1`, jeho sekce `overscan` a `surround` mají přednost **celé** (chybějící klíč v
  sekci = výchozí hodnota, ne hodnota z `config.json`). Chybějící nebo vadný soubor nic nemění.
- **Shell** čte ořez a okolí odtud (sleduje změny); při úpravě volá hned compositor IPC a po
  500 ms klidu `set_device`. Do `config.json` je zapisuje, jen když služba účtů neexistuje nebo
  neběží. Dětský účet obraz ani síť měnit nemůže.
- `language` (nepovinné): jazyk přihlašovací obrazovky a výchozí jazyk účtu, který nemá
  vlastní `ui.language`.

## Compositor IPC
Unix stream socket `$XDG_RUNTIME_DIR/polaris-compositor.sock`; compositor jej dětem předá v `POLARIS_SOCKET`. Jeden JSON objekt na řádek.

Požadavek `{"cmd": "...", ...}` → odpověď `{"ok": true, ...}` nebo `{"ok": false, "error": "..."}`.

| cmd | parametry | odpověď / účinek |
|---|---|---|
| `get_state` | | `output {width,height}`, `overscan`, `surround`, `calibration`, `hot_corner`, `windows`, `active` |
| `set_overscan` | `top,right,bottom,left` | okamžitě překreslí a překonfiguruje všechna okna; vrací skutečně použité (oříznuté) hodnoty v `overscan` |
| `set_surround` | `mode`, `color?`, `image?` | |
| `set_calibration` | `enabled: bool` | obrazec (rámeček + rohové šipky) na hraně vnitřní plochy, nad vším |
| `set_hot_corner` | `corner`: `top-left` \| `top-right` \| `off` | změní aktivní roh za běhu; vrací `corner` |
| `list_windows` | | `windows: [{id, pid, app_id, title, active, home}]` |
| `activate` | `id` | |
| `close` | `id?` (bez id aktivní; domovské okno zavřít nejde) | |
| `home` | | přepne na shell |
| `subscribe` | | spojení dál dostává události `{"event": "..."}` |

Události: `windows` (s polem `windows`), `home`, `menu`, `overview` (s polem `from`), `state` (po změně ořezu/okolí/rohu).

Spuštění: `polaris-compositor [--config PATH] -- <příkaz shellu...>`. Compositor ukládání konfigurace neřeší (jen čte při startu). Domovské okno = `app_id` `polaris-shell`.

Klienti vidí výstup jen o velikosti vnitřní plochy, každé okno ji vyplní celou (jako maximalizované; „fullscreen“ jen když si o něj řekne). `get_state` vrací `output` (fyzický) i `inner`. Událost `state` nese `output`, `inner`, `overscan`, `surround`, `calibration`, `hot_corner`. Globální klávesy: `XF86HomePage` → domů; `Super+Q` → zavřít aktivní; samostatný stisk `Super` a `XF86Menu`/`Menu` → totéž co aktivní roh (aktivuje domů a pošle `overview`); `XF86AudioRaiseVolume/LowerVolume/Mute` → `wpctl` na `@DEFAULT_AUDIO_SINK@`. Escape se předává aplikaci.

`polarisctl <cmd> [klíč=hodnota ...]` vypíše JSON odpověď.

## Aktivní roh
Ukazatel, který zůstane asi 0,9 s ve čtverci 12 × 12 px v nastaveném rohu **vnitřní** plochy (nad libovolným oknem), přepne na shell a compositor pošle `{"event": "overview", "from": <id okna>}`; `from` je `null`, pokud už byl v popředí shell. Událost `home` se při tom neposílá. Během čekání compositor kreslí v rohu rostoucí čtvrtkruh.
- Odpočet spouští jen pohyb ukazatele. Odjetí z rohu nebo stisk tlačítka ho zruší; další spuštění je možné až po opuštění rohu.
- Nespustí se se stisknutým tlačítkem (tažení), během kalibrace, bez domovského okna ani samotnou změnou ořezu.
- Shell na událost otevře přehled spuštěných aplikací (přepnout, zavřít, Domů, Klávesnice, Zpět do aplikace). „Zpět“ a Esc se vracejí do aplikace, pokud `from` není `null`.

## `polaris-keyboard`
Klávesnice na obrazovce nad aplikacemi (`/usr/bin/polaris-keyboard`, bez parametrů). Plocha wlr-layer-shell (`top`, u dolní hrany vnitřní plochy) s `keyboard_interactivity: none`, takže klávesový fokus zůstává aplikaci; píše do ní programem `wtype` (text přes stdin, klávesy jako pole argumentů, nikdy shell).
- Opětovné spuštění ji zavře (zámek a socket `$XDG_RUNTIME_DIR/polaris-keyboard.{lock,sock}`).
- Sama skončí po události `home`, `menu` nebo `overview` a když se do popředí dostane shell.
- Shell ji spouští z přehledu a z rychlého nastavení, vždy po návratu do naposledy použité aplikace. Pro vývoj ji nahradí `POLARIS_KEYBOARD`, `wtype` nahradí `POLARIS_WTYPE`.
- Ovládá se myší nebo dotykem. Ovládání samotné klávesnice šipkami a dálkovým ovladačem není součástí.
- Dotyk compositor zatím nepředává jako `wl_touch`: první prst funguje jako ukazatel s levým tlačítkem.

## Katalog aplikací
Každá aplikace je balíček `<id>/polaris-app.json` (formát: `PLUGINS.md`). Systémové jsou v `/usr/share/polaris/apps/`, uživatelské v `$XDG_DATA_HOME/polaris/apps/` (uživatel přebíjí podle `id`). Pro vývoj `POLARIS_CATALOG_DIRS` (oddělené `:`). Adresy vlastních serverů: `$XDG_CONFIG_HOME/polaris/webapps.json`.

Okna webových aplikací mají `app_id` `polaris-<id>`.

## `polaris-launch`
- `polaris-launch <id>` – spustí (nebo aktivuje už běžící); vrací se hned.
- `list --json` → `[{...manifest, "installed", "custom", "needsSetup"}]`; `icon` je absolutní cesta nebo prázdný.
- `recent --json` → `[{"id", "lastUsed"}]` (stav v `$XDG_STATE_HOME/polaris/recent.json`)
- `add --name N --url U [--color C]`, `remove <id>`, `set-url <id> --url U` (prázdná adresa ji smaže), `install <id>`, `uninstall <id>` (jen Flatpak; `install` čeká na dokončení; `install <id> --progress` během něj vypisuje řádky `progress 0..100`)
- `plugin new|validate|pack|install` – viz `PLUGINS.md`
- Chyby: nenulový exit kód a jedna věta na stderr v jazyce `ui.language`.
- Nastavení `browser.*` čte při každém spuštění; u běžící aplikace se projeví po restartu.
- Instaluje také politiky prohlížečů do `/etc/{chromium,brave}/policies/managed/polaris.json`. `adblockProvider: builtin` na Chromiu znamená uBlock Origin Lite.

## `polaris-inputd`
Uživatelská služba. Posílá samostatný stisk a puštění (podržený Enter přepíná virtuální kurzor ve webech, stejně F2). Dokud je aktivní hra nebo web s `inputMode: native` (nebo kategorie `games`), gamepad nemapuje; podržení Guide nebo Select+Start vede domů. Vstupy mapuje přes uinput na: šipky, `KEY_ENTER`, `KEY_ESC` (zpět), `KEY_HOMEPAGE`, `KEY_COMPOSE` (menu), média a hlasitost; psaní textu z telefonu; režim kurzoru (šipky hýbou myší, Enter kliká).
Telefonní ovladač: HTTP+WebSocket na `remote.port`, jen když `remote.phone`; párování PINem; stav zapisuje do `$XDG_RUNTIME_DIR/polaris-remote.json` `{"url": "...", "pin": "..."}` (práva 0600). Konfiguraci sleduje a změny uplatní za běhu.

## Vývoj a testy
Image `polaris-dev` (Arch, viz `docker/Dockerfile`). Z Git Bash:
```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src" polaris-dev sh -c '...'
```
Build mimo strom zdrojů (`/tmp/build`). Soubory spouštěné v Linuxu musí mít konce řádků LF. Compositor bez displeje: `WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1`, snímek přes `grim`, klávesy přes `wtype`.
Image neměnit; doplňkový balíček si doinstaluj v dočasném kontejneru (`--user root`) a nahlas ho.

## Přihlašovací obrazovka
`polaris-shell --greeter` (spouští ji `polaris-greeter-session` pod uživatelem `greeter`):
výběr účtu, PIN, volba prostředí, přidání účtu s potvrzením správce, uspání a vypnutí; dokud
žádný účet není, průvodce (jazyk, obraz, síť, první účet). Po úspěšném `polaris-greet login`
proces skončí. Odhlášení a přepnutí v relaci volají `polaris-session-ctl logout|switch`.
Aktivní roh na přihlašovací obrazovce shell vypíná (`set_hot_corner off`).
