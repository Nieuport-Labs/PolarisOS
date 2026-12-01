"""Error codes of the account protocol. Messages are fixed text: never put input in them."""

MESSAGES = {
    "admin_auth_required": "Potvrď změnu PINem správce.",
    "bad_image": "Obrázek musí být PNG nebo JPEG přiměřené velikosti.",
    "bad_name": "Jméno musí mít 1 až 32 viditelných znaků.",
    "bad_pin": "Špatný PIN.",
    "bad_pin_format": "PIN musí mít 4 až 8 číslic.",
    "bad_request": "Neplatný požadavek.",
    "bad_session": "Toto prostředí nelze spustit.",
    "busy": "Účet je právě přihlášený. Nejdřív ho odhlas a chvíli počkej.",
    "current_pin_required": "Zadej současný PIN.",
    "first_run": "Nejdřív je potřeba vytvořit účet správce.",
    "forbidden": "Na tohle nemáš oprávnění.",
    "greetd": "Přihlašovací služba neodpovídá nebo relaci odmítla.",
    "internal": "Něco se pokazilo.",
    "last_admin": "Poslední účet správce nelze odebrat.",
    "locked": "Příliš mnoho špatných pokusů.",
    "name_taken": "Účet s tímto jménem už existuje.",
    "not_first_run": "Zařízení už účet má.",
    "not_found": "Účet neexistuje.",
    "overloaded": "Služba účtů je zaneprázdněná, zkus to znovu.",
    "own_account": "Vlastní přihlášený účet nelze smazat.",
    "pin_required": "Zadej PIN.",
    "protocol": "Neočekávaná odpověď přihlašovací služby.",
    "system": "Systém operaci odmítl.",
    "too_large": "Požadavek je příliš velký.",
    "too_many": "Dosažen nejvyšší počet účtů.",
    "unavailable": "Služba účtů neběží.",
}


def wait_text(seconds):
    return f"{seconds} s" if seconds < 60 else f"{-(-seconds // 60)} min"


def reply(code, **extra):
    message = MESSAGES[code]
    if code == "locked" and extra.get("retry_after"):
        message = f"{message} Zkus to znovu za {wait_text(extra['retry_after'])}."
    elif code == "bad_pin" and extra.get("attempts_left"):
        message = f"{message} Zbývající pokusy před pauzou: {extra['attempts_left']}."
    return {"ok": False, "error": code, "message": message, **extra}


class Failure(Exception):
    def __init__(self, code, **extra):
        super().__init__(code)
        self.code, self.extra = code, extra
