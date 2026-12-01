#include "apps.h"

#include "config.h"
#include "process.h"

#include <QDir>
#include <QElapsedTimer>
#include <QFileInfo>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QTemporaryFile>
#include <QTimer>
#include <QUrl>

#include <algorithm>
#include <memory>

Apps::Apps(Config *config, const QString &launcher, QObject *parent)
    : QObject(parent), m_config(config), m_launcher(launcher)
{
    connect(config, &Config::changed, this, &Apps::rebuildHome);
}

QString Apps::defaultLauncher()
{
    const QString env = qEnvironmentVariable("POLARIS_LAUNCH");
    return env.isEmpty() ? QStringLiteral("polaris-launch") : env;
}

QString Apps::normaliseUrl(const QString &input)
{
    QString s = input.trimmed();
    static const QRegularExpression space(QStringLiteral("\\s"));
    if (s.isEmpty() || s.contains(space))
        return {};
    if (!s.contains(QLatin1String("://"))) {
        // "javascript:..." and friends have a scheme but no "//"; "host:port" is fine
        static const QRegularExpression scheme(QStringLiteral("^[a-zA-Z][a-zA-Z0-9+.-]*:(?![0-9])"));
        if (scheme.match(s).hasMatch())
            return {};
        s.prepend(QStringLiteral("https://"));
    }
    const QUrl u(s, QUrl::StrictMode);
    if (!u.isValid() || (u.scheme() != QLatin1String("http") && u.scheme() != QLatin1String("https")))
        return {};
    const QString host = u.host();
    if (host.isEmpty()
        || (!host.contains(QLatin1Char('.')) && !host.contains(QLatin1Char(':')) && host != QLatin1String("localhost")))
        return {};
    return s;
}

static QString hexColor(const QJsonValue &v, const QString &fallback)
{
    static const QRegularExpression hex(QStringLiteral("^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"));
    return hex.match(v.toString()).hasMatch() ? v.toString() : fallback;
}

void Apps::setListJson(const QByteArray &json)
{
    const auto doc = QJsonDocument::fromJson(json);
    if (!doc.isArray()) {
        setError(tr("The application list could not be read."));
        return;
    }
    QVariantList next;
    QStringList seen;
    const auto entries = doc.array();
    for (const auto &e : entries) {
        QJsonObject o = e.toObject();
        const QString id = o.value("id").toString();
        if (id.isEmpty() || id.startsWith(QLatin1Char('-')) || seen.contains(id))
            continue;
        seen << id;
        if (o.value("name").toString().isEmpty())
            o.insert("name", id);
        o.insert("color", hexColor(o.value("color"), QStringLiteral("#2a2f3b")));
        o.insert("textColor", hexColor(o.value("textColor"), QStringLiteral("#ffffff")));
        if (!o.value("kind").isString())
            o.insert("kind", "web");
        if (!o.value("category").isString())
            o.insert("category", "custom");
        o.insert("installed", o.value("installed").toBool(o.value("kind").toString() == QLatin1String("web")));
        o.insert("custom", o.value("custom").toBool());
        o.insert("default", o.value("default").toBool());
        const QString icon = o.value("icon").toString();
        QString iconUrl;
        if (!icon.isEmpty() && QDir::isAbsolutePath(icon) && QFileInfo(icon).isFile())
            iconUrl = QUrl::fromLocalFile(icon).toString();
        o.insert("icon", iconUrl);
        next << o.toVariantMap();
    }
    setError({});
    if (next != m_all) {
        m_all = next;
        emit appsChanged();
    }
    rebuildHome();
    rebuildRecent();
}

void Apps::setRecentJson(const QByteArray &json)
{
    m_recentRaw.clear();
    const auto entries = QJsonDocument::fromJson(json).array();
    for (const auto &e : entries) {
        const QJsonObject o = e.toObject();
        if (!o.value("id").toString().isEmpty())
            m_recentRaw.append({o.value("id").toString(), qint64(o.value("lastUsed").toDouble())});
    }
    std::stable_sort(m_recentRaw.begin(), m_recentRaw.end(),
                     [](const auto &a, const auto &b) { return a.second > b.second; });
    rebuildRecent();
}

