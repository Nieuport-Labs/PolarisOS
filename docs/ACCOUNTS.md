# PolarisOS – účty a přihlášení (kontrakt pro rozhraní)

Kód: `../accounts/` (Python 3, jen stdlib). Podle tohoto dokumentu se staví přihlašovací
obrazovka, průvodce a Nastavení → Účty. Co je ověřeno a co ne, je na konci.

## 1. Přehled

- Každý účet PolarisOS je **skutečný uživatel Linuxu** s vlastním domovským adresářem (práva 0700).
- Privilegované operace dělá malá služba `polaris-accountsd` (root, aktivace socketem).
- Kdo se ptá, určuje jen jádro (`SO_PEERCRED`); v požadavku se identita neposílá.
- PIN **není unixové heslo**. Unixové heslo je zamčené (`!`), takže PIN neotevře `su`, `sudo`,
  konzoli, SSH ani polkit. PIN ověřuje jen PAM služba `polaris-login` a služba účtů.
- Přihlašuje greetd; obrazovka volá `polaris-greet`.

| Program | Kdo ho spouští | K čemu |
|---|---|---|
| `/usr/bin/polaris-accounts` | shell, greeter, správce | klient služby |
| `/usr/bin/polaris-greet` | greeter | přihlášení přes greetd |
| `/usr/bin/polaris-session-run <id>` | greetd (jako účet) | spustí zvolené prostředí |
| `/usr/bin/polaris-session-ctl logout\|switch` | shell v relaci | odhlášení, přepnutí |
| `/usr/bin/polaris-greeter-session` | greetd (`greeter`) | compositor + `polaris-shell --greeter` |
| `/usr/lib/polaris/accounts/polaris-accountsd` | systemd | služba |
| `/usr/lib/polaris/accounts/polaris-pam` | PAM (`pam_exec`) | ověření PINu |
| `/usr/lib/polaris/accounts/polaris-greetd-config` | systemd před greetd | konfigurace greetd |

| Soubor pod `/var/lib/polaris/` | Práva | Obsah |
|---|---|---|
| `accounts/<id>.json` | 0600 root (adresář 0700) | jméno, barva, obrázek, hash PINu, prostředí, uid |
| `auth/<id>.json` | 0600 root (adresář 0700) | počítadlo špatných pokusů |
| `device.json` | 0644 | ořez a okolí obrazu (společné) |
| `login.json` | 0644 | `{"autologin": "jirka" \| null}` |
| `avatars/`, `surround/` | 0644 | obrázky |
| `initialized` | 0644 | první správce už byl vytvořen |
| `uids.json` | 0600 | nejvyšší použité uid (uid se nepoužijí znovu) |

Skupiny: `polaris-users` (každý účet), `polaris-admin` (správce), `polaris-child` (dětský).
Správce **není** ve `wheel` a nemá `sudo`; smí jen to, co popisuje tento dokument a polkit pravidla.

Účet existuje, jen když platí vše: záznam v `accounts/`, uživatel Linuxu se stejným uid
(1000–60000) a členství v `polaris-users`. Ostatní uživatelé (root, `greeter`, `polaris`
z live ISO…) jsou pro službu neviditelní a nedotknutelní.

## 2. Jak službu volat

Dvě rovnocenné cesty:

1. **Program** (doporučeno): `polaris-accounts request`, požadavek jako JSON na **standardní
   vstup**, odpověď na standardní výstup, exit 0 = `ok`, jinak 1. Zkratky bez vstupu:
   `polaris-accounts list|sessions|device`. **PIN nikdy do argumentů programu.**
2. **Socket** `/run/polaris/accounts.sock`: jedno spojení = jeden požadavek (řádek JSON
   zakončený `\n`) = jedna odpověď (řádek), pak se spojení zavře.

Limity: požadavek nejvýš 6 MiB (neznámý uživatel 4 KiB), musí dorazit do 10 s, nejvýš
4 souběžná spojení na uživatele a 32 celkem. Neznámé pole = `bad_request`. Operace se provádějí
jedna po druhé. `useradd` s velkou kostrou domovského adresáře může trvat několik sekund:
v rozhraní volat asynchronně.

