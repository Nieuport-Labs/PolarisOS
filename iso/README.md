# Live ISO PolarisOS

Systém běží z média, **na disky nic nezapisuje** a po vypnutí zapomene všechna nastavení.
Instalátor zatím není.

## Sestavení (Windows s Docker Desktopem)
```powershell
.\iso\build.ps1
```
Výsledek je v `iso/out/`. Kontejner je privilegovaný, protože to `mkarchiso` vyžaduje;
projekt dostane jen pro čtení. Stáhne balíčky Archu a uBlock Origin Lite (pevná verze,
ověřený SHA-256 v `build-in-container.sh`).

## Zkouška ve virtuálním počítači

### QEMU ve WSL2 (Ubuntu), okno se zobrazí na ploše Windows
```sh
sudo apt install qemu-system-x86 qemu-system-gui libarchive-tools
sh iso/run-vm.sh
```

### VirtualBox
Nový počítač: typ Linux / Arch Linux (64-bit), 4 GB RAM, 4 procesory, grafika VMSVGA,
128 MB grafické paměti, jako CD vyber ISO.

Ve virtuálním počítači se obraz kreslí v procesoru (`polaris-session`), takže je pomalejší,
hlavně video. Parametr jádra `polaris.gl` zapne grafickou akceleraci virtuálu.

## Automatická zkouška
`test-vm.py <iso> <složka>` nabootuje ISO v QEMU, zkontroluje služby a uloží snímky.

## Ovládání v okně QEMU
Šipky, Enter, Esc; myš funguje. Domů je klávesa **Menu** (kontextová nabídka); klávesu Windows
si obvykle nechá hostitel. Ctrl+Alt+G uvolní zachycenou klávesnici a myš, Ctrl+Alt+F celá obrazovka.

## Co v ISO zatím chybí
Instalátor, Steam (repozitář multilib), Brave, repozitář Flathub (Bazaar ho potřebuje přidat),
proprietární ovladač NVIDIA, úvodní obrazovka při startu, aktualizace systému.
Účet `root` nemá heslo (jen místní konzole, žádné SSH), proto ISO slouží jen k vyzkoušení.
