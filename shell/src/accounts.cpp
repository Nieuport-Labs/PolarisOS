#include "accounts.h"

#include "process.h"

#include <QBuffer>
#include <QImage>
#include <QImageReader>
#include <QJSEngine>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPointer>
#include <QStandardPaths>
#include <QTimer>

// The service allows 6 MiB; avatars are limited to 512 KiB and 1024 x 1024.
static constexpr int kAvatarSide = 512;
static constexpr int kAvatarBytes = 512 * 1024;

Accounts::Programs Accounts::Programs::fromEnvironment()
{
    return {qEnvironmentVariable("POLARIS_ACCOUNTS", QStringLiteral("polaris-accounts")),
            qEnvironmentVariable("POLARIS_GREET", QStringLiteral("polaris-greet")),
            qEnvironmentVariable("POLARIS_SESSION_CTL", QStringLiteral("polaris-session-ctl"))};
}

Accounts::Accounts(const Programs &programs, QObject *parent) : QObject(parent), m_programs(programs)
{
    m_installed = !m_programs.accounts.isEmpty()
        && !QStandardPaths::findExecutable(m_programs.accounts).isEmpty();
}

// The service writes finished Czech sentences; the interface needs both languages,
// so the text follows from the error code.
QString Accounts::errorText(const QVariantMap &reply) const
{
    const QString code = reply.value(QStringLiteral("error")).toString();
    const int wait = reply.value(QStringLiteral("retry_after")).toInt();
    if (code == QLatin1String("admin_auth_required"))
        return tr("An administrator has to confirm this with their PIN.");
    if (code == QLatin1String("bad_pin")) {
        const QVariant left = reply.value(QStringLiteral("attempts_left"));
        return left.isValid() && left.toInt() > 0
            ? tr("Wrong PIN. Attempts left before a pause: %1.").arg(left.toInt())
            : tr("Wrong PIN.");
    }
    if (code == QLatin1String("locked"))
        return wait > 0 ? tr("Too many wrong attempts. Try again in %1.").arg(waitText(wait))
                        : tr("Too many wrong attempts.");
    if (code == QLatin1String("pin_required"))
        return tr("Enter the PIN.");
    if (code == QLatin1String("current_pin_required"))
        return tr("Enter the current PIN.");
    if (code == QLatin1String("bad_pin_format"))
        return tr("A PIN has 4 to 8 digits.");
    if (code == QLatin1String("bad_name"))
        return tr("A name has 1 to 32 visible characters.");
    if (code == QLatin1String("name_taken"))
        return tr("An account with this name already exists.");
    if (code == QLatin1String("bad_image"))
        return tr("The picture has to be a PNG or JPEG file of a reasonable size.");
    if (code == QLatin1String("bad_session"))
        return tr("This environment cannot be started.");
    if (code == QLatin1String("forbidden"))
        return tr("You are not allowed to do this.");
    if (code == QLatin1String("first_run"))
        return tr("An administrator account has to be created first.");
    if (code == QLatin1String("not_first_run"))
        return tr("This device already has an account.");
    if (code == QLatin1String("last_admin"))
        return tr("The last administrator cannot be removed.");
    if (code == QLatin1String("own_account"))
        return tr("You cannot delete the account you are signed in with.");
    if (code == QLatin1String("busy"))
        return tr("The account is signed in. Sign it out first and wait a moment.");
    if (code == QLatin1String("not_found"))
        return tr("The account does not exist.");
    if (code == QLatin1String("too_many"))
        return tr("The highest number of accounts has been reached.");
    if (code == QLatin1String("overloaded"))
        return tr("The account service is busy, try again.");
    if (code == QLatin1String("system"))
        return tr("The system refused the operation.");
    if (code == QLatin1String("unavailable"))
        return tr("The account service is not running.");
    if (code == QLatin1String("greetd") || code == QLatin1String("protocol"))
        return tr("The login service did not answer or refused the session.");
    return tr("Something went wrong.");
}

QString Accounts::waitText(int seconds) const
{
    return seconds < 60 ? tr("%1 s").arg(qMax(0, seconds)) : tr("%1 min").arg((seconds + 59) / 60);
}

QVariantMap Accounts::parse(const QString &output, const QString &fallback) const
{
    const auto doc = QJsonDocument::fromJson(output.trimmed().toUtf8());
    QVariantMap reply = doc.object().toVariantMap();
    if (reply.value(QStringLiteral("ok")).typeId() != QMetaType::Bool)
        reply = {{"ok", false}, {"error", fallback}};
    if (!reply.value(QStringLiteral("ok")).toBool())
        reply.insert(QStringLiteral("text"), errorText(reply));
    return reply;
}

void Accounts::send(const QVariantMap &request, QObject *context, Reply done)
{
    QPointer<QObject> owner(context);
    auto finish = [owner, done](const QVariantMap &reply) {
        if (owner && done)
            done(reply);
    };
    if (!m_installed) {
        const QVariantMap reply = parse(QString(), QStringLiteral("unavailable"));
        QTimer::singleShot(0, this, [finish, reply] { finish(reply); });
        return;
    }
    const QByteArray input = QJsonDocument(QJsonObject::fromVariantMap(request)).toJson(QJsonDocument::Compact);
    proc::run(this, m_programs.accounts, {QStringLiteral("request")}, [this, finish](const proc::Result &r) {
        finish(parse(r.started && !r.timedOut ? r.out : QString(), QStringLiteral("unavailable")));
    }, 160000, input);
}

