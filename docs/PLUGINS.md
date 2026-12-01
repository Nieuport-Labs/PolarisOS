# Balíčky aplikací pro PolarisOS

Každá aplikace v PolarisOS je **balíček**: složka s manifestem a případně pár soubory vedle něj.
Vestavěné aplikace (Netflix, YouTube, Steam…) jsou v úplně stejném formátu jako ty tvoje,
takže se dají použít jako vzor (`webapps/apps/`, po instalaci `/usr/share/polaris/apps/`).

```
moje-tv/                 ← při instalaci se složka pojmenuje podle "id"
  polaris-app.json       ← povinný manifest
  icon.svg               ← volitelná ikona
  tv.css                 ← volitelné úpravy vzhledu webu
  tv.js                  ← volitelný skript (např. ovládání ovladačem)
```

## Rychlý start

```sh
polaris-launch plugin new moje-tv --name "Moje TV" --url https://tv.example.org
polaris-launch plugin validate moje-tv
polaris-launch plugin install moje-tv
```

Aplikace se hned objeví v rozhraní. Úpravy: změň soubory a nainstaluj znovu s `--replace`.
Při vývoji můžeš místo instalace složku jen odkázat
(`ln -s "$PWD/moje-tv" ~/.local/share/polaris/apps/moje-tv`); změny se projeví při dalším spuštění.

Sdílení:

```sh
polaris-launch plugin pack moje-tv        # vytvoří moje-tv-1.0.0.polarisapp.zip
polaris-launch plugin install moje-tv-1.0.0.polarisapp.zip
```

Odebrání: `polaris-launch remove moje-tv`. Pokud balíček přepsal vestavěnou aplikaci,
vrátí se původní.

Úplně bez příkazové řádky jde přidat obyčejný web v rozhraní (Store → Přidat vlastní);
vznikne tím stejný balíček.

## Manifest `polaris-app.json`

```json
{
  "schema": 1,
  "id": "moje-tv",
  "version": "1.0.0",
  "name": "Moje TV",
  "kind": "web",
  "category": "video",
  "color": "#1f4d2b",
  "textColor": "#ffffff",
  "icon": "icon.svg",
  "default": true,
  "web": {
    "url": "https://tv.example.org",
    "inputMode": "pointer",
    "styles": ["tv.css"],
    "scripts": ["tv.js"]
  }
}
```

| Pole | Povinné | Význam |
|---|---|---|
| `schema` | ano | vždy `1` |
| `id` | ano | `a-z 0-9 - _`, nejvýše 64 znaků; vyhrazeno: `list recent add remove install uninstall set-url help plugin shell` |
| `version` | ano | text, např. `1.0.0` |
| `name` | ano | zobrazený název |
| `kind` | ano | `web`, `flatpak` nebo `native`; k němu stejnojmenná sekce |
| `category` | | `video music games tools custom` (výchozí `custom`) |
| `family` | | společný název balíčků téže služby (webová a nativní verze); Store ukáže jednu dlaždici a ostatní nabídne v jejích podrobnostech |
| `color`, `textColor` | | barvy dlaždice `#rrggbb` |
| `icon` | | soubor v balíčku (`svg png jpg webp ico`, do 1 MB) |
| `tile` | | `light` = `icon` je logo (obvykle na šířku) a dlaždice je bílá; `color` nebo bez pole = dlaždice v barvě `color` s ikonou uprostřed. Bez ikony se vždy vypíše název na barevné dlaždici |
| `default` | | `true` = po instalaci na domovské obrazovce |
| `order` | | číslo pro řazení (menší dřív) |
| `description`, `author`, `homepage` | | informační text |

Neznámá pole se ignorují.

SVG kreslí QtSvg, který umí jen část formátu (SVG Tiny): logo si prohlédněte v rozhraní, nebo
ho dodejte jako PNG. Loga dodávaná se systémem (`webapps/apps/*/logo.svg`) pocházejí z
Wikimedia Commons a jsou to ochranné známky svých vlastníků, viz `design/logos/README.md`.

### `web`
| Pole | Význam |
|---|---|
| `url` | adresa `http(s)://`; smí být prázdná jen s `configurableUrl` |
| `configurableUrl` | `true` = adresu serveru zadá uživatel (Jellyfin, Emby…) |
| `inputMode` | `pointer` (virtuální kurzor a navigace šipkami, výchozí), `dpad` (web šipky umí sám), `native` (gamepad patří webu) |
| `userAgent` | vlastní identifikace prohlížeče (např. pro TV rozhraní) |
| `spatialNav` | `false` vypne navigaci šipkami od PolarisOS |
| `backKey` | `false` vypne „zpět“ na klávese Esc |
| `codecs` | `auto` (podle grafiky), `h264`, `all` |
| `mode` | `browser` = okno s lištou prohlížeče místo režimu na celou obrazovku |
| `styles`, `scripts` | seznamy souborů (nejvýše 8, každý do 256 kB) |

Skripty a styly se vloží jen na server z `url` a jeho subdomény, po načtení stránky,
v odděleném prostředí rozšíření (vidí DOM, nevidí proměnné stránky).

### `flatpak`
`{"appId": "org.videolan.VLC"}` – ID z Flathubu. Uživatel ji nainstaluje z rozhraní. Pole
`remote` volí jiný známý repozitář (`GeForceNOW`; vlastní adresu balíček zadat nemůže),
`appIds` doplňuje třídy oken, které se od ID liší.

### `native`
`{"command": ["steam", "steam://open/bigpicture"], "package": "steam", "appIds": ["steam"]}`
– program a parametry (bez shellu), systémový balíček pro nápovědu a identifikátory oken,
které programu patří.

## Bezpečnost
Balíček se skripty, styly nebo typu `native` dostane víc moci než obyčejná záložka:
skript na webu streamovací služby vidí tvoje přihlášení a `native` spustí libovolný program.
Takový balíček se nainstaluje jen s `--trust`; instalátor předtím vypíše, co bude smět.
Instaluj jen balíčky od lidí, kterým věříš, a před `--trust` si je přečti.
Balíčky se zatím nepodepisují a PolarisOS je sám nestahuje.
