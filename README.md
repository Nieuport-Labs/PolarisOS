<p align="center"><img src="branding/out/banner.png" alt="Polaris TV" width="720"></p>

# Polaris TV

Lehký TV systém postavený na Linuxu (Arch/CachyOS): po zapnutí naběhne rovnou televizní rozhraní se streamovacími službami.

**Stav: ve vývoji, zatím nejde nainstalovat.**

## Co má umět
- **Ořez okrajů**: celý obraz včetně prohlížeče a videa se zmenší dovnitř o libovolný počet pixelů z každé strany; okolí černé, barevné nebo rozmazané.
- Domovská obrazovka ve dvou rozloženích (Kino, Panel), přizpůsobitelný vzhled.
- Streamovací služby jako lehké webové aplikace s vypínatelným blokováním reklam, vlastní TV Store a Bazaar.
- Ovládání klávesnicí, air mouse, gamepadem a mobilem; TV ovladač přes CEC jako experimentální funkce (výchozí vypnuto).

## Struktura
| Adresář | Obsah |
|---|---|
| `compositor/` | Wayland compositor s ořezem okrajů |
| `shell/` | TV rozhraní (Qt6/QML) |
| `webapps/` | spouštění aplikací a katalog služeb |
| `inputd/` | gamepad, mobilní ovladač, CEC |
| `iso/` | instalační obraz |
| `branding/` | logo a grafika |
| `design/` | klikatelný návrh rozhraní |
| `docs/` | rozhraní mezi komponentami |

<sub>Built with &lt;3 by Nieuport Labs</sub>
