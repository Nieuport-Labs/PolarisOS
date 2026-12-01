# Live ISO PolarisOS

Obraz se nekopíruje do RAM (médium musí zůstat zapojené). Instalované aplikace se ukládají do
paměti (nejvýš 75 % RAM) s komprimovaným swapem zram.

Systém běží z média, **na disky nic nezapisuje** a po vypnutí zapomene všechna nastavení,
**včetně účtů**. Na disk se instaluje z běžícího systému
(`../installer/README.md`).

## První spuštění
greetd spustí přihlašovací obrazovku (`polaris-greeter-session`, uživatel `greeter`). Žádný
účet ještě není, proto se otevře průvodce: jazyk, obraz, síť a první účet (správce). Po jeho
vytvoření se účet přihlásí a průvodce pokračuje v jeho relaci (aplikace, prohlížeč, ovládání,
media server). Odhlášení a přepnutí účtu vedou zpět na výběr účtu.

Zapomene-li jediný správce PIN, pomůže jen root (místní konzole):
`echo '{"op":"set_pin","id":"JMÉNO","pin":null}' | polaris-accounts request`.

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
`test-vm.py <iso> <složka>` nabootuje ISO v QEMU, zkontroluje služby, projde začátek
průvodce, vytvoří účet přes službu účtů (jako root), přihlásí se PINem, přeskočí zbytek
průvodce, projde domovskou obrazovku, spustí aplikaci, vyvolá přehled z aktivního rohu a
odhlásí se; průběžně ukládá snímky.

Instalaci na prázdný virtuální disk, start z něj a aktualizaci zkouší (jako root, s KVM):

```sh
python3 test-install.py <iso> <výstupní složka> bios|uefi [repozitář z make-test-update.sh]
```

## Ovládání v okně QEMU
Šipky, Enter, Esc; myš funguje. Domů je klávesa **Menu** (kontextová nabídka); klávesu Windows
si obvykle nechá hostitel. Ctrl+Alt+G uvolní zachycenou klávesnici a myš, Ctrl+Alt+F celá obrazovka.

## Co v ISO zatím chybí
Instalace vedle jiného systému, proprietární ovladač NVIDIA, podpisy balíčků. Brave se stahuje z nastavení.
Účet `root` nemá heslo (jen místní konzole, žádné SSH), proto ISO slouží jen k vyzkoušení.
