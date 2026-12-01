PREFIX ?= /usr
SYSCONFDIR ?= /etc
DESTDIR ?=

BIN = $(PREFIX)/bin
LIB = $(PREFIX)/lib/polaris/accounts
LIBEXEC = $(PREFIX)/lib/polaris/accounts
UNITS = $(PREFIX)/lib/systemd/system

PROGRAMS = polaris-greet polaris-accounts polaris-session-run polaris-session-ctl
HELPERS = polaris-accountsd polaris-pam polaris-greetd-config
SUBST = sed -e 's|@LIBDIR@|$(LIB)|g' -e 's|@LIBEXECDIR@|$(LIBEXEC)|g'
# $(call generate,source,target,mode)
generate = install -d "$(dir $(DESTDIR)$(2))" && $(SUBST) $(1) > "$(DESTDIR)$(2)" && chmod $(3) "$(DESTDIR)$(2)"

.PHONY: all install check

all:

install:
	install -d "$(DESTDIR)$(LIB)/polaris_accounts"
	install -m644 lib/polaris_accounts/*.py "$(DESTDIR)$(LIB)/polaris_accounts/"
	for p in $(PROGRAMS); do $(call generate,bin/$$p,$(BIN)/$$p,755) || exit 1; done
	for p in $(HELPERS); do $(call generate,libexec/$$p,$(LIBEXEC)/$$p,755) || exit 1; done
	$(call generate,data/pam/polaris-login,$(SYSCONFDIR)/pam.d/polaris-login,644)
	$(call generate,data/systemd/polaris-accounts.socket,$(UNITS)/polaris-accounts.socket,644)
	$(call generate,data/systemd/polaris-accounts.service,$(UNITS)/polaris-accounts.service,644)
	$(call generate,data/systemd/polaris-greetd-config.service,$(UNITS)/polaris-greetd-config.service,644)
	install -Dm644 data/greetd.service.d/50-polaris-accounts.conf "$(DESTDIR)$(UNITS)/greetd.service.d/50-polaris-accounts.conf"
	install -Dm644 data/polaris.desktop "$(DESTDIR)$(PREFIX)/share/wayland-sessions/polaris.desktop"
	install -Dm755 data/polaris-greeter-session "$(DESTDIR)$(BIN)/polaris-greeter-session"
	install -Dm644 data/polaris-accounts.tmpfiles "$(DESTDIR)$(PREFIX)/lib/tmpfiles.d/polaris-accounts.conf"
	install -Dm644 data/polaris-accounts.sysusers "$(DESTDIR)$(PREFIX)/lib/sysusers.d/polaris-accounts.conf"
	install -Dm644 data/51-polaris-accounts.rules "$(DESTDIR)$(PREFIX)/share/polkit-1/rules.d/51-polaris-accounts.rules"

check:
	python -m pytest -q -p no:cacheprovider tests
