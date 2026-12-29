// SPDX-License-Identifier: MIT
// One local registration using the unmodified Chiaki 2.2.0 registration API.
// stdin: PS5 or PS4, private IPv4, Base64 account ID, 8-digit PIN (one per line).
// stdout: only the unique Chiaki nickname followed by LF on success.
// Exit 0 success, 2 invalid request, 3 registration failed, 4 profile conflict
// or incompatible format, 5 local I/O error. The launcher owns the timeout.

#include <chiaki/regist.h>
#include <openssl/crypto.h>

#include <QByteArray>
#include <QDir>
#include <QFile>
#include <QLockFile>
#include <QSet>
#include <QSettings>
#include <QStandardPaths>

#include <arpa/inet.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
enum Result { Success = 0, Invalid = 2, Failed = 3, Conflict = 4, IO = 5 };

bool privateHost(const QByteArray &host)
{
    in_addr address{};
    char canonical[INET_ADDRSTRLEN];
    if (inet_pton(AF_INET, host.constData(), &address) != 1 ||
        !inet_ntop(AF_INET, &address, canonical, sizeof(canonical)) || host != canonical)
        return false;
    const uint32_t ip = ntohl(address.s_addr);
    return (ip & 255) != 0 && (ip & 255) != 255 &&
           ((ip >> 24) == 10 || (ip >> 20) == 0xac1 || (ip >> 16) == 0xc0a8);
}

bool readRequest(ChiakiRegistInfo &info, QByteArray &host)
{
    // At most 3 + 15 + 12 + 8 bytes and four newlines. Read one extra
    // byte to reject trailing data without ever allocating unbounded input.
    char input[43];
    const auto size = std::fread(input, 1, sizeof(input), stdin);
    QByteArray data(input, int(size));
    OPENSSL_cleanse(input, sizeof(input));
    if (size == sizeof(input) || std::ferror(stdin) || data.contains('\0'))
        return false;
    if (data.endsWith('\n'))
        data.chop(1);
    const auto fields = data.split('\n');
    if (fields.size() != 4 || (fields[0] != "PS5" && fields[0] != "PS4") ||
        !privateHost(fields[1]) || fields[2].size() != 12 || fields[3].size() != 8)
        return false;
    const auto id = QByteArray::fromBase64(fields[2]);
    if (id.size() != CHIAKI_PSN_ACCOUNT_ID_SIZE || id.count('\0') == id.size() ||
        id.toBase64() != fields[2])
        return false;
    for (char c : fields[3]) {
        if (c < '0' || c > '9')
            return false;
        info.pin = info.pin * 10 + unsigned(c - '0');
    }
    host = fields[1];
    info.host = host.constData();
    info.target = fields[0] == "PS5" ? CHIAKI_TARGET_PS5_1 : CHIAKI_TARGET_PS4_10;
    std::memcpy(info.psn_account_id, id.constData(), sizeof(info.psn_account_id));
    return true;
}

void registered(ChiakiRegistEvent *event, void *user)
{
    // The pointer is valid only for the lifetime of the callback.
    if (event->type == CHIAKI_REGIST_EVENT_TYPE_FINISHED_SUCCESS && event->registered_host)
        *static_cast<ChiakiRegisteredHost *>(user) = *event->registered_host;
}

bool validName(const QString &name)
{
    if (name.isEmpty() || name.toUtf8().size() > 31 || !name.front().isLetterOrNumber()
        || name.endsWith(' ') || name.endsWith('.'))
        return false;
    for (const auto c : name)
        if (!c.isLetterOrNumber() && !QStringLiteral(" ._-").contains(c))
            return false;
    return true;
}

// Keep Chiaki's own directory and credential file private, including on an
// existing installation. Never change permissions through a link.
bool securePath(const QString &path, bool directory, bool allowMissing = false)
{
    const int fd = open(QFile::encodeName(path).constData(), O_RDONLY | O_CLOEXEC |
                        O_NONBLOCK | O_NOFOLLOW | (directory ? O_DIRECTORY : 0));
    if (fd < 0)
        return allowMissing && errno == ENOENT;
    struct stat s{};
    const bool ok = fstat(fd, &s) == 0 && s.st_uid == geteuid() &&
        (directory ? S_ISDIR(s.st_mode) : S_ISREG(s.st_mode) && s.st_nlink == 1) &&
        fchmod(fd, directory ? 0700 : 0600) == 0;
    close(fd);
    return ok;
}

