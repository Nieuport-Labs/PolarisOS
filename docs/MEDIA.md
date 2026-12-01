# `polaris-media`: kontrakt pro shell

Rozkoukaný obsah („Pokračovat ve sledování“) z Emby, Jellyfin a Plex. Program je v `../media/`,
shell ho jen spouští a čte jeho výstup.

> Stav ověření: testováno proti **napodobeným serverům**. Na skutečném Emby 4.10.2 byly ověřeny
> jen dva nepřihlášené dotazy (`/System/Info/Public`, existence webového klienta). Přihlášení,
> seznam, obrázky a odkazy do webových klientů **na žádném skutečném serveru zkoušeny nebyly**.

## Společná pravidla

- Chyba = nenulový kód a **jedna věta na stderr** v jazyce `ui.language` (cs/en); lze ji ukázat
  uživateli. U chyb od serveru obsahuje číslo HTTP stavu. Neobsahuje hesla ani tokeny.
- Hesla a tokeny se předávají **jen standardním vstupem** (jeden řádek), nikdy argumentem.
- JSON je v UTF-8 na stdout. Neznámá pole ignorujte.
- Texty ze serverů jsou očištěné od řídicích znaků, ale jsou cizí: zobrazujte je jako prostý
  text (`Text.PlainText`), ne jako rich text.

## Příkazy

| Příkaz | Výstup / účinek |
|---|---|
| `connect URL [--type jellyfin\|emby] [--user N] [--name N] [--ca-file F]` | přidá server (typ pozná sám), zeptá se na jméno a heslo, přihlásí a načte seznam; pro člověka v terminálu |
| `add --type jellyfin\|emby\|plex --url U [--name N] [--ca-file F]` | ověří, že server odpovídá; vypíše id (`emby-1`) |
| `login ID --user N [--user-id I]` | heslo ze stdin (Jellyfin, Emby) |
| `login ID --token [--user N \| --user-id I]` | token nebo API klíč ze stdin (u Emby je nutný uživatel) |
| `plex-link [--json]` | přihlášení k Plexu kódem; přidá všechny servery účtu |
| `list --json` | nastavené servery |
| `remove ID` | zapomene server, token i mezipaměť (u přihlášení heslem se pokusí odhlásit i na serveru; u nedostupného serveru to chvíli trvá) |
| `continue --json [--no-refresh]` | sloučený seznam z mezipaměti, hned |
| `refresh [--quiet]` | stáhne vše znovu a skončí, až je hotovo |
| `play ID [--json]` | otevře titul ve webovém klientovi |

`continue` a `list` bez `--json` vypisují text pro člověka.

## `continue --json`

Skutečný výstup proti napodobeným serverům (zkrácený na dvě položky, cesty upravené):

```json
{
  "items": [
    {
      "id": "jellyfin-1.e1",
      "server": "jellyfin-1",
      "serverName": "My jellyfin",
      "serverType": "jellyfin",
      "type": "episode",
      "title": "The Show",
      "subtitle": "S2:E5 · Pilot",
      "season": 2,
      "episode": 5,
      "episodeTitle": "Pilot",
      "year": 2024,
      "genres": ["Drama", "Sci-Fi"],
      "description": "Something happens.",
      "progress": 0.25,
      "minutesLeft": 30,
      "durationMinutes": 40,
      "lastPlayed": 1796068800,
      "stale": false,
      "backdrop": "/home/tv/.cache/polaris/media/images/jellyfin-1-b41c013c0c9f4b79f011a4c09019827a.jpg",
      "thumbnail": "/home/tv/.cache/polaris/media/images/jellyfin-1-1a54edd4a0f40d1cd4391fdf20b5d259.jpg"
    },
    {
      "id": "plex-1.101",
      "server": "plex-1",
      "serverName": "Plex",
      "serverType": "plex",
      "type": "episode",
      "title": "Plex Show",
      "subtitle": "S1:E3 · Chapter One",
      "season": 1,
      "episode": 3,
      "episodeTitle": "Chapter One",
      "year": 2023,
      "genres": ["Mystery"],
      "description": "An episode.",
      "progress": 0.5,
      "minutesLeft": 25,
      "durationMinutes": 50,
      "lastPlayed": 1764600000,
      "stale": true,
      "backdrop": "/home/tv/.cache/polaris/media/images/plex-1-5054e77b003fb9cbccd841466afc983c.jpg",
      "thumbnail": "/home/tv/.cache/polaris/media/images/plex-1-d343d1d5009a902b8f05cb737526ac79.jpg"
    }
  ],
  "servers": [
    {"id": "jellyfin-1", "name": "My jellyfin", "type": "jellyfin", "state": "ok",
     "updated": 1796082886, "error": ""},
    {"id": "plex-1", "name": "Plex", "type": "plex", "state": "offline",
     "updated": 1796082885, "error": "Server je nedostupný."}
  ],
  "updated": 1796082886,
  "refreshing": false
}
```