Pro vývoj čtou klienti proměnnou `POLARIS_ACCOUNTS_SOCKET`.

### Odpovědi a chyby
```json
{"ok": false, "error": "locked", "message": "Příliš mnoho špatných pokusů. Zkus to znovu za 30 s.", "retry_after": 30}
```
Rozhraní se řídí podle `error`; `message` je hotová česká věta (anglické zatím nejsou).

| `error` | Význam / co udělá rozhraní |
|---|---|
| `admin_auth_required` | greeter: vyžádat výběr správce a jeho PIN, poslat znovu s `auth` |
| `bad_pin` | špatný PIN; může nést `attempts_left` |
| `locked` | pauza po chybných pokusech; `retry_after` v sekundách, zobrazit odpočet |
| `pin_required`, `current_pin_required` | vyžádat PIN |
| `bad_pin_format` | PIN není 4–8 číslic `0-9` |
| `bad_name`, `name_taken` | jméno: 1–32 viditelných znaků, jedinečné bez ohledu na velikost písmen |
| `bad_image` | obrázek není PNG/JPEG nebo je velký |
| `bad_session` | prostředí neexistuje nebo není podporované |
| `forbidden` | tento volající to nesmí |
| `first_run`, `not_first_run` | viz průvodce |
| `last_admin`, `own_account`, `busy` | smazání / změna role odmítnuta |
| `not_found` | účet neexistuje |
| `too_many` | nejvýš 16 účtů |
| `bad_request`, `too_large`, `overloaded` | chyba volání / zkusit znovu |
| `system` | selhal `useradd`/`userdel`/`gpasswd` (podrobnosti v journalu) |
| `unavailable` | služba neběží (hlásí klient) |
| `greetd`, `protocol` | jen `polaris-greet` |
| `internal` | chyba služby |

## 3. Kdo co smí

Role (`you.role`): `root`, `greeter` (uživatel `greeter`, nikdo není přihlášen), `admin`,
`user`, `child`. Kdokoli jiný smí jen `sessions` a `device_get`.

| Operace | root / admin | greeter | user, child (vlastní účet) | user, child (cizí) |
|---|---|---|---|---|
| `list` | ano | ano | ano | ano |
| `login_info` | ano | ano | ano | ne |
| `create_first_admin` | jen root, jen první spuštění | jen první spuštění | ne | ne |
| `create`, `set_role`, `delete`, `unlock`, `set_autologin` | ano | s `auth` | ne | ne |
| `rename`, `set_avatar` | ano | s `auth` | ano | ne |
| `set_pin` | ano (vlastní jen se současným PINem) | s `auth` | se současným PINem | ne |
| `set_session` | ano | ano (bez `auth`) | ano | ne |
| `set_device`, `set_surround_image` | ano | ano (bez `auth`) | `user` ano, `child` ne | – |

### Potvrzení správcem na přihlašovací obrazovce (`auth`)
Před obrazovkou může stát kdokoli, proto greeter smí spravovat účty jen s potvrzením:
```json
{"op": "create", "name": "Eva", "auth": {"admin": "jirka", "pin": "814253"}}
```
`admin` je id libovolného správce; `pin` je povinný, pokud ho ten správce má. Bez PINu stačí
`{"admin": "jirka"}` (kdo se jako on může přihlásit, může i spravovat). Špatné pokusy se
počítají do pauzy daného správce. Jiné role pole `auth` poslat **nesmějí** (`bad_request`).

**Doporučení pro rozhraní:** správci nabízet PIN jako výchozí a varovat, když kterýkoli
správce PIN nemá – pak může kdokoli u televize spravovat účty, tedy i PINy ostatních.

## 4. Operace

