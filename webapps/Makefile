PREFIX ?= /usr
SYSCONFDIR ?= /etc
DESTDIR ?=
# Optional: directory with an unpacked uBlock Origin Lite (Chromium build).
UBOL ?=

BIN = $(DESTDIR)$(PREFIX)/bin
SHARE = $(DESTDIR)$(PREFIX)/share/polaris/webapps
APPS = $(DESTDIR)$(PREFIX)/share/polaris/apps
ETC = $(DESTDIR)$(SYSCONFDIR)

.PHONY: all install check

all:

install:
	install -Dm755 bin/polaris-launch "$(BIN)/polaris-launch"
	install -d "$(SHARE)/lib/polaris_launch" "$(SHARE)/extension" "$(APPS)"
	install -m644 lib/polaris_launch/*.py "$(SHARE)/lib/polaris_launch/"
	install -m644 extension/*.js extension/*.json "$(SHARE)/extension/"
	cp -r --no-preserve=mode,ownership apps/. "$(APPS)/"
	install -Dm644 policies/chromium.json "$(ETC)/chromium/policies/managed/polaris.json"
	install -Dm644 policies/brave.json "$(ETC)/brave/policies/managed/polaris.json"
ifneq ($(UBOL),)
	test -f "$(UBOL)/manifest.json"
	install -d "$(SHARE)/ubol"
	cp -r --no-preserve=mode,ownership "$(UBOL)/." "$(SHARE)/ubol/"
endif

check:
	python -m pytest -q -p no:cacheprovider tests
	node --test tests/js/*.js
