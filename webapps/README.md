# PolarisOS – webové aplikace (`webapps/`)

`polaris-launch` (Python 3, jen stdlib), katalog aplikací, politiky prohlížečů a MV3
rozšíření „PolarisOS“ pro ovládání dálkovým ovladačem. Závazné rozhraní je v
`../docs/INTERFACES.md`.

Loga v `apps/<id>/logo.svg` (pole `icon` a `tile`) jsou z Wikimedia Commons a jsou to
ochranné známky svých vlastníků; před zveřejněním viz `../design/logos/README.md`.

## Instalace

```sh
make install DESTDIR="$pkgdir"                                  # PREFIX=/usr, SYSCONFDIR=/etc
make install DESTDIR="$pkgdir" UBOL=/cesta/k/rozbalenemu/uBOL   # včetně blokovače reklam
```

| Cíl | Obsah |
|---|---|
| `/usr/bin/polaris-launch` | spouštěč |
| `/usr/share/polaris/webapps/{lib,extension,ubol}` | knihovna, rozšíření, volitelně uBlock Origin Lite |
| `/usr/share/polaris/apps/` | balíčky aplikací (formát `docs/PLUGINS.md`) |
| `/etc/chromium/policies/managed/polaris.json` | politiky Chromia |
| `/etc/brave/policies/managed/polaris.json` | politiky Brave |

Politiky platí pro všechny profily v systému. `make check` spustí testy.

## Balíčky pro ISO

| Zdroj | Balíček | K čemu |
|---|---|---|
| Arch `extra` | `python` | spouštěč |
| Arch `extra` | `chromium` | záložní prohlížeč |
| Arch `extra` | `libva-utils` | `vainfo`; podle něj se rozhoduje o AV1/VP9 |
| Arch `extra` | `intel-media-driver` | VA-API Intel (Skylake) |
| Arch `extra` | `mesa` | VA-API AMD |
| Arch `extra` | `libva-nvidia-driver` | VA-API NVIDIA (jen obraz pro NVIDII) |
| Arch `extra` | `flatpak`, `moonlight-qt`, `bazaar`, `noto-fonts` | aplikace |
| Arch `multilib` | `steam` | Steam Big Picture |
| CachyOS repo `cachyos` (na čistém Archu AUR) | `brave-bin` | preferovaný prohlížeč |
| není v repozitářích | uBlock Origin Lite | viz níže |
| Flathub, až za běhu | Steam Link, Jellyfin, Emby Theater, Plex, Spotify | `polaris-launch install <id>` |
| repozitář NVIDIE, až za běhu | GeForce NOW | `polaris-launch install geforcenow` |

**uBlock Origin Lite (GPL-3.0):** sestavení ISO má stáhnout konkrétní vydání pro Chromium z
`github.com/uBlockOrigin/uBOL-home`, ověřit kontrolní součet, rozbalit a předat jako `UBOL=`.
Balíček `ublock-origin` v `extra` je MV2 verze a v současném Chromiu ji nepoužíváme. V AUR
existuje `chromium-extension-ublock-origin-lite`; podle popisu balí rozšíření pro systémovou
instalaci, takže by nešlo vypínat po spuštěních (neověřeno).

**Widevine (Netflix, Disney+, Spotify…):** knihovnu na ISO nedávejte, není volně šiřitelná.

- Chromium z Archu má registrovanou komponentu „Widevine Content Decryption Module“ (ověřeno
  na 158 bez sítě). Prohlížeč ji stahuje sám přes component updater, proto spouštěč nikdy
  nepoužívá `--disable-component-update`. Po prvním stažení může být nutné aplikaci zavřít
  a spustit znovu. Stažení a přehrávání ověřeno nebylo.
- Brave: stahuje ji po souhlasu; spouštěč do nového profilu zapíše
  `brave.widevine_opted_in: true` (existující volbu nepřepisuje). Neověřeno na živém Brave.
- Záloha, kdyby stahování nefungovalo: AUR `chromium-widevine` (neověřeno).
- Každá aplikace má vlastní profil, takže se komponenta stahuje do každého zvlášť.

## `polaris-launch`

