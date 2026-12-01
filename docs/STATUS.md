# Stav projektu (1. 12. 2026 ráno)

Hotovo je vše z makety: nové rozhraní, aktivní roh, klávesnice na obrazovce, účty s PINem a volbou prostředí, průvodce prvním nastavením, rozkoukaný obsah z Emby, Jellyfinu a Plexu. Live ISO (2026.12.01) prošlo zkouškou ve virtuálním počítači (`iso/test-vm.py`). Na skutečném hardwaru nic neběželo. Co dál: [ROADMAP.md](ROADMAP.md).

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

## Další kroky
Viz [ROADMAP.md](ROADMAP.md).

## Známá bezpečnostní omezení
- Mobilní ovladač běží po HTTP v LAN (výchozí vypnutý, PIN).
- Heslo Wi-Fi se předává `nmcli` jako argument a je krátce vidět v seznamu procesů.
- udev pravidlo vypíná tlačítko Power i na USB klávesnicích.
- Obrazovka se zatím sama neuspává; jen jeden monitor.