### `list`
```json
{"op": "list"}
```
```json
{"ok": true,
 "accounts": [
  {"id": "jirka", "name": "Jirka",
   "avatar": {"color": "#2f6fed", "image": ""},
   "has_pin": true, "pin_length": 4,
   "admin": true, "child": false,
   "session": "polaris", "logged_in": false, "locked_for": 0},
  {"id": "deti", "name": "Děti",
   "avatar": {"color": "#2c8a63", "image": "/var/lib/polaris/avatars/deti-9f1c0a7b3d2e4f55.png"},
   "has_pin": false, "pin_length": 0,
   "admin": false, "child": true,
   "session": "polaris", "logged_in": false, "locked_for": 0}
 ],
 "first_run": false,
 "autologin": null,
 "you": {"role": "greeter", "id": null}}
```
- `id` = uživatelské jméno v Linuxu. Vytváří ho služba z jména a **nikdy se nemění** (ani
  přejmenováním); může být jiný, než by člověk čekal (`"root"` → `root2`, `"🎉"` → `user`).
- `name` zobrazovat vždy jako prostý text (`Text.PlainText`), může obsahovat `<`.
- `avatar.image` prázdné = iniciála na barvě.
- `pin_length` (4–8): kolik teček ukázat a kdy PIN odeslat sám.
- `logged_in`: pod účtem běží aspoň jeden proces.

### `login_info`
```json
{"op": "login_info", "id": "jirka"}
```
```json
{"ok": true, "id": "jirka", "has_pin": true, "pin_length": 4, "session": "polaris",
 "locked_for": 0, "attempts_left": 5}
```

### `create_first_admin` a `create`
```json
{"op": "create_first_admin", "name": "Jirka", "pin": "814253", "color": "#2f6fed"}
{"op": "create", "name": "Děti", "child": true, "color": "#2c8a63"}
```
Povinné je jen `name`. `pin`, `color`, `admin` a `child` (jen u `create`) jsou volitelné;
`admin` i `child` zároveň nejde. Odpověď: `{"ok": true, "account": {…jako v list…}}`.
`create_first_admin` jde, jen dokud žádný účet nikdy nevznikl; `create` do té doby vrací
`first_run`. Ze souběžných pokusů o prvního správce uspěje právě jeden.

### `rename`, `set_avatar`
```json
{"op": "rename", "id": "anna", "name": "Anička"}
{"op": "set_avatar", "id": "anna", "color": "#b0457a"}
{"op": "set_avatar", "id": "anna", "image": "iVBORw0KGgoAAAANSUhEUgAA…"}
{"op": "set_avatar", "id": "anna", "image": null}
```
`image` je **obsah souboru v base64** (ne cesta – služba cizí cesty neotevírá). PNG nebo JPEG,
nejvýš 512 KiB a 1024×1024. Rozhraní má obrázek předem zmenšit (např. na 512×512).
Odpověď nese `account`.

### `set_pin`
```json
{"op": "set_pin", "id": "anna", "pin": "2468", "current_pin": "5926"}
{"op": "set_pin", "id": "anna", "pin": null, "current_pin": "2468"}
```
`pin: null` PIN zruší. `current_pin` je nutný při změně **vlastního** existujícího PINu
(i pro správce). Správce cizí PIN mění bez něj; tím se zruší i pauza. Přidá-li účet PIN
tam, kde žádný nebyl, vypne se mu automatické přihlášení. Odpověď nese `account`.

### `set_role`, `unlock`, `set_autologin`
```json
{"op": "set_role", "id": "anna", "admin": true, "child": false}
{"op": "unlock", "id": "anna"}
{"op": "set_autologin", "id": "anna"}
{"op": "set_autologin", "id": null}
```
Poslední správce nejde degradovat (`last_admin`). Nová role platí hned pro službu; polkit
ji vidí také hned, skupiny už běžících procesů až po novém přihlášení.
Odpovědi: `account`; `{"ok": true}`; `{"ok": true, "autologin": "anna"}`.

### `delete`
```json
{"op": "delete", "id": "anna", "delete_home": false}
```
`delete_home` je povinné (žádná výchozí hodnota).
- `true`: domovský adresář se smaže (nevratné – rozhraní se musí zeptat).
- `false`: adresář se přesune do `/home/.polaris-removed/<id>-<čas>` (jen pro roota), aby se
  k němu nedostal pozdější účet. Odpověď: `{"ok": true, "kept_home": "/home/.polaris-removed/anna-1796100000"}`.
  Obnovení zatím jen ručně rootem.

