# polaris-inputd

Vstupní služba PolarisOS: gamepad, ovladač v mobilu a (experimentálně) TV ovladač přes HDMI-CEC.
Klávesnice a air mouse fungují přímo přes compositor a tuto službu nepotřebují.

## Instalace a spuštění

```sh
make install DESTDIR="$pkgdir" PREFIX=/usr
# po instalaci (balíček / správce):
sudo udevadm control --reload && sudo udevadm trigger && sudo modprobe uinput
systemctl --user enable --now polaris-inputd.service
```

Závislosti (Arch/CachyOS): `python`, `python-evdev`, `python-aiohttp`, `wtype` (psaní textu z mobilu),
`systemd`. Volitelně `libcec` (USB CEC adaptér). Vývoj: `python-pytest`; `tools/ui_check.py` navíc
`chromium`; `tools/e2e_compositor.py` navíc `foot` a sestavený `polaris-compositor`.

Compositor musí podporovat `zwp_virtual_keyboard_manager_v1` (potřebuje ho `wtype`).

Instaluje se: `/usr/bin/polaris-inputd`, `/usr/share/polaris/inputd/`,
`/usr/lib/systemd/user/polaris-inputd.service`, dvě pravidla udev a `modules-load.d/polaris-inputd.conf`.

Příkazy: `polaris-inputd [-v]`, `polaris-inputd forget-devices` (odpáruje všechny telefony).
Log: `journalctl --user -u polaris-inputd`.

## Konfigurace

Čte `$XDG_CONFIG_HOME/polaris/config.json` každou sekundu a změny uplatní za běhu; sám ho nezapisuje.
Používá `remote.phone`, `remote.port` (1024–65535), `ui.language`, `ui.accent`, `experimental.cec`,
`experimental.cecPowerSync`. Funkci zapne jen skutečné JSON `true`; vadná hodnota = výchozí.

## Gamepad

| Tlačítko (Xbox / PlayStation) | Navigace | Režim kurzoru |
|---|---|---|
| d-pad | šipky (s opakováním) | skoky kurzoru |
| levá páčka | šipky (mrtvá zóna, opakování) | pohyb myši |
| pravá páčka | – | posouvání |
| A / křížek | Enter | levé tlačítko (lze držet a táhnout) |
| B / kolečko | zpět (Esc) | zpět (Esc) |
| X, Y / čtverec, trojúhelník | přehrát/pauza | pravé tlačítko |
| LB / RB | předchozí / další | totéž |
| LT / RT | hlasitost − / + | totéž |
| Guide / PS | Domů | Domů |
| Start / Options | nabídka | nabídka |
| Select / Share | přepne režim kurzoru | přepne zpět |
| Select + Start držet 1 s | Domů (pro pady bez Guide) | Domů |

Tlačítka se mapují podle polohy (u Nintendo padů je tedy „A“ spodní tlačítko). Levné USB pady bez
standardních kódů mají odhadnuté rozložení (DragonRise) – může nesedět.

### Kdy služba pad nechává hře

Mapování je **pozastavené** a pad **není zabraný**, když:

1. aktivní okno má `app_id` známé hry nebo streamování (Steam, `steam_app_*`, Moonlight, gamescope,
   RetroArch, Heroic, Dolphin, PCSX2, PPSSPP, Chiaki), nebo
2. odpovídá položce katalogu s `category: "games"` nebo `web.inputMode: "native"`
   (u webů podle hostitele v `app_id` okna Chromium/Brave), nebo
3. proces okna spustil (i nepřímo) Steam, gamescope, Moonlight nebo RetroArch, nebo
4. compositor není dostupný (jiné prostředí, konzole, pád).

V pozastaveném stavu funguje jen **podržení Guide 1 s** (nebo Select+Start 1 s) = Domů. Krátký stisk
Guide dostane hra. Mimo tento stav je pad zabraný (`EVIOCGRAB`), aby na něj nereagovaly dvě aplikace
zároveň; nezabírá se, dokud nejde vytvořit uinput zařízení.

Omezení: Steam Input a některé hry čtou PlayStation/Nintendo pady přes `hidraw`, což zabrání
evdev neblokuje – Steam na pozadí tak může na Guide reagovat. Nativní hru spuštěnou mimo uvedené
spouštěče a mimo katalog služba nepozná.

## Ovladač v mobilu

Běží jen při `remote.phone: true`. Adresu a PIN zapisuje do `$XDG_RUNTIME_DIR/polaris-remote.json`
(`{"url", "pin"}`, práva 0600); zobrazuje je shell. Rozhraní je česky, přepíná se do angličtiny.
Nabízí šipky, OK, zpět, domů, nabídku, hlasitost, média, režim kurzoru, touchpad a psaní textu
(libovolný Unicode přes `wtype`, text jde na standardní vstup; konce řádků a řídicí znaky se nepíší).

Snímky: `screenshots/overview.png`. Nové vytvoří `make ui-check` (zároveň test rozhraní).

### Bezpečnost

- Párování 6místným PINem, který platí jednou (po úspěchu se změní). 5 chyb z jedné adresy = zámek,
  10 chyb celkem = zámek pro všechny a nový PIN; zámek začíná na 60 s a zdvojnásobuje se až na hodinu.
- Telefon dostane náhodný token; na disku (`$XDG_STATE_HOME/polaris/remote-devices.json`, 0600) je jen
  jeho SHA-256. Nejvýše 8 zařízení, nejstarší vypadne. Tokeny nevyprší; ruší je `forget-devices`.