// Calls a script function of a screen with the reply, if the screen is still there.
static Accounts::Reply scriptReply(QObject *owner, const QJSValue &done)
{
    QPointer<QObject> guard(owner);
    return [guard, done](const QVariantMap &reply) {
        if (!guard || !done.isCallable())
            return;
        QJSEngine *engine = qjsEngine(guard);
        if (!engine)
            return;
        const QJSValue result = QJSValue(done).call({engine->toScriptValue(reply)});
        if (result.isError())
            qWarning().noquote() << "accounts.qml callback:" << result.toString();
    };
}

void Accounts::request(QObject *owner, const QVariantMap &request, const QJSValue &done)
{
    const QString op = request.value(QStringLiteral("op")).toString();
    const bool reads = op == QLatin1String("list") || op == QLatin1String("login_info")
        || op == QLatin1String("sessions") || op == QLatin1String("device_get");
    const Reply reply = scriptReply(owner, done);
    send(request, this, [this, reply, reads](const QVariantMap &answer) {
        if (!reads && answer.value(QStringLiteral("ok")).toBool())
            refresh();
        reply(answer);
    });
}

void Accounts::refresh()
{
    if (m_refreshing) {
        m_refreshAgain = true;
        return;
    }
    m_refreshing = true;
    send({{"op", "list"}}, this, [this](const QVariantMap &reply) {
        m_refreshing = false;
        const bool ok = reply.value(QStringLiteral("ok")).toBool();
        const QVariantList list = ok ? reply.value(QStringLiteral("accounts")).toList() : QVariantList();
        const bool firstRun = ok && reply.value(QStringLiteral("first_run")).toBool();
        const QString autologin = reply.value(QStringLiteral("autologin")).toString();
        const QVariantMap you = reply.value(QStringLiteral("you")).toMap();
        const QString role = you.value(QStringLiteral("role")).toString();
        QVariantMap me;
        for (const QVariant &v : list)
            if (!you.value(QStringLiteral("id")).toString().isEmpty()
                && v.toMap().value(QStringLiteral("id")) == you.value(QStringLiteral("id")))
                me = v.toMap();
        const QString error = ok ? QString() : reply.value(QStringLiteral("text")).toString();
        // a service that is briefly away must not make the accounts disappear
        const bool keep = !ok && m_available;
        const bool differs = !keep && (ok != m_available || list != m_list || firstRun != m_firstRun
            || autologin != m_autologin || role != m_role || me != m_me || error != m_error);
        if (differs) {
            m_available = ok;
            m_list = list;
            m_firstRun = firstRun;
            m_autologin = autologin;
            m_role = role;
            m_me = me;
            m_error = error;
            emit changed();
        }
        if (!m_loaded) {
            m_loaded = true;
            emit loadedChanged();
        }
        if (std::exchange(m_refreshAgain, false))
            refresh();
    });
}

void Accounts::refreshSessions()
{
    send({{"op", "sessions"}}, this, [this](const QVariantMap &reply) {
        const QVariantList next = reply.value(QStringLiteral("sessions")).toList();
        if (reply.value(QStringLiteral("ok")).toBool() && next != m_sessions) {
            m_sessions = next;
            emit sessionsChanged();
        }
    });
}

QVariantMap Accounts::account(const QString &id) const
{
    for (const auto &v : m_list)
        if (v.toMap().value(QStringLiteral("id")).toString() == id)
            return v.toMap();
    return {};
}

void Accounts::login(QObject *owner, const QString &id, const QString &pin, const QString &session,
                     const QJSValue &done)
{
    const Reply reply = scriptReply(owner, done);
    // an id never starts with "-", so it cannot be taken for an option
    if (id.isEmpty() || id.startsWith(QLatin1Char('-')) || pin.contains(QLatin1Char('\n'))) {
        reply(parse(QString(), QStringLiteral("protocol")));
        return;
    }
    QStringList args{QStringLiteral("login"), id};
    if (!session.isEmpty())
        args << QStringLiteral("--session=") + session;
    proc::run(this, m_programs.greet, args, [this, reply](const proc::Result &r) {
        reply(parse(r.started && !r.timedOut ? r.out : QString(), QStringLiteral("greetd")));
    }, 90000, pin.toUtf8() + '\n');
}

void Accounts::sessionControl(const QString &command)
{
    if (command != QLatin1String("logout") && command != QLatin1String("switch"))
        return;
    proc::run(this, m_programs.sessionControl, {command}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.started ? tr("Signing out failed.") : r.message());
    });
}

QString Accounts::encodeAvatar(const QString &path) const
{
    QImageReader reader(path);
    reader.setAutoTransform(true);
    const QSize size = reader.size();
    if (size.isValid() && qMax(size.width(), size.height()) > kAvatarSide)
        reader.setScaledSize(size.scaled(kAvatarSide, kAvatarSide, Qt::KeepAspectRatio));
    QImage image = reader.read();
    if (image.isNull())
        return {};
    if (qMax(image.width(), image.height()) > kAvatarSide)
        image = image.scaled(kAvatarSide, kAvatarSide, Qt::KeepAspectRatio, Qt::SmoothTransformation);
    for (const auto &[format, quality] : {std::pair{"PNG", -1}, std::pair{"JPEG", 88}, std::pair{"JPEG", 70}}) {
        QByteArray data;
        QBuffer buffer(&data);
        buffer.open(QIODevice::WriteOnly);
        if (image.save(&buffer, format, quality) && data.size() <= kAvatarBytes)
            return QString::fromLatin1(data.toBase64());
    }
    return {};
}
