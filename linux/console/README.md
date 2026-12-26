# ZOCKO als eigene Anmeldung

Die optionale X11-Sitzung im Debian-Paket startet ZOCKO im Vollbild. Testziel ist ein x86-64-PC mit Debian oder Ubuntu und einem grafischen Anmeldebildschirm, der X11-Sitzungen anbietet. Ein reines Wayland-System zeigt den Eintrag eventuell nicht an. Die benutzerlokale ZIP-Installation richtet keine Sitzung ein.

1. Installiere das ZOCKO-Debian-Paket mit den empfohlenen Paketen. Du brauchst Chromium, Openbox und einen funktionierenden X11-Desktop. D-Bus, lxpolkit und pkexec ermöglichen die üblichen Systemdialoge. Für die Dateiauswahl brauchst du Zenity oder KDialog.
2. Speichere deine Arbeit und melde dich ab. Wähle im Sitzungsmenü **ZOCKO** und melde dich mit deinem normalen Konto an.
3. **Super + Z** holt ZOCKO nach vorn. Super ist meist die Windows-Taste. Mit **Alt + Tab** wechselst du zwischen Spielen, Anmeldedialogen und ZOCKO. Manche Spiele fangen Tasten im Vollbild ab.
4. Speichere Spielstände, beende Spiele und warte laufende Installationen ab. Über **Beenden** verlässt du die Sitzung. Wähle bei der nächsten Anmeldung wieder deinen bisherigen Desktop. Einige Anmeldebildschirme merken sich die letzte Auswahl.

Das Paket ändert weder Konten noch automatische Anmeldung oder Vorgaben des Anmeldebildschirms. Die Sitzung startet Openbox mit eigener Konfiguration ohne den üblichen Desktop-Autostart. Browserprofil und Bibliothek werden mit der normalen ZOCKO-App geteilt.

Die Sitzung ist experimentell. Ein Absturz der Oberfläche oder des Fenstermanagers kann die Sitzung beenden und ungespeicherte Änderungen gehen verloren. Bildschirmsperre, Energiesteuerung und Desktop-Dienste hängen von deinem System ab. Nutze für den ersten Test möglichst ein separates Benutzerkonto.
