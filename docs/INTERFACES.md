# Polaris TV – závazná rozhraní mezi komponentami

Plán a design: `../design/polaris-koncepty.html` (klikatelný vzor vzhledu).

## Komponenty a vlastnictví adresářů
| Adresář | Co dodává | Jazyk |
|---|---|---|
| `compositor/` | `polaris-compositor`, `polarisctl` | C, wlroots 0.20, meson |
| `shell/` | `polaris-shell` | C++/QML, Qt6, CMake |
| `webapps/` | `polaris-launch`, katalog, politiky prohlížeče, rozšíření | Python (jen stdlib), JS (MV3) |
| `inputd/` | `polaris-inputd` | Python (stdlib, evdev, aiohttp, libcec) |
| `iso/` | archiso profil, balíčky (až po M1–M3) | shell |

Každá komponenta zapisuje **jen do svého adresáře**. Potřebuje-li změnu rozhraní, nahlásí ji, tento soubor sama nemění.

Každá komponenta má `README.md` a instalaci do `$DESTDIR` s `PREFIX=/usr` (meson/cmake install, nebo `Makefile` s cílem `install`). Binárky `/usr/bin`, data `/usr/share/polaris/<komponenta>/`, katalog `/usr/share/polaris/catalog/`.

## Konfigurace: `$XDG_CONFIG_HOME/polaris/config.json`
Chybějící soubor, klíč nebo vadný JSON = výchozí hodnota, nikdy pád. Zapisuje se atomicky (tmp + rename). Zapisovatel zachovává neznámé klíče.

```json
{
  "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
  "surround": {"mode": "black", "color": "#2a1d14", "image": ""},
  "ui": {"layout": "kino", "accent": "#4f8cff", "wallpaper": "midnight", "language": "cs",
         "favorites": [], "tileSize": "medium"},
  "browser": {"engine": "auto", "adblock": true, "adblockProvider": "builtin"},
  "remote": {"phone": false, "port": 8787},
  "experimental": {"cec": false, "cecPowerSync": false}
}
```
- `overscan`: fyzické pixely výstupu. **Žádný umělý horní limit**; jediné omezení: vnitřní plocha zůstane aspoň 640×360.
- `surround.mode`: `black` | `color` | `blur` (`image` = cesta k PNG; prázdné nebo nečitelné = černá).
- `ui.layout`: `kino` (koncept A) | `panel` (koncept C). `wallpaper`: `midnight` | `lagoon` | `graphite`. `tileSize`: `small|medium|large`.
- `browser.engine`: `auto` (Brave, jinak Chromium) | `brave` | `chromium`. `adblockProvider`: `builtin` (Brave Shields) | `ublock` (uBlock Origin Lite).
- `experimental.*` je vždy **výchozí vypnuté**. `cec` = ovládání TV ovladačem; `cecPowerSync` = probouzení/uspávání spolu s TV.

## Compositor IPC
Unix stream socket `$XDG_RUNTIME_DIR/polaris-compositor.sock`; compositor jej dětem předá v `POLARIS_SOCKET`. Jeden JSON objekt na řádek.

Požadavek `{"cmd": "...", ...}` → odpověď `{"ok": true, ...}` nebo `{"ok": false, "error": "..."}`.

| cmd | parametry | odpověď / účinek |
|---|---|---|
| `get_state` | | `output {width,height}`, `overscan`, `surround`, `calibration`, `windows`, `active` |
| `set_overscan` | `top,right,bottom,left` | okamžitě překreslí a překonfiguruje všechna okna; vrací skutečně použité (oříznuté) hodnoty v `overscan` |
| `set_surround` | `mode`, `color?`, `image?` | |
| `set_calibration` | `enabled: bool` | obrazec (rámeček + rohové šipky) na hraně vnitřní plochy, nad vším |
| `list_windows` | | `windows: [{id, pid, app_id, title, active, home}]` |
| `activate` | `id` | |
| `close` | `id?` (bez id aktivní; domovské okno zavřít nejde) | |
| `home` | | přepne na shell |
| `subscribe` | | spojení dál dostává události `{"event": "..."}` |