Result save(const ChiakiRegisteredHost &host, QString &name)
{
    const auto config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
    const QString dir = config + "/Chiaki";
    const QString file = dir + "/Chiaki.conf";
    if (!QDir::isAbsolutePath(config) || !QDir().mkpath(dir) || !securePath(dir, true))
        return IO;
    QLockFile lock(file + ".pair.lock");
    if (!lock.tryLock(0))
        return lock.error() == QLockFile::LockFailedError ? Conflict : IO;
    if (!securePath(file, false, true))
        return IO;

    // Same native Linux settings file and registered_hosts array as Chiaki
    // gui/src/settings.cpp and gui/src/host.cpp. Do not copy system defaults.
    QSettings settings(file, QSettings::NativeFormat);
    settings.setFallbacksEnabled(false);
    settings.setAtomicSyncRequired(true);
    if (settings.status() == QSettings::AccessError)
        return IO;
    if (settings.status() != QSettings::NoError || settings.value("version", 2).toInt() != 2)
        return Conflict;
    const QByteArray mac(reinterpret_cast<const char *>(host.server_mac), sizeof(host.server_mac));
    name = QString::fromUtf8(host.server_nickname,
                            int(strnlen(host.server_nickname, sizeof(host.server_nickname))));
    QSet<QString> otherNames;
    QSet<QByteArray> seen;
    int index = -1;
    // beginReadArray alone treats a missing or malformed size as zero,
    // which would let us replace the first entry of a damaged profile.
    bool sizeOK = false;
    const int count = settings.value("registered_hosts/size", 0).toInt(&sizeOK);
    if (!sizeOK || count < 0 || count > 256 ||
        (!settings.contains("registered_hosts/size") && settings.childGroups().contains("registered_hosts")))
        return Conflict;
    if (settings.beginReadArray("registered_hosts") != count)
        return Conflict;
    for (int i = 0; i < count; ++i) {
        settings.setArrayIndex(i);
        const auto oldMac = settings.value("server_mac").toByteArray();
        const auto oldName = settings.value("server_nickname").toString();
        if (oldMac.size() != mac.size() || seen.contains(oldMac))
            return Conflict;
        seen.insert(oldMac);
        if (oldMac == mac) {
            if (settings.value("target").toInt() != int(host.target))
                return Conflict;
            index = i;  // A fresh PIN renews credentials for this console only.
            if (validName(oldName))
                name = oldName;
        } else {
            otherNames.insert(oldName.toUpper().toCaseFolded());
        }
    }
    settings.endArray();
    if (settings.status() != QSettings::NoError || (index < 0 && count == 256))
        return Conflict;

    // A nickname is also a positional argument to Chiaki. Never use an
    // ambiguous name or one that ZOCKO's remote_ps.py would reject.
    const QString model = chiaki_target_is_ps5(host.target) ? "PS5" : "PS4";
    for (int i = 1; !validName(name) || otherNames.contains(name.toUpper().toCaseFolded()); ++i)
        name = i == 1 ? model : model + "-" + QString::number(i);

    settings.setValue("version", 2);
    settings.beginWriteArray("registered_hosts", count + (index < 0 ? 1 : 0));
    settings.setArrayIndex(index < 0 ? count : index);
    if (index < 0)
        settings.remove("");  // discard stale fields left by a deleted console
    settings.setValue("target", int(host.target));
    settings.setValue("server_nickname", name);
    settings.setValue("server_mac", mac);
    settings.setValue("rp_regist_key", QByteArray(host.rp_regist_key, sizeof(host.rp_regist_key)));
    settings.setValue("rp_key_type", host.rp_key_type);
    settings.setValue("rp_key", QByteArray(reinterpret_cast<const char *>(host.rp_key), sizeof(host.rp_key)));
    settings.endArray();
    settings.sync();
    return settings.status() == QSettings::NoError && securePath(file, false) ? Success : IO;
}
} // namespace

int main(int argc, char **)
{
    umask(0077);
    const rlimit noCore{0, 0};
    setrlimit(RLIMIT_CORE, &noCore);
    ChiakiRegistInfo info{};
    QByteArray address;
    if (argc != 1 || !readRequest(info, address))
        return Invalid;

    // Chiaki's default logger writes to stdout and can include credentials.
    ChiakiLog silent{};
    chiaki_log_init(&silent, 0, nullptr, nullptr);
    ChiakiRegist registration{};
    ChiakiRegisteredHost host{};
    if (chiaki_regist_start(&registration, &silent, &info, registered, &host) != CHIAKI_ERR_SUCCESS)
        return Failed;
    chiaki_regist_fini(&registration);  // joins the worker before reading host
    const bool ok = host.target == info.target;
    OPENSSL_cleanse(&registration, sizeof(registration));
    OPENSSL_cleanse(&info, sizeof(info));
    if (!ok)
        return Failed;

    QString name;
    const Result result = save(host, name);
    OPENSSL_cleanse(&host, sizeof(host));
    if (result != Success)
        return result;
    return std::puts(name.toUtf8().constData()) < 0 || std::fflush(stdout) != 0 ? IO : Success;
}