void Apps::rebuildRecent()
{
    QVariantList next;
    for (const auto &entry : std::as_const(m_recentRaw)) {
        QVariantMap a = app(entry.first);
        if (a.isEmpty() || !a.value("installed").toBool())
            continue;
        a.insert("lastUsed", entry.second);
        next << a;
        if (next.size() >= 8)
            break;
    }
    if (next != m_recent) {
        m_recent = next;
        emit recentChanged();
    }
}

QVariantMap Apps::app(const QString &id) const
{
    for (const auto &v : m_all)
        if (v.toMap().value("id").toString() == id)
            return v.toMap();
    return {};
}

// Window app_ids are chosen by the applications themselves, so this is a best-effort match.
QVariantMap Apps::appForWindow(const QString &appId, const QString &title) const
{
    const QString a = appId.toLower(), t = title.toLower();
    auto find = [this](auto pred) -> QVariantMap {
        for (const auto &v : m_all)
            if (pred(v.toMap()))
                return v.toMap();
        return {};
    };
    QVariantMap r = find([&](const QVariantMap &m) {
        const QString id = m.value("id").toString().toLower();
        const QString flatpak = m.value("flatpak").toMap().value("appId").toString().toLower();
        return a == id || a == QLatin1String("polaris-") + id || (!flatpak.isEmpty() && a == flatpak);
    });
    if (r.isEmpty())
        r = find([&](const QVariantMap &m) {
            const QString host = QUrl(m.value("web").toMap().value("url").toString()).host().toLower();
            return !host.isEmpty() && a.contains(host);
        });
    if (r.isEmpty())
        r = find([&](const QVariantMap &m) {
            const QString id = m.value("id").toString().toLower();
            return id.size() > 3 && a.contains(id);
        });
    if (r.isEmpty())
        r = find([&](const QVariantMap &m) { return t == m.value("name").toString().toLower(); });
    return r;
}

// installed applications first, then web pages, then what still has to be downloaded
static int preference(const QVariantMap &m)
{
    if (!m.value("installed").toBool())
        return 0;
    return m.value("kind").toString() == QLatin1String("web") ? 1 : 2;
}

QVariantList Apps::grouped(const QVariantList &apps) const
{
    QVariantList out;
    QHash<QString, int> seen; // family -> position in "out"
    for (const auto &v : apps) {
        const QVariantMap m = v.toMap();
        const QString family = m.value("family").toString();
        if (family.isEmpty() || !seen.contains(family)) {
            if (!family.isEmpty())
                seen.insert(family, out.size());
            out << v;
        } else if (preference(m) > preference(out.at(seen.value(family)).toMap())) {
            out[seen.value(family)] = v;
        }
    }
    return out;
}

QVariantList Apps::variants(const QString &id) const
{
    const QString family = app(id).value("family").toString();
    QVariantList out;
    if (family.isEmpty())
        return out;
    for (const auto &v : m_all)
        if (v.toMap().value("family").toString() == family && v.toMap().value("id").toString() != id)
            out << v;
    return out;
}

QStringList Apps::homeIds() const
{
    QStringList ids;
    const QStringList favorites = m_config->value("ui.favorites").toStringList();
    for (const auto &id : favorites)
        if (!app(id).isEmpty())
            ids << id;
    if (ids.isEmpty())
        for (const auto &v : m_all) {
            const auto m = v.toMap();
            if (m.value("default").toBool() && m.value("installed").toBool())
                ids << m.value("id").toString();
        }
    return ids;
}

void Apps::rebuildHome()
{
    QVariantList next;
    const QStringList ids = homeIds();
    for (const auto &id : ids)
        next << app(id);
    if (next != m_home) {
        m_home = next;
        emit homeChanged();
    }
}

bool Apps::isOnHome(const QString &id) const
{
    return homeIds().contains(id);
}

QStringList Apps::editableFavorites() const
{
    QStringList favorites = m_config->value("ui.favorites").toStringList();
    const bool anyKnown = std::any_of(favorites.begin(), favorites.end(),
                                      [this](const QString &id) { return !app(id).isEmpty(); });
    if (!anyKnown) // first edit: start from what is currently shown
        favorites << homeIds();
    return favorites;
}

