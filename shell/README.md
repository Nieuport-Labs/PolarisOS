# polaris-shell – domovská obrazovka PolarisOS

Dva programy: `polaris-shell` a klávesnice nad aplikacemi `polaris-keyboard` (níže).

Qt 6 (C++ a QML). Domovská obrazovka ve dvou rozloženích (`kino`, `panel`), nastavení, Store,
přepínač aplikací, rychlé nastavení a klávesnice na obrazovce. Vše se ovládá šipkami, OK (Enter)
a Zpět (Esc), funguje i myš. Wayland `app_id` je `polaris-shell`. Čeština je výchozí, druhý jazyk
je angličtina. Rozhraní popisuje `../docs/INTERFACES.md`.

## Sestavení a instalace

Závislosti: `qt6-base`, `qt6-declarative`, `qt6-svg`, `qt6-wayland` (běh pod Waylandem),
`layer-shell-qt`, CMake, Ninja. Za běhu potřebuje klávesnice program `wtype`.
Při sestavení je potřeba grafika z `../branding/out` (jinou cestu nastaví `-DPOLARIS_BRANDING_DIR=`).

```sh
cmake -S shell -B /tmp/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr
cmake --build /tmp/build
DESTDIR="$DESTDIR" cmake --install /tmp/build
```

Instaluje `/usr/bin/polaris-shell`, `/usr/bin/polaris-keyboard`, `.desktop` soubor, ikonu a tapety do
`/usr/share/polaris/shell/wallpapers`. QML, překlady i grafika jsou zároveň součástí binárky.

Za běhu se volají `polaris-keyboard`, `wtype`, `polaris-launch`, `nmcli`, `bluetoothctl`, `wpctl`, `systemctl` a `flatpak`
(jen záložní spuštění Bazaaru). Chybějící nástroj zobrazí srozumitelnou hlášku, shell nespadne.
Písma se vybírají z nainstalovaných: Outfit a Manrope (podle návrhu), jinak Inter, Adwaita Sans,
Noto Sans. Do obrazu systému doporučujeme Outfit a Manrope přidat.

## Ovládání

| Klávesa | Účinek |
|---|---|
| šipky | prostorový pohyb; opačná šipka se vrací na předchozí položku |
| Enter / mezerník | vybrat |
| podržení Enter (0,6 s), pravé tlačítko | nabídka dlaždice (přesunout, odebrat, …) |
| Esc | zpět; na domovské obrazovce na výchozí položku |
| Menu, událost `menu` | rychlé nastavení |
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

Přepínače: `--windowed`, `--screenshots DIR [--sizes 1920x1080,1500x800] [--scenes a,b]`.

## Vývoj a testy

Z kořene projektu v Git Bash (sestaví v `/tmp`, spustí testy a vyrobí snímky do `shell/screenshots`):

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src" polaris-dev \
  sh /src/shell/dev/build-and-test.sh          # all | test | shots
```

`dev/dtest.sh <test> [funkce]` slouží k rychlému opakování v běžícím
kontejneru se zdroji v `/src`.

Simulace pro vývoj: `dev/fake-polaris-launch` (vzorový katalog `dev/sample-catalog.json`),
`dev/fake-compositor.py` (IPC socket, události `home` a `menu` ze vstupu) a `dev/fake-tools/`
(přidat na začátek `PATH`). `fake-tools/systemctl` nic nevypíná, jen zapisuje do logu.

| Test | Co ověřuje |
|---|---|
| `tst_config` | výchozí hodnoty, validace, atomický zápis, neznámé klíče |
| `tst_ipc` | IPC klient proti falešnému compositoru, ořez, rozmazané okolí |
| `tst_apps` | volání `polaris-launch`, plocha a oblíbené, chyby, URL |
| `tst_system` | parsery nástrojů, chybějící nástroje, QR kód |
| `tst_i18n` | každý řetězec má český překlad, název PolarisOS |
| `tst_ui` | skutečné QML ovládané klávesami: dostupnost všech položek a žádné oříznutí v několika velikostech, jediný poděkovací řádek, průvodce, Store, klávesnice, myš, přehled z aktivního rohu a nastavení rohu |
| `tst_keyboard` | `polaris-keyboard`: volání `wtype`, QML ovládané myší a dotykem, rozložení, jediná instance, zavření při odchodu do shellu |

## Grafika

Tapety, logo, ikona a poděkování jsou z `../branding/out`. Tapety se při sestavení kopírují
bez vypáleného řádku „Built with <3 by Nieuport Labs“ (`cmake/StripCredit.cmake`). Shell tento
řádek (`credit.svg`) kreslí sám do vyhrazeného pruhu dole, takže ho nezakryje obsah, je vidět i na
vlastní tapetě a na obrazovce je právě jednou. Změní-li se v `generate.py` zápis poděkování,
sestavení skončí chybou, aby se řádek nezdvojil.

## Stav konfigurace

Oproti kontraktu přibyl klíč `ui.wallpaperImage` (cesta k vlastnímu obrázku, má přednost před
`ui.wallpaper`). Prázdné `ui.favorites` znamená výchozí sadu (`default` a nainstalované); poslední
aplikaci nelze z plochy odebrat.

## Známá omezení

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
