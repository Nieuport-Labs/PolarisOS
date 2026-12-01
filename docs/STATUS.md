# Stav projektu (1. 12. 2026)

Od pozastavení přibylo: balíčky aplikací (`PLUGINS.md`), pevná `app_id` oken, zadání adresy serveru v rozhraní, integrační test (`tests/integration/run.sh`, prošel) a live ISO (`iso/`, nabootované ve virtuálním počítači v QEMU, kontroly prošly). Kroky 1–3 níže jsou z velké části hotové; zbývá instalátor, Flathub, Steam, Brave a test na hardwaru.

## Hotovo a ověřeno v kontejneru `polaris-dev` (bez skutečného hardwaru)
| Část | Testy |
|---|---|
| compositor | 113/113 (headless, kontrola ořezu na snímcích) |
| shell | 7/7 testovacích programů včetně UI testu |
| webapps | pytest 83 prošlo, 3 přeskočeny; node 17/17 |
| inputd | 162/162 |
| accounts | pytest 324; integrace se skutečným `useradd`, PAM a greetd 90 kontrol |
| media | pytest 104 (napodobené servery) |
| integrace | `tests/integration/run.sh`: aplikace, ořez, klávesnice; průvodce, první účet, přihlášení, media server |

Podrobnosti a omezení jsou v `README.md` jednotlivých částí.

## Další kroky v pořadí
1. **Integrace**
   - Sladit `app_id` oken webových aplikací mezi `webapps`, `inputd` a `shell` (teď se odhaduje); webapps přešel na `--kiosk`, takže je to potřeba ověřit.
   - Virtuální kurzor v rozšíření se přepíná podržením Enteru 0,7 s nebo F2: `inputd` musí posílat skutečný stisk a puštění.
      - Hlášky `polaris-launch` jsou jen česky, v anglickém rozhraní se zobrazí česky.
   - `shell` má znovu načítat `polaris-remote.json` (PIN se mění).
2. **Doplnit `INTERFACES.md`**: `ui.wallpaperImage`; prázdné `ui.favorites` = výchozí aplikace; `set-url`, `needsSetup`, nová pole manifestů, `webapps.json`; politiky v `/etc/{chromium,brave}`; `inner` a pole události `state`; okna jsou „maximized“; pravidlo pozastavení gamepadu.
3. **ISO** (nezačato): archiso, instalátor, autologin, služba `polaris-inputd`, Brave, Widevine, stažení uBlock Origin Lite s kontrolou součtu (`UBOL=`), písma Outfit a Manrope, otevření portu ovladače ve firewallu.
4. **Test na hardwaru**: Intel/AMD/NVIDIA (DRM), VA-API video, DRM služby, uBlock Origin Lite a Brave (neověřeno vůbec), Wi-Fi/Bluetooth/zvuk se skutečnými nástroji, gamepad, mobil, CEC.

## Redesign podle makety (hotovo ve zdrojích)
Ověřeno jen v kontejneru `polaris-dev`; **ISO se nesestavovalo a ve virtuálním počítači
nezkoušelo** (`iso/test-vm.py` je upravený na nový postup, ale nespuštěný).

- Domovská obrazovka s hrdinou a řadami, postranní nabídka, tlačítko účtu a napájení,
  nastavení s účty, media servery a systémem, bílé dlaždice s logy, poděkování jen v Systému.
- Přihlašovací obrazovka (`polaris-shell --greeter`) a průvodce prvním nastavením.
- `device.json` (ořez, okolí, jazyk) v compositoru, shellu i službě účtů.
- ISO: instalace `accounts` a `media`, odstraněný uživatel `polaris` a jeho automatické
  přihlášení, `qt6-imageformats`.

Rozhodnutí: rozložení klávesnice a časové pásmo se nenastavují (řádky vynechány); řádek
„Aktualizace“ z makety vynechán (aktualizace nejsou); jazyk zařízení je nový klíč
`language` v `device.json`; kategorie Napájení, Jazyk a Experimentální se sloučily do
Systému a Ovladačů; logo na bílé dlaždici zapíná pole `tile` v manifestu.

Neověřeno: běh pod systemd a logind, `polaris-session-ctl` naostro, polkit, greetd na
skutečném terminálu, skutečná grafika (Skylake), dotyk, skutečné media servery.

## Původní zadání redesignu
- Jedno rozložení (Kino), Panel jako výsuvné menu po přechodu na ikonu vlevo nahoře; vedle ní jen „Domů“.
- Vpravo nahoře nastavení (samostatná obrazovka, ikona ozubeného kola), účet (avatar a jméno) a napájení.
- Zaoblené tvary, bílé dlaždice aplikací s logy (`design/logos/`), rozplývání a rozmazání řad u levého okraje.
- Podpis Nieuport Labs jen v Nastavení → Systém; odstranit i z domovské obrazovky, bočního panelu, tapet a úvodní obrazovky.
- Hlavní plocha: rozkoukaný obsah z Jellyfin, Emby, Plex (API); bez serveru naposledy použitá aplikace.
- **Účty:** přihlašovací obrazovka s výběrem účtu a volitelným PINem, přepnutí účtu a odhlášení v nabídce napájení, správa v Nastavení → Účty. Návrh: každý účet je samostatný uživatel Linuxu (vlastní aplikace, přihlášení do služeb a vzhled); ořez a síť společné pro zařízení (dnes jsou v uživatelské konfiguraci, nutná změna `INTERFACES.md`); přihlášení přes greetd s vlastní obrazovkou.

### Doplnění zadání (v maketě)
- **Hotovo ve zdrojích** (ověřeno jen v kontejneru, ISO se znovu nesestavovalo): aktivní roh s přehledem aplikací a klávesnice `polaris-keyboard` nad aplikacemi.
- **Chyba v současném ISO:** jen s myší nejde odejít z aplikace (GeForce NOW). Řešení: aktivní roh (po chvíli otevře spuštěné aplikace se zavřením, Domů a klávesnicí); musí ho obsloužit compositor nad všemi okny i při zachyceném kurzoru; roh jde změnit nebo vypnout.
- Profil a napájení jsou jedno tlačítko.
- Klávesnice na obrazovce jde vyvolat odkudkoli, i nad aplikacemi (překryvná vrstva, psaní přes virtual-keyboard).
- Přihlašovací obrazovka nabízí volbu prostředí z `/usr/share/wayland-sessions` (ořez funguje jen v PolarisOS).
- Průvodce prvním nastavením: jazyk a klávesnice, ořez, síť, účet, aplikace, prohlížeč a adblock, ovládání, vlastní media server.
- Řady (aplikace, rozkoukané) jdou posouvat tažením myší nebo prstem a kolečkem; tažení nesmí položku spustit.
- Hlavní obrazovka je ve výchozím stavu celá pro hrdinu (náhled přes pozadí); dole vykukují jen vršky první řady a vpravo je ukazatel pozice. Šipkou dolů, kolečkem nebo tažením se sjede na řady: nejdřív Pokračovat ve sledování, pod ním Aplikace (rozhodnutí uživatele); bez rozkoukaného obsahu jen Aplikace.

## Známá bezpečnostní omezení
- Mobilní ovladač běží po HTTP v LAN (výchozí vypnutý, PIN).
- Heslo Wi-Fi se předává `nmcli` jako argument a je krátce vidět v seznamu procesů.
- udev pravidlo vypíná tlačítko Power i na USB klávesnicích.
- Obrazovka se zatím sama neuspává; jen jeden monitor.
