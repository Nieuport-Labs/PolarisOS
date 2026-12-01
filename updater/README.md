# PolarisOS – aktualizace (`updater/`)

Nainstalovaný systém se aktualizuje v **Nastavení → Aktualizace**. Živý systém se
neaktualizuje, nahrazuje se novým obrazem.

## Vydání

Vydání je **verze balíčku `polaris`** (všechny součásti PolarisOS) spolu se **dnem archivu
Arch Linuxu**. Systém vždy přejde na sadu balíčků, ze které bylo vydání sestaveno; rozbité
závislosti mezi PolarisOS a Archem tak nevznikají. Nevýhoda: opravy z Archu přijdou až s novým
vydáním PolarisOS.

Aktualizace mění jen to, co spravuje pacman. **Domovské složky, účty, sítě ani nastavení
obrazu nepřepisuje**; upravené soubory balíčku v `/etc` pacman ponechá (`.pacnew`).

## Jak vydat novou verzi

1. Zvyšte verzi v `shell/CMakeLists.txt` (a `compositor/meson.build`, `inputd`).
2. `iso/build.ps1` (den archivu: včerejšek, nebo proměnná `SNAPSHOT=RRRR/MM/DD`).
3. Soubory z `iso/out/repo/` nahrajte do vydání na GitHubu se značkou **`repo`** (existující
   nahraďte): `polaris.db`, `polaris.files`, balíček a nakonec `polaris-release.json`.

## Bezpečnost a omezení

- Balíček **není podepsaný** (`SigLevel = Optional TrustAll` jen pro repozitář `polaris`):
  důvěřuje se spojení HTTPS a účtu na GitHubu. Podepisování vyžaduje klíč, který bude držet
  vydavatel.
- Starší vydání se nenainstaluje. Selže-li stahování, zůstane původní sada balíčků.
  Návrat po nepovedené instalaci (snapshoty disku) zatím není.
- Správce spouští jen službu `polaris-update.service` (pravidlo polkitu); aplikace z Flathubu
  si aktualizuje každý účet sám.

```
polaris-update status | check | start | apps
```