Odmítne: vlastní účet volajícího (`own_account`), posledního správce (`last_admin`),
účet s běžícími procesy (`busy`; po odhlášení to trvá několik sekund). Nic se nezabíjí
násilím. `"warning": "home_not_removed"` = účet je pryč, ale adresář se smazat nepodařilo.

### `sessions`, `set_session`
```json
{"op": "sessions"}
```
```json
{"ok": true, "sessions": [
 {"id": "polaris", "name": "PolarisOS", "comment": "TV rozhraní s ořezem obrazu", "type": "wayland",
  "supported": true, "reason": "", "overscan": true, "default": true, "desktop_names": ["Polaris"]},
 {"id": "plasma", "name": "Plasma (Wayland)", "comment": "", "type": "wayland",
  "supported": true, "reason": "", "overscan": false, "default": false, "desktop_names": ["KDE"]},
 {"id": "openbox", "name": "Openbox", "comment": "", "type": "x11",
  "supported": false, "reason": "Prostředí pro X11 PolarisOS nepodporuje.", "overscan": false,
  "default": false, "desktop_names": []}
]}
```
(Texty v `comment` jsou příklad; berou se ze souboru `.desktop`, česky, pokud tam jsou.)
```json
{"op": "set_session", "id": "anna", "session": "plasma"}
```

**Rozhodnutí o prostředích**
- Zdroj: `/usr/local/share/wayland-sessions`, `/usr/share/wayland-sessions` (dřívější vyhrává).
  Skryté (`Hidden`, `NoDisplay`), s chybějícím `TryExec` nebo vadné se neuvádějí.
- **X11 (`xsessions`) nepodporujeme**: greetd X server nespouští a systém ho neobsahuje.
  Uvádějí se s `supported: false`, aby šlo ukázat proč; spustit nejdou.
- PolarisOS je první a výchozí. Volba se pamatuje pro každý účet; zmizí-li prostředí,
  použije se PolarisOS.
- **Ořez a okolí obrazu fungují jen v PolarisOS** (`overscan: true` má jen `polaris`).
  U ostatních to rozhraní řekne předem.
- `Exec` se spouští bez shellu.

### `device_get`, `set_device`, `set_surround_image`
```json
{"op": "device_get"}
```
```json
{"ok": true, "device": {"version": 1,
  "overscan": {"top": 40, "right": 40, "bottom": 40, "left": 40},
  "surround": {"mode": "black", "color": "#2a1d14", "image": ""}}}
```
```json
{"op": "set_device", "overscan": {"top": 40, "left": 40}}
{"op": "set_device", "surround": {"mode": "color", "color": "#112233"}}
{"op": "set_surround_image", "image": "iVBORw0KGgo…"}
{"op": "set_surround_image", "image": null}
```
`set_device` přijímá i `"language": "cs" | "en"` (jazyk přihlašovací obrazovky a výchozí jazyk
účtu, který si vlastní nezvolil); v `device.json` je to nepovinný klíč `language`.

Částečná změna se sloučí. Okraje jsou celá čísla 0–32767 (skutečný limit podle rozlišení
ořízne compositor, viz INTERFACES.md). `surround.image` nastaví jen `set_surround_image`
(PNG v base64, nejvýš 4 MiB a 8192×8192). Odpověď vrací celé `device`.

## 5. Přihlášení: `polaris-greet`

```
polaris-greet login <id> [--session <id prostředí>]
```
- PIN je **první řádek standardního vstupu**; účet bez PINu = prázdný řádek nebo zavřený vstup.
- `GREETD_SOCK` nastavuje greetd. Na výstupu je jeden řádek JSON, exit 0/1 (2 = špatné argumenty).
- Bez `--session` se použije uložené prostředí účtu; zvolené se uloží.

```json
{"ok": true, "id": "anna", "session": "polaris"}
{"ok": false, "error": "bad_pin", "message": "Špatný PIN. Zbývající pokusy před pauzou: 3.", "attempts_left": 3}
{"ok": false, "error": "locked", "message": "Příliš mnoho špatných pokusů. Zkus to znovu za 2 min.", "retry_after": 90}
{"ok": false, "error": "pin_required", "message": "Zadej PIN."}
```

