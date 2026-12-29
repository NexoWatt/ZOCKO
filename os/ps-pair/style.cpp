// SPDX-License-Identifier: MIT
// A Qt 5 style for ZOCKO's full-screen Remote Play process. Never installed
// system-wide. No access to profiles, network traffic, video frames or input.
#include <QAction>
#include <QApplication>
#include <QDialogButtonBox>
#include <QLabel>
#include <QLineEdit>
#include <QMenu>
#include <QMessageBox>
#include <QPainter>
#include <QPainterPath>
#include <QProxyStyle>
#include <QPushButton>
#include <QScreen>
#include <QStylePlugin>
#include <QVBoxLayout>

namespace {
// Draw design/mark.svg with QtGui, without a separate SVG plugin on the Pi.
QPixmap mark(int size)
{
    QPixmap icon(size, size);
    icon.fill(Qt::transparent);
    QPainter painter(&icon);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.scale(size / 721.0, size / 721.0);
    painter.translate(-274, -171);
    QPainterPath z;
    z.moveTo(466, 272);
    z.lineTo(932, 272);
    z.cubicTo(978, 272, 1003, 317, 982, 359);
    z.lineTo(948, 429);
    z.quadTo(940, 445, 922, 457);
    z.lineTo(672, 625);
    z.lineTo(926, 624);
    z.cubicTo(966, 624, 987, 662, 970, 697);
    z.lineTo(943, 754);
    z.quadTo(925, 791, 881, 791);
    z.lineTo(335, 791);
    z.cubicTo(294, 791, 266, 748, 286, 709);
    z.lineTo(320, 644);
    z.quadTo(329, 626, 351, 615);
    z.lineTo(630, 462);
    z.cubicTo(643, 455, 641, 445, 628, 445);
    z.lineTo(400, 445);
    z.cubicTo(362, 445, 346, 416, 363, 382);
    z.lineTo(395, 317);
    z.quadTo(419, 272, 466, 272);
    z.moveTo(709, 321);
    z.lineTo(684, 376);
    z.cubicTo(662, 425, 726, 435, 744, 395);
    z.lineTo(768, 345);
    z.quadTo(771, 337, 764, 335);
    z.moveTo(893, 320);
    z.lineTo(840, 333);
    z.quadTo(833, 335, 830, 341);
    z.lineTo(813, 377);
    z.cubicTo(792, 426, 854, 435, 873, 396);
    z.lineTo(902, 332);
    z.quadTo(907, 316, 893, 320);
    painter.fillPath(z, QColor("#dfff54"));
    return icon;
}

QString panelStyle(int px)
{
    return QStringLiteral(R"(
        QDialog, QMenu {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #202d45, stop:1 #111724);
            color: #f7f8ff; border: 1px solid #40506a;
        }
        QLabel, QPushButton, QLineEdit, QMenu { color: #f7f8ff; font-size: %1px; }
        QLabel { padding: %2px; }
        QLabel#zockoHeading { color: #dfff54; font-weight: bold; }
        QPushButton, QLineEdit {
            background: #293449; border: 2px solid #52607a; border-radius: %2px;
            padding: %2px %1px; min-height: %3px;
        }
        QLineEdit { background: #0b1120; selection-background-color: #50658d; }
        QLineEdit:focus { border-color: #dfff54; }
        QPushButton { font-weight: bold; }
        QPushButton:enabled:focus, QPushButton:enabled:hover, QMenu::item:selected {
            color: #0a0c12; background: #dfff54; border-color: #dfff54;
        }
        QPushButton:disabled { color: #a5acc3; background: #1c2435; border-color: #354059; }
        QMenu { padding: %2px; }
        QMenu::item { padding: %2px %3px; border-radius: %2px; }
        QMenu::separator { height: 1px; background: #40506a; margin: %2px; }
    )").arg(px).arg(px / 2).arg(px * 3 / 2);
}

QString streamError(const QString &details)
{
    if (details.contains("already in use"))
        return "Eine andere Sitzung nutzt bereits Remote Play. Beende sie zuerst.";
    if (details.contains("RP-Version mismatch"))
        return "Die Remote-Play-Versionen passen nicht zusammen. Prüfe, ob ein Update verfügbar ist.";
    if (details.contains("Decoder"))
        return "Die Videowiedergabe konnte nicht starten. Prüfe die Videoeinstellungen.";
    if (details.contains("RegistKey") || details.contains("Morning invalid"))
        return "Die Kopplung ist ungültig. Kopple die Konsole erneut.";
    if (details.contains("shut down"))
        return "Die Konsole hat sich ausgeschaltet.";
    if (details.contains("crashed"))
        return "Remote Play auf der Konsole wurde unerwartet beendet.";
    return "Keine Verbindung zur PlayStation. Prüfe, ob die Konsole eingeschaltet und im Heimnetz erreichbar ist.";
}

void message(QMessageBox *box, int px)
{
    const bool disconnect = box->standardButtons().testFlag(QMessageBox::Yes);
    box->setWindowTitle(disconnect ? "ZOCKO · Remote Play beenden" : "ZOCKO · Remote Play");
    box->setIconPixmap(mark(3 * px));
    box->setTextFormat(Qt::PlainText);
    box->setText(disconnect ? QStringLiteral("Soll die PlayStation beim Beenden in den Ruhemodus wechseln?")
                            : streamError(box->text()));
    if (auto *button = box->button(QMessageBox::Yes))
        button->setText("Ruhemodus");
    if (auto *button = box->button(QMessageBox::No))
        button->setText("Anlassen");
    if (auto *button = box->button(QMessageBox::Cancel))
        button->setText("Abbrechen");
    if (auto *button = box->button(QMessageBox::Ok))
        button->setText("OK");
}

void login(QWidget *dialog)
{
    dialog->setWindowTitle("ZOCKO · Auf der PlayStation anmelden");
    for (auto *label : dialog->findChildren<QLabel *>())
        if (label->text() == "Entered PIN was incorrect!")
            label->setText("Die Anmelde-PIN ist falsch. Versuche es erneut.");
    if (auto *layout = qobject_cast<QVBoxLayout *>(dialog->layout())) {
        auto *heading = new QLabel("ZOCKO   /   REMOTE PLAY", dialog);
        heading->setObjectName("zockoHeading");
        layout->insertWidget(0, heading);
        layout->insertWidget(1, new QLabel("Gib die vierstellige Anmelde-PIN deiner PlayStation ein.\n"
                                           "View oder Share öffnet die Bildschirmtastatur.", dialog));
    }
    if (auto *field = dialog->findChild<QLineEdit *>()) {
        field->setPlaceholderText("Anmelde-PIN");
        field->setEchoMode(QLineEdit::Password);
    }
    if (auto *buttons = dialog->findChild<QDialogButtonBox *>()) {
        if (auto *ok = buttons->button(QDialogButtonBox::Ok))
            ok->setText("Anmelden");
        if (auto *cancel = buttons->button(QDialogButtonBox::Cancel))
            cancel->setText("Abbrechen");
    }
}

void translateMenu(QMenu *menu)
{
    // Keep Qt's actions and shortcuts. The PIN field has its own edit menu.
    static const struct { const char *source; const char *label; } captions[] = {
        {"Fullscreen", "Vollbild"}, {"Stretch", "Bild strecken"}, {"Zoom", "Vergrößern"},
        {"Quit", "Beenden"}, {"Undo", "Rückgängig"}, {"Redo", "Wiederholen"},
        {"Cut", "Ausschneiden"}, {"Copy", "Kopieren"}, {"Paste", "Einfügen"},
        {"Delete", "Löschen"}, {"Select All", "Alles auswählen"}
    };
    for (auto *item : menu->actions()) {
        const QString title = item->text().section('\t', 0, 0);
        const QString clean = QString(title).remove('&');
        for (const auto &caption : captions)
            if (clean == caption.source) {
                item->setText(QString::fromUtf8(caption.label) + item->text().mid(title.size()));
                break;
            }
    }
}

class RemoteStyle final : public QProxyStyle
{
public:
    RemoteStyle() : QProxyStyle(QStringLiteral("Fusion")) {}

    using QProxyStyle::polish;
    void polish(QWidget *widget) override
    {
        QProxyStyle::polish(widget);
        if (!widget->isWindow() || widget->property("zockoStyled").toBool())
            return;
        const bool stream = widget->inherits("StreamWindow");
        const bool pin = widget->inherits("LoginPINDialog");
        auto *box = qobject_cast<QMessageBox *>(widget);
        auto *menu = qobject_cast<QMenu *>(widget);
        if (!stream && !pin && !box && !menu)
            return;
        // Applying a widget-local stylesheet may request another polish.
        widget->setProperty("zockoStyled", true);
        QGuiApplication::setApplicationDisplayName("ZOCKO");
        widget->setWindowIcon(QIcon(mark(64)));
        if (stream) {
            widget->setWindowTitle("ZOCKO · Remote Play");
            return;
        }
        const int px = qBound(14, widget->screen()->availableGeometry().width() / 76, 46);
        if (box)
            message(box, px);
        else if (pin)
            login(widget);
        else if (menu)
            translateMenu(menu);
        widget->setStyleSheet(panelStyle(px));
    }
};
} // namespace

class ZockoStylePlugin final : public QStylePlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.qt-project.Qt.QStyleFactoryInterface" FILE "style.json")
public:
    QStyle *create(const QString &key) override
    {
        return key.compare("Zocko", Qt::CaseInsensitive) == 0 ? new RemoteStyle : nullptr;
    }
};

#include "style.moc"