void Apps::saveFavorites(const QStringList &ids)
{
    m_config->set(QStringLiteral("ui.favorites"), ids);
    rebuildHome();
}

void Apps::addToHome(const QString &id)
{
    if (app(id).isEmpty() || isOnHome(id))
        return;
    QStringList f = editableFavorites();
    f.removeAll(id);
    f << id;
    saveFavorites(f);
}

bool Apps::removeFromHome(const QString &id)
{
    const QStringList shown = homeIds();
    if (!shown.contains(id) || shown.size() <= 1)
        return false;
    QStringList f = editableFavorites();
    f.removeAll(id);
    saveFavorites(f);
    return true;
}

bool Apps::moveOnHome(const QString &id, int delta)
{
    const QStringList shown = homeIds();
    const int from = shown.indexOf(id);
    const int to = from + delta;
    if (from < 0 || to < 0 || to >= shown.size() || delta == 0)
        return false;
    QStringList order = shown;
    order.move(from, to);
    // write the new visible order into the slots held by visible ids
    QStringList f = editableFavorites();
    int next = 0;
    for (QString &entry : f)
        if (shown.contains(entry))
            entry = order.at(next++);
    saveFavorites(f);
    return true;
}

void Apps::moveToStart(const QString &id)
{
    const int at = homeIds().indexOf(id);
    if (at > 0)
        moveOnHome(id, -at);
}

void Apps::setError(const QString &e)
{
    if (e != m_error) {
        m_error = e;
        emit errorChanged();
    }
}

void Apps::refresh()
{
    if (m_refreshing) {
        m_refreshAgain = true;
        return;
    }
    m_refreshing = true;
    proc::run(this, m_launcher, {"list", "--json"}, [this](const proc::Result &list) {
        if (list.ok())
            setListJson(list.out.toUtf8());
        else
            setError(list.message() + (list.started ? QString() : QStringLiteral(" (polaris-launch)")));
        proc::run(this, m_launcher, {"recent", "--json"}, [this](const proc::Result &recent) {
            if (recent.ok())
                setRecentJson(recent.out.toUtf8());
            m_refreshing = false;
            if (!m_loaded) {
                m_loaded = true;
                emit loadedChanged();
            }
            if (std::exchange(m_refreshAgain, false))
                refresh();
        });
    });
}

// polaris-launch may exec the application itself, so a launched process is never
// timed out or killed, and its stderr goes to a file rather than a pipe to us.
void Apps::spawn(const QString &id, const QString &program, const QStringList &args)
{
    auto *p = new QProcess; // intentionally unparented: must outlive the shell
    auto log = std::make_shared<QTemporaryFile>();
    if (log->open())
        p->setStandardErrorFile(log->fileName());
    else
        p->setStandardErrorFile(QProcess::nullDevice());
    p->setStandardInputFile(QProcess::nullDevice());
    p->setStandardOutputFile(QProcess::nullDevice());
    auto clock = std::make_shared<QElapsedTimer>();
    clock->start();
    connect(p, &QProcess::finished, this, [this, p, log, clock, id, program](int code, QProcess::ExitStatus status) {
        const bool ok = code == 0 && status == QProcess::NormalExit;
        if (ok || clock->elapsed() < 20000) { // a later crash of the application is not a launch error
            proc::Result r;
            r.program = program;
            r.started = true;
            r.exitCode = code;
            QFile f(log->fileName());
            if (f.open(QIODevice::ReadOnly))
                r.err = QString::fromUtf8(f.readAll().right(2000));
            emit actionFinished(QStringLiteral("launch"), id, ok, ok ? QString() : r.message());
        }
        p->deleteLater();
        refresh();
    });
    connect(p, &QProcess::errorOccurred, this, [this, p, id, program](QProcess::ProcessError e) {
        if (e != QProcess::FailedToStart)
            return;
        proc::Result r;
        r.program = program;
        emit actionFinished(QStringLiteral("launch"), id, false, r.message());
        p->deleteLater();
    }, Qt::QueuedConnection);
    p->start(program, args);
    QTimer::singleShot(2500, this, &Apps::refresh); // pick up the new "recent" entry
}