**Po `ok: true` se musí greeter hned ukončit** (shell skončí a s ním compositor, tj. celý
`polaris-greeter-session`). Teprve pak greetd spustí relaci; když greeter neskončí, greetd ho
po chvíli ukončí sám. Po skončení relace greetd greeter spustí znovu.

Najednou smí běžet jen jedno `polaris-greet`. Je-li účet zablokovaný, prázdný nebo vadný PIN,
greetd se vůbec neosloví a pokus se nepočítá. `polaris-greet` také odmítne (`protocol`), když
greetd pustí účet s PINem, aniž se zeptal, nebo když se ptá na něco nečekaného.

### Režim greeteru v shellu (`polaris-shell --greeter`)
1. `list`; je-li `first_run`, spustit průvodce, jinak obrazovku výběru účtu.
2. Účet s `has_pin` → klávesnice na PIN; jinak rovnou `polaris-greet login <id>`.
3. Tlačítko „Prostředí“: `sessions` → vybrané id poslat v `--session`.
4. „Přidat účet“ → `create` s `auth` (výběr správce a jeho PIN).
5. Uspat/vypnout: `systemctl suspend|poweroff` (povoluje polkit pravidlo).
6. Nezobrazovat spouštění aplikací ani nic, co dává přístup k souborům či terminálu:
   proces běží bez přihlášení.
7. `HOME=/var/lib/polaris-greeter`; ořez čte z `device.json`.

## 6. PIN, PAM a ochrana proti hádání

`/etc/pam.d/polaris-login` (greetd `[general] service`):
```
auth  required   pam_env.so
auth  requisite  pam_nologin.so
auth  [success=2 default=ignore]             pam_exec.so quiet …/polaris-pam nopin
auth  [success=1 ignore=ignore default=die]  pam_exec.so quiet expose_authtok …/polaris-pam pin
auth  [cred_err=ignore default=die]          pam_deny.so
auth  required   pam_permit.so
```
- greetd 0.10 používá `[general] service` **i pro automatické přihlášení**
  (`initial_session.service` ignoruje) a volá `pam_setcred` bez ověření. Neobvyklá řídicí
  pole jsou kvůli tomu; jednodušší zápis `pam_setcred` odmítne a účet se po startu
  nepřihlásí. Soubor neupravovat bez integračního testu.
- `nopin` uspěje **jen** pro účet PolarisOS, jehož záznam výslovně říká `"pin": null`.
  Poškozený záznam, jiný uživatel, jiná PAM služba = odmítnutí.
- Uživatelé mimo PolarisOS se přes obrazovku účtů nepřihlásí.
- PIN: 4–8 číslic, hash scrypt se solí, jen v souboru pro roota.

**Místo `pam_faillock`** je vlastní počítadlo (stejné pro přihlášení i pro službu účtů, které
`pam_faillock` nepokrývá): 5 pokusů volně, pak pauza 30 s, 60 s, 120 s, 240 s, 480 s a dál
15 min po každém dalším omylu. Úspěch, změna PINu správcem nebo `unlock` počítadlo vynulují;
po 12 hodinách bez pokusu se zapomene. Stav přežije restart, pokus se zapíše **před** ověřením,
souběžné pokusy jdou jeden po druhém. Posunutí hodin zpět pauzu neprodlouží nad její délku.

## 7. Odhlášení, přepnutí, přihlášení po zapnutí

- `polaris-session-ctl logout` i `switch` ukončí vlastní relaci
  (`loginctl terminate-session $XDG_SESSION_ID`). greetd běží jen jednu relaci, takže
  **přepnutí účtu zavře aplikace**; rozhraní to má u obou voleb říct. Exit 1 a věta na stderr
  při chybě. Skutečné rychlé přepínání (více relací současně) není.
- „Přihlásit rovnou po zapnutí“: `set_autologin`. Smí jen správce (nebo greeter s `auth`).
  Projeví se **po restartu** (jednou za start; po odhlášení už se zobrazí výběr účtu).
  **Obchází PIN účtu** – rozhraní to musí u účtu s PINem napsat.

## 8. Průvodce prvním nastavením

Greeter nemůže zapisovat do nastavení uživatele, proto je průvodce rozdělený:

