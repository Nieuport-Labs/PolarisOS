# PolarisOS – instalátor (`installer/`)

Z živého systému nainstaluje PolarisOS na disk: **Nastavení → Instalace PolarisOS** (nebo
postranní nabídka → Nainstalovat na disk). Zvolený disk se **celý smaže**; instalace vedle
jiného systému ani ruční dělení disku zatím neexistují. Secure Boot musí být vypnutý.

## Co se stane

1. GPT: 1 MiB pro GRUB (BIOS), 512 MiB EFI oddíl, zbytek ext4.
2. Zkopíruje se nedotčený obraz systému z média (síť není potřeba).
3. Nastaví se `fstab`, initramfs bez `archiso`, nové `machine-id`, **zamkne se účet root**,
   archiv balíčků a repozitář PolarisOS pro aktualizace (`../updater/`).
4. Přenese se nastavení obrazu (ořez) a uložené sítě. **Účty se nepřenášejí**: nainstalovaný
   systém spustí průvodce znovu.
5. GRUB pro BIOS i UEFI (i záložní cesta `EFI/BOOT/BOOTX64.EFI`).

## Které disky se nabídnou

Nikdy médium, ze kterého systém běží (když ho nelze určit, nenabídne se nic), disk
s připojeným oddílem, swapem, RAID, LVM nebo šifrováním, disk jen pro čtení a disk menší než
16 GB. Program spouštěný jako root výběr před smazáním ověří znovu; identifikátor obsahuje
i velikost disku.

## Práva

Rozhraní volá `polaris-install start <id>`; to spustí `polaris-install@<id>.service`. Pravidlo
polkitu dovolí spustit jen tuto službu, a jen správci u televize. Služba běží pouze v živém
systému a po dobu instalace brání uspání a restartu.

```
polaris-install disks --json     disky a proč některý nejde použít
polaris-install status           průběh (JSON)
polaris-install start <id>       spustí službu (správce)
```

## Zkoušky

`make check` zkouší logiku s vymyšleným počítačem. Celou instalaci, start z disku a
aktualizaci zkouší `../iso/test-install.py` ve virtuálním stroji. **Na skutečném hardwaru
instalace vyzkoušena nebyla.**
