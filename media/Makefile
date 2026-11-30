PREFIX ?= /usr
DESTDIR ?=

BIN = $(DESTDIR)$(PREFIX)/bin
SHARE = $(DESTDIR)$(PREFIX)/share/polaris/media

.PHONY: all install check

all:

install:
	install -Dm755 bin/polaris-media "$(BIN)/polaris-media"
	install -d "$(SHARE)/lib/polaris_media"
	install -m644 lib/polaris_media/*.py "$(SHARE)/lib/polaris_media/"

check:
	python -m pytest -q -p no:cacheprovider tests
