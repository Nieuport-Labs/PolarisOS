PREFIX ?= /usr
DESTDIR ?=

LIB = $(DESTDIR)$(PREFIX)/lib/polaris/update

.PHONY: all install check

all:

install:
	install -Dm755 bin/polaris-update "$(DESTDIR)$(PREFIX)/bin/polaris-update"
	install -d "$(LIB)/polaris_update"
	install -m644 lib/polaris_update/*.py "$(LIB)/polaris_update/"
	install -Dm644 data/polaris-update.service "$(DESTDIR)$(PREFIX)/lib/systemd/system/polaris-update.service"
	install -Dm644 data/53-polaris-update.rules "$(DESTDIR)$(PREFIX)/share/polkit-1/rules.d/53-polaris-update.rules"

check:
	python -m pytest -q -p no:cacheprovider tests
