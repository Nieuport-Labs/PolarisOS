# polaris-shell – domovská obrazovka a přihlašovací obrazovka PolarisOS

Dva programy: `polaris-shell` a klávesnice nad aplikacemi `polaris-keyboard` (níže).

Qt 6 (C++ a QML). `polaris-shell` je domovská obrazovka relace (hrdina s rozkoukaným obsahem,
řady, postranní nabídka, účet a napájení, nastavení, Store, přehled aplikací, rychlé nastavení,
klávesnice na obrazovce) a s `--greeter` přihlašovací obrazovka s průvodcem prvním nastavením.
Vše se ovládá šipkami, OK (Enter) a Zpět (Esc) i jen myší. Wayland `app_id` je `polaris-shell`.
Čeština je výchozí, druhý jazyk je angličtina. Vzhled: `../design/polarisos-redesign.html`,
rozhraní: `../docs/INTERFACES.md`, `../docs/ACCOUNTS.md`, `../docs/MEDIA.md`.

## Sestavení a instalace

Závislosti: `qt6-base`, `qt6-declarative` (i modul QtQuick.Effects), `qt6-svg`, `qt6-wayland`
(běh pod Waylandem), `qt6-imageformats` (obrázky WebP ze serverů), `layer-shell-qt`, CMake,
Ninja. Za běhu potřebuje klávesnice program `wtype`.
Při sestavení je potřeba grafika z `../branding/out` (jinou cestu nastaví `-DPOLARIS_BRANDING_DIR=`).

```sh
cmake -S shell -B /tmp/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr
cmake --build /tmp/build
DESTDIR="$DESTDIR" cmake --install /tmp/build
```

Instaluje `/usr/bin/polaris-shell`, `/usr/bin/polaris-keyboard`, `.desktop` soubor, ikonu a tapety do
`/usr/share/polaris/shell/wallpapers`. QML, překlady i grafika jsou zároveň součástí binárky.

Za běhu se volají `polaris-launch`, `polaris-media`, `polaris-accounts`, `polaris-greet`,
`polaris-session-ctl`, `polaris-keyboard`, `wtype`, `nmcli`, `bluetoothctl`, `wpctl`,
`systemctl` a `flatpak` (jen záložní spuštění Bazaaru). Chybějící nástroj zobrazí srozumitelnou
hlášku nebo svou část skryje, shell nespadne. Hesla a PINy se předávají jen standardním vstupem.
Písma: Inter Tight (nadpisy) a Inter, jinak Adwaita Sans a Noto Sans.

## Domovská obrazovka
- Stránka 0 je hrdina přes celou obrazovku, dole vykukují vršky první řady, vpravo ukazatel
  stránek. Šipka dolů, kolečko nebo tažení nahoru přejde na řady: **Pokračovat ve sledování**
  (z `polaris-media`, bez obsahu se neukáže) a pod ní **Aplikace**.
- Řady jdou táhnout myší i prstem a posouvat vodorovným kolečkem (nebo Shift + kolečko);
  tažení nikdy nic nespustí. Posunutá řada vlevo mizí: s grafikou rozmazaně
  (`BlurStrip.qml`, MultiEffect nad proužkem 150 × výška řady), softwarový renderer jen
  přechodem do pozadí.
- Bez rozkoukaného obsahu ukazuje hrdina naposledy použitou aplikaci.
- Fokus na tlačítku s logem vysune nabídku Domů, Aplikace, Hry, Store, Spuštěné.
- Dlaždice: balíček s `"tile": "light"` má bílou dlaždici s logem, jinak ikonu nebo název
  na barvě aplikace.

## Přihlašovací obrazovka (`--greeter`)
Výběr účtu, PIN (i z číselných kláves), pauza po chybných pokusech s odpočtem, volba
prostředí, přidání účtu s potvrzením správce, uspání, restart a vypnutí. Dokud žádný účet
není, běží průvodce: jazyk, obraz, síť, první účet; zbytek (aplikace, prohlížeč, ovládání,
media server) nabídne relace nového účtu. Po přihlášení proces skončí. Na této obrazovce
nejde spustit aplikaci ani otevřít soubor; aktivní roh se vypíná. Rozložení klávesnice a
časové pásmo se nenastavují (relace i greeter mají `cz`), proto v průvodci nejsou.

