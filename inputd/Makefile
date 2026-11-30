PREFIX ?= /usr
DESTDIR ?=
PYTHON ?= python3

BINDIR = $(PREFIX)/bin
PKGDIR = $(PREFIX)/share/polaris/inputd
UNITDIR = $(PREFIX)/lib/systemd/user
UDEVDIR = $(PREFIX)/lib/udev/rules.d
MODULESDIR = $(PREFIX)/lib/modules-load.d

.PHONY: all install test ui-check

all:
	@echo "Nothing to build.  Targets: install, test, ui-check"

install:
	install -d "$(DESTDIR)$(PKGDIR)/polaris_inputd/web" "$(DESTDIR)$(BINDIR)" "$(DESTDIR)$(UNITDIR)"
	install -m 644 polaris_inputd/*.py "$(DESTDIR)$(PKGDIR)/polaris_inputd/"
	install -m 644 polaris_inputd/web/* "$(DESTDIR)$(PKGDIR)/polaris_inputd/web/"
	install -m 644 README.md "$(DESTDIR)$(PKGDIR)/README.md"
	sed 's|@PKGDIR@|$(PKGDIR)|' data/polaris-inputd.in > "$(DESTDIR)$(BINDIR)/polaris-inputd"
	chmod 755 "$(DESTDIR)$(BINDIR)/polaris-inputd"
	sed 's|@BINDIR@|$(BINDIR)|' data/polaris-inputd.service.in > "$(DESTDIR)$(UNITDIR)/polaris-inputd.service"
	chmod 644 "$(DESTDIR)$(UNITDIR)/polaris-inputd.service"
	install -D -m 644 data/70-polaris-inputd.rules "$(DESTDIR)$(UDEVDIR)/70-polaris-inputd.rules"
	install -D -m 644 data/71-polaris-power-key.rules "$(DESTDIR)$(UDEVDIR)/71-polaris-power-key.rules"
	install -D -m 644 data/polaris-inputd.modules.conf "$(DESTDIR)$(MODULESDIR)/polaris-inputd.conf"

test:
	$(PYTHON) -m pytest -q

ui-check:
	$(PYTHON) tools/ui_check.py
