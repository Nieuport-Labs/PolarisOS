# Stav projektu (pozastaveno 30. 11. 2026)

## Hotovo a ověřeno v kontejneru `polaris-dev` (bez skutečného hardwaru)
| Část | Testy |
|---|---|
| compositor | 79/79 (headless, kontrola ořezu na snímcích) |
| shell | 6/6 testovacích programů včetně UI testu |
| webapps | pytest 68 prošlo, 3 přeskočeny; node 17/17; `make install` |
| inputd | 162/162 |

Podrobnosti a omezení jsou v `README.md` jednotlivých částí.

## Další kroky v pořadí
1. **Integrace**
   - Sladit `app_id` oken webových aplikací mezi `webapps`, `inputd` a `shell` (teď se odhaduje); webapps přešel na `--kiosk`, takže je to potřeba ověřit.
   - Virtuální kurzor v rozšíření se přepíná podržením Enteru 0,7 s nebo F2: `inputd` musí posílat skutečný stisk a puštění.
   - `shell` nemá obrazovku pro adresu serveru (`polaris-launch set-url`, např. web Jellyfin).
   - Hlášky `polaris-launch` jsou jen česky, v anglickém rozhraní se zobrazí česky.
   - `shell` má znovu načítat `polaris-remote.json` (PIN se mění).
2. **Doplnit `INTERFACES.md`**: `ui.wallpaperImage`; prázdné `ui.favorites` = výchozí aplikace; `set-url`, `needsSetup`, nová pole manifestů, `webapps.json`; politiky v `/etc/{chromium,brave}`; `inner` a pole události `state`; okna jsou „maximized“; pravidlo pozastavení gamepadu.
3. **ISO** (nezačato): archiso, instalátor, autologin, služba `polaris-inputd`, Brave, Widevine, stažení uBlock Origin Lite s kontrolou součtu (`UBOL=`), písma Outfit a Manrope, otevření portu ovladače ve firewallu.
4. **Test na hardwaru**: Intel/AMD/NVIDIA (DRM), VA-API video, DRM služby, uBlock Origin Lite a Brave (neověřeno vůbec), Wi-Fi/Bluetooth/zvuk se skutečnými nástroji, gamepad, mobil, CEC.

## Známá bezpečnostní omezení
- Mobilní ovladač běží po HTTP v LAN (výchozí vypnutý, PIN).
- Heslo Wi-Fi se předává `nmcli` jako argument a je krátce vidět v seznamu procesů.
- udev pravidlo vypíná tlačítko Power i na USB klávesnicích.
- Obrazovka se zatím sama neuspává; jen jeden monitor.