## Obraz a jazyk pro celé zařízení
Ořez a okolí se čtou z `device.json` a mění přes službu účtů (po 500 ms klidu); bez služby
účtů (vývoj) se ukládají do `config.json`. Dětský účet obraz a síť měnit nemůže.

## Ovládání

| Klávesa | Účinek |
|---|---|
| šipky | prostorový pohyb; opačná šipka se vrací na předchozí položku |
| Enter / mezerník | vybrat |
| podržení Enter (0,6 s), pravé tlačítko | nabídka dlaždice (přesunout, odebrat, …) |
| Esc | zpět; na domovské obrazovce na výchozí položku |
| Windows, Menu, událost `overview` | přehled spuštěných aplikací (z něj rychlé nastavení) |
| Domů, událost `home` | zavře všechny obrazovky |

Přeskládání plochy: dlaždice „Upravit“ na konci aplikací, nebo podržení OK.
V klávesnici na obrazovce lze psát i fyzickou klávesnicí; Enter po psaní text potvrdí.
Průvodce ořezem: šipka dovnitř posune hranu o 4 px, ven o −4 px, druhá osa po 1 px.
Bez potvrzení do 15 s se vrátí předchozí hodnoty.

## Odchod z aplikace a klávesnice nad aplikacemi

S myší: ukazatel chvíli podržet v rohu obrazu (výchozí vlevo nahoře, Nastavení → Dálkové
ovládání → Aktivní roh pro myš). Compositor přepne na shell a otevře se přehled spuštěných aplikací:
přepnout, zavřít, **Domů**, **Klávesnice**, **Zpět do aplikace**. Funguje myší i šipkami, Enterem
a Escapem (Esc vrací do aplikace, ze které se odešlo).

`polaris-keyboard` se otevírá z přehledu nebo z rychlého nastavení. Má české a anglické rozložení
(výchozí podle `ui.language`, přepíná klávesa CZ/EN), vrstvu s diakritikou a se znaky, Shift,
Backspace, Enter, šipky a zavírací klávesu. Zavře se i opětovným spuštěním nebo odchodem do shellu.
Je jen pro **myš a dotyk**; šipky a dálkový ovladač ji neovládají (jdou do aplikace).

## Proměnné prostředí

| Proměnná | Význam |
|---|---|
| `POLARIS_LAUNCH` | cesta k `polaris-launch` (vývoj: `dev/fake-polaris-launch`) |
| `POLARIS_SOCKET` | socket compositoru, jinak `$XDG_RUNTIME_DIR/polaris-compositor.sock` |
| `XDG_CONFIG_HOME` | `polaris/config.json` |
| `XDG_STATE_HOME` | `polaris/shell-welcomed` (uvítání se ukáže jen jednou) |
| `XDG_CACHE_HOME` | `polaris/surround-*.png` (rozmazané okolí obrazu) |
| `POLARIS_KEYBOARD` | program klávesnice místo `polaris-keyboard` |
| `POLARIS_WTYPE` | program místo `wtype` (používá `polaris-keyboard`) |
| `POLARIS_MEDIA` | program místo `polaris-media` (vývoj: `dev/fake-polaris-media`) |
| `POLARIS_ACCOUNTS`, `POLARIS_GREET`, `POLARIS_SESSION_CTL` | programy účtů |
| `POLARIS_ACCOUNTS_SOCKET`, `GREETD_SOCK` | čtou je programy účtů (viz `ACCOUNTS.md`) |
| `POLARIS_DEVICE_CONFIG` | jiný soubor než `/var/lib/polaris/device.json` |

Přepínače: `--greeter`, `--windowed`, `--screenshots DIR [--sizes 1920x1080,1500x800] [--scenes a,b]`.

## Vývoj a testy

Z kořene projektu v Git Bash (projekt jen pro čtení, sestaví a spustí vše v `/tmp`):

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src:ro" polaris-dev \
  sh /src/shell/dev/build-and-test.sh test
