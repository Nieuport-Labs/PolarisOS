# Sestaví ISO PolarisOS do složky iso/out. Potřebuje běžící Docker Desktop.
# Kontejner je privilegovaný (mkarchiso to vyžaduje); projekt dostane jen pro čtení.
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$out = Join-Path $PSScriptRoot 'out'
New-Item -ItemType Directory -Force $out | Out-Null
docker run --rm --privileged `
    -v "${project}:/src:ro" -v "${out}:/out" -v polaris-pkgcache:/var/cache/pacman/pkg `
    archlinux:latest bash /src/iso/build-in-container.sh
if ($LASTEXITCODE -ne 0) { throw "Sestavení selhalo (kód $LASTEXITCODE)." }