### Položky (nejvýše 40, nejnověji sledované první, nejvýše 20 z jednoho serveru)

| Pole | Význam |
|---|---|
| `id` | předává se do `play`; neskládejte z něj cesty |
| `type` | `movie`, `episode`, `video` |
| `title` | film, u dílu název seriálu |
| `subtitle` | u dílu `S2:E5 · Název dílu` (části mohou chybět), jinak `""` |
| `season`, `episode`, `year` | číslo nebo `null` |
| `genres`, `description` | mohou být prázdné (popis nejvýše 2000 znaků) |
| `progress` | 0 až 1; **0 je platné** (Plex řadí i další dosud nezačatý díl) |
| `minutesLeft`, `durationMinutes` | zaokrouhleno nahoru; 0 = neznámé |
| `lastPlayed` | unixový čas, 0 = neznámý |
| `stale` | poslední obnovení tohoto serveru selhalo, data jsou starší |
| `backdrop` | absolutní cesta k obrázku pro hrdinu (až 1920 px), nebo `""` |
| `thumbnail` | absolutní cesta k obrázku 16:9 pro řadu (kolem 640 px), nebo `""`; u filmu bez širokého obrázku to může být plakát na výšku: ořízněte (`PreserveAspectCrop`) |

Obrázky jsou JPEG, PNG nebo WebP (pro WebP potřebuje Qt `qt6-imageformats`). Prázdná cesta =
nakreslete náhradu. Soubor dohraného titulu může po obnovení zmizet, proto po obnovení načtěte
seznam znovu.

### Servery

`state`: `ok`, `never` (ještě se nenačetlo), `signedout`, `offline`, `auth` (přihlásit znovu),
`tls`, `identity` (na adrese odpovídá jiný server), `redirect`, `invalid`, `http`, `error`.
`error` je hotová věta k zobrazení. Chyba jednoho serveru neskryje ostatní; jeho poslední
seznam zůstává. Po novém přihlášení se seznam serveru maže a načte znovu.

Prázdné `servers` = nic není nastaveno. Prázdné `items` = není co pokračovat; shell podle
návrhu ukáže naposledy použitou aplikaci.

## Doporučený postup shellu

1. Při zobrazení domovské obrazovky (a pak zhruba po minutě) spusťte `continue --json`.
   Vrací se hned (na vývojovém PC v kontejneru kolem 70 ms se 40 položkami; na TV hardwaru
   neměřeno). Jsou-li data starší než 30 s, sám spustí obnovení na pozadí a vrátí
   `refreshing: true`.
2. Dokud je `refreshing: true`, volejte po 1 s `continue --json --no-refresh`, nebo sledujte
   soubor `$XDG_CACHE_HOME/polaris/media/updated` (mění se po každém dílčím kroku; před prvním
   obnovením neexistuje a nahrazuje se atomicky, takže sledujte adresář). Texty se objeví dřív
   než obrázky.
3. Nespouštějte `refresh` ve smyčce; běží-li už jiné obnovení, počká na něj a pak běží znovu.

## Přihlášení z rozhraní

**Jellyfin / Emby:** `add` → uloží se vypsané id → `login ID --user JMÉNO`, heslo zapsat na
stdin procesu a zavřít ho. Selže-li přihlášení, server zůstane `signedIn: false`; zkuste `login`
znovu, nebo `remove`.

**Plex:** spusťte `plex-link --json` a čtěte stdout po řádcích:

```json
{"event": "code", "code": "WXYZ", "url": "https://plex.tv/link", "expiresIn": 900}
{"event": "linked", "servers": [{"id": "plex-1", "name": "Living room"}]}
```

Po prvním řádku ukažte kód a adresu (případně QR kód); uživatel ho zadá na telefonu. Proces
čeká, dokud kód nepotvrdí nebo nevyprší (pak chyba na stderr). Zrušení = ukončit proces. Po
`linked` spusťte `refresh`. Opakované propojení stejné servery aktualizuje.

`list --json`:

```json
[{"id": "jellyfin-1", "type": "jellyfin", "name": "My jellyfin", "url": "http://192.168.1.10:8096",
  "user": "alice", "signedIn": true, "secure": false}]
```

`secure: false` = nešifrované HTTP: heslo i token jdou po síti čitelně, rozhraní by na to mělo
upozornit.

## `play ID`

`--json` vrací `{"app": "jellyfin", "opened": "details", "resumes": false}`.

U Emby a Jellyfinu s přihlášením heslem vrací `resumes: true`: rozšíření spouštěče na stránce
titulu samo jednou stiskne „Pokračovat“. U Plexu (a po přihlášení tokenem) se otevře jen
**stránka titulu**.