| Krok z makety | Kde běží | Jak |
|---|---|---|
| Obraz (ořez, okolí) | greeter | compositor IPC (hned) + `set_device` |
| Síť | greeter | `nmcli` (polkit povoluje `greeter`) |
| Tvůj účet | greeter | `create_first_admin`, `set_avatar` s `auth`, volitelně `set_autologin` s `auth` |
| přihlášení | greeter | `polaris-greet login <id>`, ukončit greeter |
| Aplikace, prohlížeč, ovládání, media server | relace nového účtu | jeho `config.json` |

Po vytvoření správce platí běžná pravidla (`auth`), takže si průvodce PIN drží v paměti do
přihlášení. Pro pokračování v relaci navrhujeme: chybí-li `config.json`, shell nabídne zbylé
kroky. **Jazyk, rozložení klávesnice a časové pásmo tato část neřeší** (relace i greeter mají
pevně `cz`); potřebují vlastní návrh.

Přeruší-li se vytváření prvního správce (výpadek proudu), průvodce se ukáže znovu; může
zůstat osiřelý uživatel Linuxu, který se nikam nepřihlásí.

## 9. Nastavení zařízení a účtu (návrh změny `INTERFACES.md`)

| Nastavení | Platí pro | Kde | Kdo zapisuje |
|---|---|---|---|
| `overscan`, `surround` | zařízení | `/var/lib/polaris/device.json` | služba (`set_device`) |
| automatické přihlášení | zařízení | `/var/lib/polaris/login.json` | služba |
| síť | zařízení | NetworkManager (systémová připojení) | `nmcli`; polkit: správci a greeter |
| účty, PINy, prostředí | zařízení/účet | `/var/lib/polaris/accounts/` | služba |
| `ui`, `browser`, `remote`, `experimental`, `webapps.json`, nedávné | účet | `$XDG_CONFIG_HOME`, `$XDG_STATE_HOME` | shell, jako dnes |

Navržené znění pro `INTERFACES.md`:

1. Nový řádek komponent: `accounts/` – služba účtů, přihlášení, prostředí (Python).
2. `device.json` má stejný tvar sekcí `overscan` a `surround` jako `config.json`, navíc
   `"version": 1`. Cestu lze pro vývoj přebít proměnnou `POLARIS_DEVICE_CONFIG`.
3. **Compositor** při startu: načte `config.json` jako dnes; existuje-li čitelný platný
   `device.json`, jeho sekce `overscan` a `surround` mají **přednost celé**. Chybějící nebo
   vadný soubor = chování jako dnes, nikdy pád.
4. **Shell**: ořez a okolí čte z `device.json` (sleduje změny); při úpravě volá hned compositor
   IPC a po ustálení (např. 500 ms) `set_device`. Do `config.json` je zapisuje jen, když služba
   neexistuje (`unavailable`, vývoj). Účtu `child` ovládání obrazu zakáže. Zrušení kalibrace
   vrací předchozí hodnoty oběma cestami.
5. `remote.phone` a `experimental.*` zatím zůstávají u účtu.
6. Nové: `polaris-shell --greeter` (kapitola 5), tlačítka Odhlásit/Přepnout volají
   `polaris-session-ctl`.

## 10. Potřebné změny ISO

Body 1–6 jsou provedené v `iso/` (ISO zatím nesestavené).

Balíčky: pro účty žádné nové (`greetd`, `python`, `polkit`, `shadow`, `util-linux` už jsou).

1. `build-in-container.sh`: `quiet make -C accounts install DESTDIR=$dest`.
2. Smazat `airootfs/etc/greetd/polaris.toml`,
   `airootfs/etc/systemd/system/greetd.service.d/polaris.conf` (**jinak přebije nový drop-in**),
   `airootfs/etc/systemd/system/polaris-live-user.service` a jeho odkaz v `multi-user.target.wants`,
   a `airootfs/usr/share/polkit-1/rules.d/50-polaris.rules`.
3. Odkaz `etc/systemd/system/sockets.target.wants/polaris-accounts.socket` →
   `/usr/lib/systemd/system/polaris-accounts.socket`. Ostatní jednotky si vyžádá drop-in greetd.