# snímky všech obrazovek do vlastní složky
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src:ro" -v "<složka>:/out" \
  -e SHOTS=/out polaris-dev sh /src/shell/dev/build-and-test.sh shots
```

`dev/uitest.sh [funkce…]` sestaví a spustí vybrané funkce `tst_ui`.

Simulace pro vývoj: `dev/fake-polaris-launch` (vzorový katalog `dev/sample-catalog.json`),
`dev/fake-polaris-media`, `dev/fake-accounts.py` (skutečný kód služby účtů nad vymyšlenými
uživateli a napodobený greetd), `dev/fake-compositor.py` a `dev/fake-tools/` (přidat na
začátek `PATH`; `systemctl` nic nevypíná, jen zapisuje do logu).

| Test | Co ověřuje |
|---|---|
| `tst_config` | výchozí hodnoty, validace, atomický zápis, neznámé klíče, starý `ui.layout` |
| `tst_ipc` | IPC klient proti falešnému compositoru, ořez, rozmazané okolí |
| `tst_apps` | volání `polaris-launch`, plocha a oblíbené, chyby, URL |
| `tst_system` | parsery nástrojů, chybějící nástroje, QR kód |
| `tst_i18n` | každý řetězec má český překlad, název PolarisOS |
| `tst_ui` | skutečné QML ovládané klávesami a myší: domovská obrazovka (stránky, tažení, kolečko), dostupnost všech položek a žádné oříznutí v několika velikostech, poděkování jen v Systému, nastavení, účty, media servery, přihlášení, PIN, průvodce |
| `tst_keyboard` | `polaris-keyboard`: volání `wtype`, QML ovládané myší a dotykem, rozložení, jediná instance, zavření při odchodu do shellu |

Celý průchod se skutečnou službou účtů, greetd a compositorem: `../tests/integration/run.sh`.

## Grafika

Tapety, logo, znak, ikona a poděkování jsou z `../branding/out` a jsou součástí binárky.
Poděkování „Built with <3 by Nieuport Labs“ je jen v Nastavení → Systém.

## Stav konfigurace

`ui.wallpaperImage` je cesta k vlastnímu obrázku, má přednost před `ui.wallpaper`. Tapeta je
pozadím domovské obrazovky, když není obrázek titulu. Prázdné `ui.favorites` znamená výchozí
sadu (`default` a nainstalované); poslední aplikaci nelze z plochy odebrat.

## Známá omezení

- Obrazovka přihlášení nemá tlačítko klávesnice jako v maketě: není kam psát; pole, která
  text potřebují, si klávesnici otevřou sama.
- Položka „Klávesnice na obrazovce“ v nabídce účtu píše do aplikace; bez spuštěné aplikace
  jen řekne, že ji nejdřív otevři.
- Rozmazání levého okraje je ověřené jen se softwarovým OpenGL (llvmpipe), ne na grafice Intel.
- Klávesnice nad aplikacemi zakryje spodní část okna (aplikace se nezmenší), takže pole dole není
  při psaní vidět.
- `wtype` posílá znaky se správnou hodnotou, ale s nesprávným fyzickým kódem klávesy: v Chromiu má
  např. každá klávesa `event.code` „Escape“. Textová pole fungují (ověřeno), stránky a hry, které
  čtou fyzické klávesy (možná i přenos GeForce NOW), mohou reagovat špatně. Neověřeno na GeForce NOW.
- Aplikace s `needsSetup` (server bez adresy, `polaris-launch set-url`) shell zatím neumí nastavit.
- Heslo k Wi-Fi se předává `nmcli` jako argument (bez shellu), po dobu připojování je vidět
  v seznamu procesů.
- Párování Bluetooth používá agenta `NoInputNoOutput`; zařízení vyžadující PIN se nespárují.
- Okna běžících aplikací se k aplikacím přiřazují odhadem podle `app_id` a titulku.
- QR kód zvládá adresy do 106 bajtů; delší se zobrazí jen jako text.
- Nezkoušeno na skutečném hardwaru ani s GPU vykreslováním (testy běží softwarovým rendererem).
