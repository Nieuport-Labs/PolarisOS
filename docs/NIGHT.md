# Noční dokončení (1. 12. 2026) – pracovní plán

Zadání uživatele: do rána dokončit vše z makety `design/polarisos-redesign.html` a `STATUS.md`,
při vyčerpání limitu počkat a pokračovat; potom připravit návrhy, co dopracovat, co jde přidat
a co chybí k plnohodnotné distribuci. Uživatel spí, na nic se neptat; rozhodnutí zapsat.

## Pořadí
- [x] 1. Agent: aktivní roh + klávesnice (compositor, shell, iso závislosti, integrační test)
- [x] 2. Agent: účty a přihlašování (`accounts/`, `docs/ACCOUNTS.md`)
- [x] 3. Agent: rozkoukaný obsah (`media/`, `docs/MEDIA.md`); veřejný Emby server jen bez přihlášení
- [x] 4. Po 1–3 ověřit testy vlastním spuštěním a commitnout
- [x] 5. Agent: nové rozhraní v `shell/` (domů, panel, nastavení, loga, tažení, přihlašovací obrazovka, průvodce, media)
- [ ] 6. Integrace do ISO (`iso/`, `docs/INTERFACES.md`), integrační test
- [ ] 7. ISO build (privilegovaný kontejner – uživatel to dříve nechal na mně), zkouška ve VM (`iso/test-vm.py` ve WSL)
- [ ] 8. Commit + push, `docs/STATUS.md`, návrhy v `docs/ROADMAP.md` a stránka pro uživatele

## Známé otevřené body z noci (do ROADMAP)
- Compositor: ve 2 z asi 14 celých testovacích běhů nezareagoval 10 s na SIGTERM; nereprodukováno, příčina neznámá.
- `wtype` posílá správné znaky, ale špatný fyzický kód klávesy (může vadit hrám a GeForce NOW); náhradou by byl vlastní virtual-keyboard klient.
- Klávesnice na obrazovce zakrývá spodek aplikace a neovládá se šipkami; dotyk netestovaný.
