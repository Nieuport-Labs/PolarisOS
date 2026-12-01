# Grafika PolarisOS

Znak: rohy obrazu stažené dovnitř (ořez okrajů) a čtyřcípá Polárka. Nápis je kreslený křivkami.

| Soubor v `out/` | Použití |
|---|---|
| `icon.svg`, `icon-*.png` | ikona aplikace a systému |
| `mark.svg` | znak bez podkladu |
| `logo-dark.*` / `logo-light.*` | logo na tmavé / světlé pozadí |
| `wallpaper-{midnight,lagoon,graphite}.*` | tapety 4K (id odpovídají `ui.wallpaper`) |
| `boot-splash.*` | úvodní obrazovka; obsah je uprostřed, aby ho ořez TV neusekl |
| `banner.*` | náhled repozitáře 1280×640 |
| `credit.svg` (jen Nastavení → Systém) | „Built with <3 by Nieuport Labs“ s průhledným pozadím |

Barvy: akcent `#4f8cff`, světlý akcent `#a6e4ff`, noc `#0a0d16`, text `#f3f5fa`.

## Přegenerování
Soubory v `out/` se needitují ručně. Z kořene projektu v Git Bash:

```sh
MSYS_NO_PATHCONV=1 docker run --rm --user root -v "$(cygpath -w "$PWD"):/src" polaris-dev \
  sh -c 'pacman -S --noconfirm --needed python-fonttools >/dev/null && python /src/branding/generate.py'
```

Text poděkování je konstanta `CREDIT` v `generate.py`.