| Typ | Otevřená adresa | Aplikace z katalogu |
|---|---|---|
| Jellyfin | `<server>/web/index.html#/details?id=…&serverId=…` (před 10.9 `#!/details`) | `jellyfin` |
| Emby | `<server>/web/index.html#!/item?id=…&serverId=…` | `emby` |
| Plex | `https://app.plex.tv/desktop/#!/server/<stroj>/details?key=%2Flibrary%2Fmetadata%2F…` (respektuje `set-url plex`) | `plex` |

- Webový klient Emby a Jellyfinu přihlásí rozšíření spouštěče (`webapps/extension/media.js`):
  zapíše do úložiště klienta na adrese serveru stejný token, jaký má `polaris-media`. Jen
  u přihlášení heslem (zadaný token může být API klíč celého serveru), jen jednou za každé
  přihlášení (kdo se v klientu odhlásí, zůstane odhlášený). Token leží v profilu aplikace
  v domovském adresáři (`media-config.js`, práva 0600). **Na skutečném serveru nevyzkoušeno**;
  formát úložiště a tlačítko vycházejí ze zdrojů webových klientů (Emby 4.10, Jellyfin 10.10).
- Webový klient Plexu má vlastní přihlášení.
- Běží-li aplikace už, `play` ji nejdřív zavře (přeruší tím, co v ní běželo) a spustí na titulu.
  Když ji zavřít nejde, přepne na ni a skončí chybou.
- Nativní klienti (Flatpak) se nepoužívají.
- U vlastního certifikátu (`--ca-file`) mu prohlížeč nevěří; je potřeba ho přidat i do
  systému: `sudo trust anchor cert.pem` (s prohlížečem neověřeno).
- Spuštění jde přes knihovnu `polaris_launch` z `webapps/` (viz „Potřebné změny“).

## Soubory

| Cesta | Obsah |
|---|---|
| `$XDG_CONFIG_HOME/polaris/media.json` | servery a tokeny, práva **0600** |
| `$XDG_CONFIG_HOME/polaris/media-ca/<id>.pem` | kopie vlastního certifikátu |
| `$XDG_CACHE_HOME/polaris/media/` | `<id>.json`, `images/`, `updated`; adresář 0700 |

Vše je v domovském adresáři, takže při účtech jako samostatných uživatelích Linuxu má každý
účet své servery. Tokeny nejsou šifrované (chrání je jen práva souboru).

## Bezpečnost a limity

- Jen `http`/`https`; TLS se vždy ověřuje, vypnout nejde.
- Přesměrování jen v rámci stejného serveru, nebo z http na https téhož hostitele; jinam se
  token ani heslo neposílá.
- Před odesláním tokenu se bez přihlášení ověří, že na adrese je tentýž server. U HTTP to
  nebrání útočníkovi v síti, jen záměně adres.
- Časový limit 8 s na operaci a 16 s na celý požadavek; JSON do 4 MiB, obrázek do 8 MiB, typ se
  pozná z obsahu; obrázky dohromady do 200 MiB (`POLARIS_MEDIA_CACHE_MB`).
- Systémové proxy se nepoužívá. Adresu s diakritikou zadejte v podobě punycode.

### Vlastní (self-signed) certifikát

Nejlepší je důvěryhodný certifikát (například Let's Encrypt přes reverzní proxy). Jinak serveru
předejte jeho certifikát nebo certifikát vlastní autority; platí jen pro tento server:

```sh
openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj /CN=media \
    -addext "subjectAltName=IP:192.168.1.10" -keyout key.pem -out cert.pem
polaris-media connect https://192.168.1.10:8920 --ca-file cert.pem
```

Certifikát musí v `subjectAltName` obsahovat přesně tu adresu nebo jméno, které je v URL. Po
výměně certifikátu server odeberte a přidejte znovu.

## Co chybí

- Okamžité přehrání v Plexu.
- Jellyfin Quick Connect (přihlášení kódem) a nové JWT přihlášení Plexu (vyžaduje Ed25519,
  které standardní knihovna Pythonu nemá).
- Přepínání profilů Plex Home: platí uživatel, který kód potvrdil.
- Jellyfin a Emby vracejí jen rozkoukané; „další díl“ (Next Up) v seznamu není.

## Potřebné změny jinde

Provedeno: `INTERFACES.md` (komponenta), instalace v `iso/`, shell. Zbývá volba `--url` v
`polaris-launch`. Původní seznam:

- `INTERFACES.md`: komponenta `media/`, binárka `polaris-media`, tento kontrakt a soubory výše.
- `webapps`: `polaris-launch <id> --url U` (jen pro tento start), aby `play` nemusel importovat
  vnitřní knihovnu spouštěče.
- `iso`: `make -C media install DESTDIR=$dest`.
