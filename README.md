<p align="center"><img src="branding/out/banner.png" alt="PolarisOS" width="720"></p>

# PolarisOS

Lehký TV systém postavený na Linuxu (Arch/CachyOS): po zapnutí naběhne rovnou televizní rozhraní se streamovacími službami.

**Stav: ve vývoji. Existuje live ISO na vyzkoušení ([iso/README.md](iso/README.md)), instalátor zatím ne.** Přehled v [docs/STATUS.md](docs/STATUS.md).

<p align="center"><img src="shell/screenshots/home-1920x1080.png" alt="Domovská obrazovka" width="720"></p>

## Co má umět
- **Ořez okrajů**: celý obraz včetně prohlížeče a videa se zmenší dovnitř o libovolný počet pixelů z každé strany; okolí černé, barevné nebo rozmazané.
- Domovská obrazovka s rozkoukaným obsahem z Jellyfin, Emby a Plexu a řadou aplikací.
- Účty: přihlašovací obrazovka s PINem, průvodce prvním nastavením, dětské účty.
- Streamovací služby jako lehké webové aplikace s vypínatelným blokováním reklam, vlastní TV Store a Bazaar.
- Z každé aplikace se dá odejít jen myší (aktivní roh) a nad každou otevřít klávesnici na obrazovce.
- Ovládání klávesnicí, air mouse, gamepadem a mobilem; TV ovladač přes CEC jako experimentální funkce (výchozí vypnuto).

## Vlastní aplikace
Vestavěné i vlastní aplikace jsou balíčky ve stejném formátu, viz [docs/PLUGINS.md](docs/PLUGINS.md).

## Struktura
| Adresář | Obsah |
|---|---|
| `compositor/` | Wayland compositor s ořezem okrajů |
| `shell/` | TV rozhraní (Qt6/QML) |
| `webapps/` | spouštění aplikací a katalog služeb |
| `inputd/` | gamepad, mobilní ovladač, CEC |
| `accounts/` | účty a přihlášení |
| `media/` | rozkoukaný obsah z media serverů |
| `iso/` | instalační obraz |
| `branding/` | logo a grafika |
| `design/` | klikatelný návrh rozhraní |
| `docs/` | rozhraní mezi komponentami, [balíčky aplikací](docs/PLUGINS.md), [co dál](docs/ROADMAP.md) |

<sub>Built with &lt;3 by Nieuport Labs</sub>
