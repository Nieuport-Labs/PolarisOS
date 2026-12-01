PREFIX ?= /usr
DESTDIR ?=

LIB = $(DESTDIR)$(PREFIX)/lib/polaris/install

.PHONY: all install check

all:

install:
	install -Dm755 bin/polaris-install "$(DESTDIR)$(PREFIX)/bin/polaris-install"
	install -d "$(LIB)/polaris_install"
	install -m644 lib/polaris_install/*.py "$(LIB)/polaris_install/"
	install -Dm644 data/polaris-install@.service "$(DESTDIR)$(PREFIX)/lib/systemd/system/polaris-install@.service"
	install -Dm644 data/52-polaris-install.rules "$(DESTDIR)$(PREFIX)/share/polkit-1/rules.d/52-polaris-install.rules"

check:
	python -m pytest -q -p no:cacheprovider tests