```
polaris-launch <id>                      spustí, nebo aktivuje běžící
polaris-launch list --json
polaris-launch recent --json
polaris-launch add --name N --url U [--color '#rrggbb']     vypíše nové id
polaris-launch remove <id>               vlastní aplikace i s profilem; jen když neběží
polaris-launch set-url <id> --url U      adresa vlastního serveru (--url '' vrátí výchozí)
polaris-launch install|uninstall <id>    jen Flatpak (--user)
polaris-launch engine status --json      stav staženého prohlížeče
polaris-launch engine install brave      stáhne nebo aktualizuje Brave do domovské složky
polaris-launch engine uninstall brave    odebere ho, profily zůstanou
```

- Jedna instance: zámek pro každé id, PID a session v `$XDG_RUNTIME_DIR/polaris-launch/`,
  okno se hledá přes IPC compositoru (PID/session/potomek, u Flatpaku a nativních i `app_id`).
- Nativní aplikace z balíčků instalovat neumí (vyžadovalo by root).
- `add` stáhne ikonu webu: jen http(s), celkem nejvýš asi 10 s, ikona do 1 MiB, jen rastrové
  formáty (ne SVG); veřejný web nesmí přesměrovat do místní sítě. Neúspěch nevadí.
- Výstup prohlížeče: `$XDG_STATE_HOME/polaris/logs/<id>.log`.

### Rozšíření manifestu (nad rámec INTERFACES.md)

| Pole | Význam |
|---|---|
| `order` | pořadí v seznamu |
| `web.spatialNav` | `false` = web má vlastní TV rozhraní (YouTube) nebo ho nerušit (GeForce NOW) |
| `web.backKey` | `false` = Escape nikdy nedělá „zpět“ |
| `web.codecs` | `auto` (blokovat AV1/VP9 bez HW dekódování podle `vainfo`), `h264`, `all` |
| `web.mode` | `browser` = běžné okno s lištou místo kiosku |
| `web.configurableUrl` | adresu lze změnit přes `set-url`; prázdná `url` = `needsSetup: true` |
| `native.appIds`, `flatpak.appIds` | další `app_id` pro rozpoznání okna |

Uživatelské adresy serverů: `$XDG_CONFIG_HOME/polaris/webapps.json`.

Vlastní servery: `emby` a `plex` mají hostovaného webového klienta (lze přepsat), `jellyfin`
(web) vyžaduje `set-url`. Flatpakové varianty si server nastaví samy a na slabém GPU jsou
nejspíš lepší volba.

## Prohlížeč

Brave, jinak Chromium (`browser.engine`). Profil: `$XDG_DATA_HOME/polaris/profiles/<engine>/<id>`.
Spouští se `--kiosk URL` (ne `--app=`, viz Známé problémy), na Waylandu
`--ozone-platform=wayland`, s `AcceleratedVideoDecodeLinuxGL` a
`AcceleratedVideoDecodeLinuxZeroCopyGL`. Je-li NVIDIA jediné GPU, přidá
`VaapiOnNvidiaGPUs`, `LIBVA_DRIVER_NAME=nvidia`, `NVD_BACKEND=direct`.
`--password-store=basic` znamená, že cookies nejsou chráněné klíčenkou.
`POLARIS_BROWSER_EXTRA_FLAGS` slouží k ladění.

### Blokování reklam

| engine | `adblock` | `adblockProvider` | co se stane |
|---|---|---|---|
| Brave | true | builtin | Shields zapnuté (výchozí stav) |
| Brave | true | ublock | Shields vypnuté, načte se uBOL |
| Brave | false | * | Shields vypnuté, bez uBOL |
| Chromium | true | * | uBOL (Chromium vlastní blokovač nemá); chybí-li, jen varování |
| Chromium | false | * | bez uBOL |

Bez roota: uBOL přes `--load-extension` z kopie v `$XDG_DATA_HOME/polaris/extensions/<id>.ubol`
(Chromium zapisuje indexy pravidel do adresáře rozšíření). Shields se vypínají záznamem
`profile.content_settings.exceptions.braveShields["*,*"] = {"setting": 2}` v profilu (jméno klíče
ověřeno ve zdrojích brave-core, chování na živém Brave ne). Vypnutí Shields vypne i ostatní
ochrany Brave. **Změna nastavení se projeví po zavření a novém spuštění aplikace.**