- WebSocket i párování vyžadují shodný `Origin`; `Host` musí být IP adresa, `localhost` nebo jméno
  počítače (obrana proti DNS rebinding). Přijímají se jen adresy místní sítě, poslouchá se jen IPv4.
- Zprávy mají pevný seznam typů a polí; cokoli jiného spojení ukončí. Nelze poslat kód klávesy,
  příkaz ani cestu k souboru. Velikost zpráv, jejich četnost i počet spojení jsou omezené.

**Co to nechrání:**
- Provoz je **nešifrované HTTP**. Kdo odposlouchává vaši síť, může získat PIN nebo token a ovládat
  televizi. Nepoužívejte na veřejné nebo sdílené Wi-Fi a nepřesměrovávejte port do internetu.
- Spárovaný telefon je plnohodnotná klávesnice a myš: co jde udělat klávesnicí u televize (včetně
  psaní do terminálu, pokud je otevřený), jde udělat i z telefonu.
- Kdokoli v síti může chybnými PINy dočasně zablokovat párování nových zařízení.
- S firewallem (ufw, firewalld) je potřeba port povolit pro místní síť; služba to sama nedělá.
- Adresy CGNAT (100.64/10, např. Tailscale) se odmítají.

## HDMI-CEC (experimentální, výchozí vypnuto)

Pořadí: jaderná zařízení `/dev/cec*` (přímo ioctl, bez `cec-ctl`), potom USB adaptér přes `libcec`.
Bez hardwaru služba jednou zapíše informaci do logu, každých 30 s tiše zkouší znovu a běží dál.

- `experimental.cec`: šipky, OK, zpět, nabídka, média z TV ovladače; **modré tlačítko** = režim
  kurzoru; **podržet Zpět 1 s** = Domů (nejdřív se odešle i jedno Zpět).
- `experimental.cecPowerSync` (nezávislé): po startu a probuzení počítač pošle TV příkaz k zapnutí;
  když TV ohlásí přechod do standby, počítač se po 30 s uspí (`systemctl suspend`). Zruší to jakýkoli
  vstup nebo opětovné zapnutí TV. Prvních 120 s po startu/probuzení se neuspává.

**Limity hardwaru (poctivě):**
- Většina PC, grafických karet Intel/AMD/NVIDIA a HDMI výstupů **CEC vůbec nemá**. Je potřeba USB
  adaptér (Pulse-Eight), DP→HDMI převodník s podporou „CEC tunneling“ nebo deska typu Raspberry Pi.
- Pulse-Eight funguje přes `libcec`, případně jako `/dev/cec*` po připojení `inputattach --pulse8-cec`.
- **Probuzení počítače zapnutím TV obecně nefunguje**: uspaný počítač CEC neposlouchá. Některé USB
  adaptéry či desky to umí po nastavení probouzení v BIOS/UEFI; služba to nezařizuje ani neověřuje.
- Výrobci TV CEC implementují různě; které klávesy TV posílá (často ne Domů a hlasitost) a zda
  vysílá standby, se liší.
- Přes `libcec` zajišťuje odpovědi protokolu knihovna sama; její Python vazba je křehká (při chybném
  uvolnění paměti padá, to služba obchází). Případný pád napraví restart přes systemd.

## Tlačítko napájení

Služba nikdy neodesílá klávesy napájení, spánku ani restartu a tlačítko Power z CEC ovladače
ignoruje. Pravidlo `71-polaris-power-key.rules` navíc odebírá zařízením USB, Bluetooth a IR/CEC
štítek `power-switch`, takže je `systemd-logind` nesleduje. Důsledek: ani klávesa Power na USB
klávesnici nevypne počítač. Tlačítko na skříni (ACPI) funguje dál. Pro zrušení:
`ln -s /dev/null /etc/udev/rules.d/71-polaris-power-key.rules`.

## Oprávnění

`/dev/uinput` a CEC zařízení dostávají ACL jen pro uživatele aktivní místní relace (`uaccess`),
žádná skupina ani zápis pro všechny. Kterýkoli proces tohoto uživatele pak může vstup také vytvářet –
to je vlastnost uinput.

## Zjištění prostředí

- Compositor: `$POLARIS_SOCKET`, jinak `$XDG_RUNTIME_DIR/polaris-compositor.sock`.
- Wayland pro `wtype`: `$WAYLAND_DISPLAY`, jinak nejnovější `wayland-*` v `$XDG_RUNTIME_DIR`.
- Katalog: `$POLARIS_CATALOG_DIRS`, jinak `/usr/share/polaris/catalog` a `$XDG_DATA_HOME/polaris/apps`.

## Vývoj a testy

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD"):/src" polaris-dev sh -c 'make test && make ui-check'
# v inputd/, se sestaveným compositorem:
python tools/e2e_compositor.py /tmp/build/polaris-compositor
```

Struktura: `dispatcher.py` a `outputs.py` (virtuální vstup za rozhraním), `gamepad.py` +
`gamerule.py` + `compositor.py`, `remote_*.py` + `web/`, `cec_*.py`, `daemon.py`.

## Neověřeno

Skutečné `/dev/uinput`, fyzické gamepady, jakýkoli CEC hardware, účinek pravidel udev (jen kontrola
syntaxe), spuštění přes systemd, uspání přes polkit z uživatelské služby a skutečné telefony
(rozhraní je zkoušené v headless Chromiu).