Události: `windows` (s polem `windows`), `home`, `menu`, `state` (po změně ořezu/okolí).

Spuštění: `polaris-compositor [--config PATH] -- <příkaz shellu...>`. Compositor ukládání konfigurace neřeší (jen čte při startu). Domovské okno = `app_id` `polaris-shell`.

Klienti vidí výstup jen o velikosti vnitřní plochy, každé okno ji vyplní celou (fullscreen). Globální klávesy: `XF86HomePage` a samostatný stisk `Super` → domů; `Super+Q` → zavřít aktivní; `XF86Menu`/`Menu` → aktivuje domů a pošle `menu`; `XF86AudioRaiseVolume/LowerVolume/Mute` → `wpctl` na `@DEFAULT_AUDIO_SINK@`. Escape se předává aplikaci.

`polarisctl <cmd> [klíč=hodnota ...]` vypíše JSON odpověď.

## Katalog aplikací
Manifesty `*.json` (jeden objekt na soubor) z `/usr/share/polaris/catalog/` a `$XDG_DATA_HOME/polaris/apps/` (uživatel přebíjí podle `id`). Pro vývoj `POLARIS_CATALOG_DIRS` (oddělené `:`).

```json
{"id": "netflix", "name": "Netflix", "kind": "web", "category": "video",
 "color": "#0b0b0d", "textColor": "#e5383b", "icon": "", "default": true,
 "web": {"url": "https://www.netflix.com", "userAgent": "", "inputMode": "pointer"}}
```
`kind`: `web` | `flatpak` (`"flatpak": {"appId": "..."}`) | `native` (`"native": {"command": ["..."], "package": "..."}`). `category`: `video|music|games|tools|custom`. `inputMode`: `dpad|pointer|native`. `default`: je na domovské obrazovce po instalaci.

## `polaris-launch`
- `polaris-launch <id>` – spustí (nebo aktivuje už běžící); proces prohlížeče vzniká přes exec nebo jako dítě; vrací se hned.
- `polaris-launch list --json` → `[{...manifest, "installed": bool, "custom": bool}]`
- `polaris-launch recent --json` → `[{"id": "...", "lastUsed": <unix>}]` (stav v `$XDG_STATE_HOME/polaris/recent.json`)
- `polaris-launch add --name N --url U [--color C]`, `remove <id>`, `install <id>`, `uninstall <id>`
- Chyby: nenulový exit kód a jedna srozumitelná věta na stderr.
- Nastavení `browser.*` čte při každém spuštění.

## `polaris-inputd`
Uživatelská služba. Vstupy mapuje přes uinput na: šipky, `KEY_ENTER`, `KEY_ESC` (zpět), `KEY_HOMEPAGE`, `KEY_COMPOSE` (menu), média a hlasitost; psaní textu z telefonu; režim kurzoru (šipky hýbou myší, Enter kliká).
Telefonní ovladač: HTTP+WebSocket na `remote.port`, jen když `remote.phone`; párování PINem; stav zapisuje do `$XDG_RUNTIME_DIR/polaris-remote.json` `{"url": "...", "pin": "..."}` (práva 0600). Konfiguraci sleduje a změny uplatní za běhu.

## Vývoj a testy
Image `polaris-dev` (Arch, viz `docker/Dockerfile`). Z Git Bash:
```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src" polaris-dev sh -c '...'
```
Build mimo strom zdrojů (`/tmp/build`). Soubory spouštěné v Linuxu musí mít konce řádků LF. Compositor bez displeje: `WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1`, snímek přes `grim`, klávesy přes `wtype`.
Image neměnit; doplňkový balíček si doinstaluj v dočasném kontejneru (`--user root`) a nahlas ho.