4. Zajistit skupiny a uživatele `greeter` v obrazu:
   `arch-chroot … systemd-sysusers` (při sestavení, nebo ověřit, že proběhne při startu).
   Adresáře vytvoří `systemd-tmpfiles` z `polaris-accounts.conf`.
5. `polaris-session` musí být v `PATH` (`/usr/local/bin` stačí; lépe `/usr/bin`).
6. Kontrola obsahu: `test -f $root/etc/pam.d/polaris-login`, spustitelnost
   `$root/usr/lib/polaris/accounts/*` (skript už spustitelné soubory přidává do `file_permissions`).
7. Live ISO: po startu se ukáže průvodce a vše se po vypnutí zapomene. Instalátor musí
   zajistit trvalý `/var/lib/polaris` a **cestu obnovy** (root konzole nebo záchranné médium):
   zapomene-li jediný správce PIN, pomůže jen root:
   `echo '{"op":"set_pin","id":"jirka","pin":null}' | polaris-accounts request`.
8. `polaris-inputd.service` je povolený pro všechny uživatele, tedy i pro `greeter`
   (ovladač na přihlašovací obrazovce); ověřit na hardwaru.

Instalované soubory: `make install` (viz `accounts/Makefile`) – programy, knihovna,
`/etc/pam.d/polaris-login`, jednotky `polaris-accounts.{socket,service}`,
`polaris-greetd-config.service`, drop-in `greetd.service.d/50-polaris-accounts.conf`,
`wayland-sessions/polaris.desktop`, `tmpfiles.d`, `sysusers.d`, `51-polaris-accounts.rules`.
Soubory balíčku greetd se nepřepisují. Konfigurace greetd vzniká v `/run/polaris/greetd.toml`.

## 11. Bezpečnostní meze

- PIN o 4 číslicích chrání před lidmi u televize, ne před odhodlaným útočníkem: s pauzami
  jde zkusit zhruba sto PINů denně.
- Kdokoli u obrazovky může schválně účet (i správce) dočasně zablokovat, nejvýš na 15 minut
  po posledním pokusu.
- Správce bez PINu = kdokoli u televize spravuje účty.
- Disk není šifrovaný: s fyzickým přístupem (jiné médium) jde číst i měnit vše.
- Posunutí hodin dopředu (vyžaduje oprávnění k času) zkrátí pauzu.
- U obrázků se kontroluje jen stavba souboru a rozměry; dekóduje je Qt v relacích ostatních.
- Seznam účtů (jména, role, kdo je přihlášen) vidí všechny účty a greeter.
- Po smazání účtu mohou mimo domovský adresář zůstat soubory (`/tmp`, `/var`); uid se proto
  nepoužívají znovu.
- Dětský účet zatím omezuje jen správu účtů, obraz a síť; **žádné filtrování obsahu
  ani aplikací**.
- Instalace aplikací (Flatpak) a další systémová oprávnění pro tyto účty nejsou řešena.

## 12. Ověření

- `cd accounts && make check` – 323 testů (oprávnění, nepřátelská jména, souběh prvního
  správce, počítadlo pokusů, PAM pomocník, server se socketem, greetd protokol proti falešnému
  socketu, prostředí, konfigurace greetd, polkit pravidla vyhodnocená v node, `make install`).
  Uživatele Linuxu nahrazuje falešná implementace.
- `accounts/tests/integration/run.sh` – v dočasném kontejneru jako root: skutečné
  `useradd`/`userdel`/`gpasswd`, PAM, greetd (bez virtuálního terminálu), aktivace socketem
  přes `systemd-socket-activate`, `systemd-analyze verify` jednotek. Náhražky: skripty místo
  greeteru a relace PolarisOS. Poslední běh (1. 12. 2026) prošel všemi kontrolami.
- **Neověřeno:** běh pod systemd (jednotky a jejich sandbox, pořadí startu), logind a
  `polaris-session-ctl` naostro, polkit pravidla ve skutečném polkitu, greetd na skutečném
  terminálu, skutečný hardware a ISO. Greeter s compositorem, shellem, greetd a skutečnou
  službou účtů zkouší `tests/integration/run.sh` (bez systemd a logind).
