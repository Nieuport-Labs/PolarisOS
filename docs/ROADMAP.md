# Co dál: návrhy a cesta k plnohodnotné distribuci

Stav k 1. 12. 2026. Velikost: **S** hodiny, **M** jeden den, **L** několik dní práce.
Odhady jsou hrubé a nepočítají s laděním na hardwaru.

## 1. Dopracovat to, co už je

| Priorita | Co | Proč | Velikost |
|---|---|---|---|
| 1 | Test na skutečném hardwaru (Intel Skylake, AMD): grafika, HDMI, zvuk, uspání | nic zatím neběželo mimo virtuál a kontejner | M |
| 1 | Plynulost videa a hardwarové dekódování (VA-API), cena rozmazání v rozhraní | hlavní účel televizního systému, neměřeno | M |
| 1 | Netflix, Disney+, Max, Prime: Widevine, přehrání, skutečné rozlišení | bez toho nemá TV OS smysl; neověřeno | M |
| 1 | Přihlášení k Emby na skutečném serveru, obrázky, otevření titulu | ověřeno jen proti napodobenině | S |
| 2 | „Pokračovat“ má rovnou spustit přehrávání, ne jen stránku titulu | nyní o krok navíc; možná přes nativní přehrávač (mpv / Jellyfin Media Player) | M |
| 2 | Vlastní psaní místo `wtype` (správné fyzické kódy kláves) | může vadit hrám a GeForce NOW | M |
| 2 | Klávesnice na obrazovce: ovládání ovladačem, posunutí aplikace, aby nezakrývala pole | z gauče bez myši nejde použít | M |
| 2 | Rozložení klávesnice, jazyk a časové pásmo v průvodci | rozložení je pevně české | M |
| 2 | Překlad chybových hlášek služby účtů do angličtiny | jsou jen česky | S |
| 2 | Loga Emby a Moonlight, profilový obrázek už v průvodci | chybí | S |
| 3 | Občasné nereagování compositoru na ukončení v testech | příčina neznámá | M |
| 2 | Domovská obrazovka bez rozkoukaného obsahu je skoro černá | po instalaci vypadá prázdně; dát výchozí obraz nebo doporučení | S |
| 2 | Karty účtů a další seznamy: šipka stisknutá hned po zobrazení může přeskočit na špatnou položku | projevilo se v testu, člověk to sotva stihne | S |
| 3 | Upozornění, když má správce účet bez PINu | jinak může účty spravovat kdokoli u televize | S |

## 2. Co chybí k plnohodnotné distribuci

### Instalace a aktualizace (bez toho to není distribuce)
| Co | Poznámka | Velikost |
|---|---|---|
| **Instalátor na disk** ovládaný ovladačem | výběr disku s potvrzením, celý disk / vedle Windows; trvalé `/var/lib/polaris`; obnova zapomenutého PINu | L |
| **Balíčky PKGBUILD** místo kopírování souborů do obrazu | podmínka pro aktualizace | M |
| **Vlastní podepsaný repozitář** a sestavování v CI (GitHub Actions) | podepisovací klíč musí držet člověk | M |
| **Aktualizace z rozhraní** s možností vrátit se zpět | např. btrfs snímky | L |
| Ovladače: NVIDIA, Wi-Fi čipy, firmware | výběr při instalaci | M |
| Secure Boot | podepsané zavádění | L |

### Systém
| Co | Velikost |
|---|---|
| Uspání a probuzení, vypínání obrazovky, spořič | M |
| Nastavení rozlišení, obnovovací frekvence, HDR a měřítka; více monitorů | M |
| Zvuk: výběr HDMI výstupu, prostorový zvuk, passthrough pro AV receiver | M |
| Úvodní obrazovka při startu (Plymouth) | S |
| Repozitář Flathub předem v Bazaaru; Steam (multilib), volitelně Brave | S |
| Firewall; kořenový účet bez prázdného hesla (dnes jen pro live ISO) | S |
| Hlášení chyb a protokoly dostupné z rozhraní, režim obnovy | M |
| Párování ovladačů a klávesnic přes Bluetooth s PINem | M |

### Projekt
| Co | Poznámka |
|---|---|
| Licence | GPL-3.0 (hotovo); zbývá hlavička u zdrojových souborů a přehled licencí v ISO |
| Ochranné známky | loga služeb ověřit nebo před zveřejněním odstranit |
| Název | prověřit, že „PolarisOS“ nekoliduje s existujícím projektem či značkou |
| Bezpečnostní kontrola | služba účtů, přihlašování a mobilní ovladač před vydáním projít nezávisle |
| Web, návody, vydávací proces, zpětná vazba | |

## 3. Co se dá přidat (nápady)

| Nápad | Přínos | Velikost |
|---|---|---|
| Jednotné vyhledávání (aplikace, Emby/Jellyfin knihovna) | jeden vstup pro všechno | M |
| Procházení knihovny serveru přímo v rozhraní (nově přidané, filmy, seriály) | víc skutečné televize, méně webů | L |
| Hlasové vyhledávání přes mobil | pohodlí | M |
| Nativní mobilní aplikace jako ovladač, šifrované spojení | bezpečnější než web po HTTP | L |
| Příjem obrazu z telefonu (AirPlay / Cast alternativy) | často očekávané; právně a technicky citlivé | L |
| Rodičovská kontrola: povolené aplikace, časové limity | dětský účet dnes omezuje jen správu | M |
| Obchod s balíčky aplikací od komunity, podepisování | rozšiřitelnost | L |
| Živá TV a IPTV (Kodi / vlastní přehrávač) | náhrada set-top boxu | L |
| Spořič s fotografiemi, widgety (počasí, oznámení) | příjemnost | M |
| Wake-on-LAN, ovládání z Home Assistant | domácí automatizace | S |

## Doporučené pořadí
1. Hardware, video a streamovací služby (rozhodne, jestli je architektura v pořádku).
2. Instalátor a balíčky.
3. Aktualizace a repozitář.
4. Dotažení ovládání z gauče (klávesnice, vyhledávání, přehrávání z Emby).
5. Licence, známky, bezpečnostní kontrola a první veřejné vydání.