void Apps::launch(const QString &id)
{
    if (id.isEmpty() || id.startsWith(QLatin1Char('-')))
        return;
    spawn(id, m_launcher, {id});
}

void Apps::openBazaar()
{
    if (!app(QStringLiteral("bazaar")).isEmpty())
        launch(QStringLiteral("bazaar"));
    else
        spawn(QStringLiteral("bazaar"), QStringLiteral("flatpak"), {"run", "io.github.kolunmi.Bazaar"});
}

void Apps::act(const QString &action, const QString &id, const QStringList &args, int timeoutMs)
{
    if (!id.isEmpty()) {
        if (m_busy.contains(id))
            return;
        m_busy << id;
        emit busyChanged();
    }
    std::function<void(const QByteArray &)> output;
    if (action == QLatin1String("install")) {
        auto pending = std::make_shared<QByteArray>();
        output = [this, id, pending](const QByteArray &chunk) {
            *pending += chunk;
            for (int end; (end = pending->indexOf('\n')) >= 0; pending->remove(0, end + 1)) {
                const QByteArray line = pending->left(end).trimmed();
                bool ok = false;
                const int percent = line.startsWith("progress ") ? line.mid(9).toInt(&ok) : 0;
                if (ok) {
                    m_progress.insert(id, qBound(0, percent, 100));
                    emit progressChanged();
                }
            }
        };
    }
    proc::run(this, m_launcher, args, [this, action, id](const proc::Result &r) {
        if (m_progress.remove(id))
            emit progressChanged();
        if (m_busy.removeAll(id))
            emit busyChanged();
        emit actionFinished(action, id, r.ok(), r.ok() ? QString() : r.message());
        if (action.startsWith(QLatin1String("engine-")))
            refreshEngines();
        else
            refresh();
    }, timeoutMs, {}, output);
}

void Apps::refreshEngines()
{
    if (m_enginesBusy) {
        m_enginesAgain = true; // the answer on the way may predate the change
        return;
    }
    m_enginesBusy = true;
    proc::run(this, m_launcher, {"engine", "status", "--json"}, [this](const proc::Result &r) {
        m_enginesBusy = false;
        const auto next = QJsonDocument::fromJson(r.out.toUtf8()).object().toVariantMap();
        if (r.ok() && next != m_engines) {
            m_engines = next;
            emit enginesChanged();
        }
        if (std::exchange(m_enginesAgain, false))
            refreshEngines();
    });
}

// "engine:..." cannot collide with an application id, which has no colon
void Apps::installEngine(const QString &name)
{
    act("engine-install", "engine:" + name, {"engine", "install", name}, 0);
}

void Apps::uninstallEngine(const QString &name)
{
    act("engine-uninstall", "engine:" + name, {"engine", "uninstall", name}, 60000);
}

void Apps::install(const QString &id) { act("install", id, {"install", id, "--progress"}, 0); }
void Apps::uninstall(const QString &id) { act("uninstall", id, {"uninstall", id}, 0); }
void Apps::remove(const QString &id) { act("remove", id, {"remove", id}, 30000); }

void Apps::setServerUrl(const QString &id, const QString &url)
{
    // An empty input clears the address; anything else must be a web address.
    const QString u = url.trimmed().isEmpty() ? QString() : normaliseUrl(url);
    if (u.isEmpty() && !url.trimmed().isEmpty()) {
        emit actionFinished("set-url", id, false, tr("Enter a valid web address."));
        return;
    }
    act("set-url", id, {"set-url", id, "--url", u}, 30000);
}

void Apps::addCustom(const QString &name, const QString &url, const QString &color)
{
    QString n = name.trimmed();
    while (n.startsWith(QLatin1Char('-')))
        n.remove(0, 1);
    const QString u = normaliseUrl(url);
    if (n.isEmpty() || u.isEmpty()) {
        emit actionFinished("add", {}, false, tr("Enter a name and a valid web address."));
        return;
    }
    QStringList args{"add", "--name", n, "--url", u};
    if (!color.isEmpty())
        args << "--color" << color;
    act("add", {}, args, 30000);
}