`--load-extension` bylo odstraněno ze značkového Google Chrome; v Chromiu 158 funguje. U Brave
ověřte.

## Ovládání (rozšíření)

| Klávesa | Chování |
|---|---|
| šipky | prostorová navigace s velkým rámečkem; bez cíle posun stránky |
| Enter | krátce: potvrdit; podržet 0,7 s: virtuální kurzor zap/vyp |
| F2 | virtuální kurzor zap/vyp |
| Escape | opustit textové pole / vypnout kurzor / jinak zpět v historii |

- Přehrávané video přes alespoň 75 % obrazovky si šipky nechá; Enter pauzuje/pokračuje.
- Pokud web klávesu obslouží sám (`preventDefault`), rozšíření nic nedělá. U modálního dialogu
  Escape nedělá „zpět“.
- `inputMode: native` a `spatialNav: false` = rozšíření jen filtruje kodeky.
- Omezení: kliknutí kurzorem je syntetické (neprojeví se CSS `:hover`, neprojde do cizích
  `iframe`); kodeky se nefiltrují ve web workerech; heuristiky nebyly zkoušeny na skutečných
  službách. Náhradou je režim kurzoru v `polaris-inputd`.
- Skylake nemá hardwarové dekódování VP9 ani AV1, proto se vynutí H.264. YouTube pak
  typicky končí na 1080p.

## DRM a rozlišení – poctivě

Na Linuxu je jen softwarový Widevine (L3). 4K nečekejte.

- Netflix: nápověda Netflixu (help.netflix.com/en/node/30081) uvádí pro Linux až 1080p
  v Chrome, Firefoxu, Edge a Opeře; Brave ani Chromium neuvádí a podporu negarantuje. Novější
  neoficiální návody uvádějí 720p.
- Disney+: neoficiální zdroje uvádějí 720p.
- HBO Max, Prime Video, Apple TV, SkyShowtime: limity neověřené, počítejte s nižším
  rozlišením nebo s odmítnutím přehrávání.
- Rozšíření ani úpravy obcházející DRM nebo omezení služeb (např. „Netflix 1080p“) součástí
  nejsou a nic se automaticky neinstaluje. GeForce NOW dostává skutečný linuxový user agent.

## Testy

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src" polaris-dev sh -c \
  'cd /src && python -m pytest -q -p no:cacheprovider tests && node --test tests/js/*.js'
```

`tests/test_chromium.py` řídí skutečné headless Chromium (s `--no-sandbox` jen kvůli Dockeru).
Přeskakované testy:

- Widevine: `docker run --network none -e POLARIS_OFFLINE=1 …` (aby se nic nestahovalo),
- politiky: `--user root`, `make install DESTDIR=/`, pak test spustit jako `dev`,
- skutečný uBOL: `POLARIS_REAL_UBOL=/cesta`.

Test přepínače blokování používá náhradní rozšíření `tests/fixtures/blocker`, ne uBOL.

## Známé problémy a co není ověřeno

- **Prázdné okno při prvním startu:** v headless Chromiu zůstávalo okno po prvním startu
  s čerstvě zkopírovaným blokovačem často na `about:blank`. Zmírnění: URL bez `--app=` a
  `extension/background.js`, který prázdné okno do 7 s znovu nasměruje. Po obojím prošlo 10 z 10
  startů a 3 běhy testů. Přesná příčina není zjištěná; ověřte na hardwaru se skutečným uBOL.
- Neověřeno: Brave (v image není), skutečný uBOL, stažení Widevine a přehrávání DRM, VA-API na
  GPU, Wayland a skutečný compositor (testován falešný socket), skutečný Flatpak a nativní
  aplikace, přihlášení a ovládání na webech služeb, sandbox Chromia.
- YouTube TV s dodaným user agentem se v headless Chromiu 158 načetlo (úvodní obrazovka,
  30. 11. 2026); přehrávání ani přihlášení zkoušeny nebyly a YouTube to může kdykoli změnit.
