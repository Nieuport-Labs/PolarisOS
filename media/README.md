# PolarisOS – rozkoukaný obsah (`media/`)

`polaris-media` (Python 3, jen stdlib) stahuje „Pokračovat ve sledování“ ze serverů Emby,
Jellyfin a Plex. Příkazy, JSON, bezpečnost a omezení popisuje `../docs/MEDIA.md`.

## Instalace

```sh
make install DESTDIR="$pkgdir"        # PREFIX=/usr
```

| Cíl | Obsah |
|---|---|
| `/usr/bin/polaris-media` | program |
| `/usr/share/polaris/media/lib/` | knihovna |

Potřebuje `python` a `ca-certificates`; `play` navíc nainstalovanou komponentu `webapps/`.

## Rychlé vyzkoušení

```sh
bin/polaris-media connect https://server.example      # zeptá se na jméno a heslo (bez zobrazení)
bin/polaris-media continue --json
bin/polaris-media refresh
bin/polaris-media remove emby-1                       # odhlásí a vše smaže
```

Plex: `bin/polaris-media plex-link`.

## Uspořádání

| Soubor v `lib/polaris_media/` | Co dělá |
|---|---|
| `cli.py` | příkazy |
| `accounts.py` | přidání, přihlášení, odebrání |
| `mediabrowser.py`, `plex.py` | rozhraní serverů |
| `net.py` | HTTP s limity |
| `store.py` | nastavení, tokeny, mezipaměť |
| `refresh.py`, `background.py`, `feed.py` | obnovení a sloučený seznam |
| `play.py` | otevření titulu |

## Testy

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src:ro" polaris-dev sh -c \
  'cp -r /src/media /src/webapps /tmp/ && cd /tmp/media && python -m pytest -q -p no:cacheprovider tests'
```

(spouští se z kořene projektu). Testy běží proti napodobeninám v `tests/fake_servers.py`, které
vycházejí z dokumentace (a u Plexu i z knihovny python-plexapi); **skutečné servery testy
nepoužívají**. `play` se zkouší se skutečnou knihovnou spouštěče, ale s falešným prohlížečem a
compositorem.

Zdroje k API: developer.plex.tv/pms, forums.plex.tv/t/authenticating-with-plex/609370,
dev.emby.media/doc/restapi, zdrojové kódy `jellyfin/jellyfin` (`ItemsController`,
`UserController`) a gist člena týmu Jellyfin o autorizační hlavičce
(gist.github.com/nielsvanvelzen/ea047d9028f676185832e51ffaf12a6f). Cestu
`/hubs/continueWatching/items` a `/photo/:/transcode` se v oficiální dokumentaci Plexu
nepodařilo dohledat; vycházejí z python-plexapi.
