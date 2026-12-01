# accounts: účty a přihlášení PolarisOS

Kontrakt pro rozhraní, bezpečnostní model a potřebné změny ISO: `../docs/ACCOUNTS.md`.

```sh
make check                      # pytest, bez rootu
make install DESTDIR=... PREFIX=/usr
sh tests/integration/run.sh     # jen v dočasném kontejneru jako root, viz hlavička
```
