# Hardware Manager – Basis (Entwicklungszweig)

Auf PC (Intel/AMD, Nouveau als zusätzliche freie NVIDIA-Basis) und Pi 5 werden die vorhandenen Kernel- und Mesa-Treiber im signierten Systemabbild bereitgestellt. Linux/udev bindet unterstützte Module anhand der Gerätekennung beim Booten und bei Hotplug. Kein ungeprüfter Download und kein apk add im aktiven A/B-Slot.

Unter **System → Konsole → Grafik & Leistung** zeigt der neue Hardware Manager gebundene PCI-Grafik-, Netzwerk- und Audiotreiber sowie erkannte USB-Audio-, Eingabe- und Funk-Schnittstellen. Auf dem Pi 5 prüft er zusätzlich den V3D-Renderknoten. Bekannte fehlende Grafik-/Netzwerk-Firmwarepakete werden gemeldet (Paketbestand ist kein Beweis für funktionierende Firmware). Mehrere GPUs bleiben sichtbar. Kein permanenter Scan, keine Seriennummern oder MAC-Adressen. Die Liste ist eine Momentaufnahme; erneut öffnen nach Hotplug.

Das empfohlene Profil berücksichtigt Architektur, RAM und vorhandene Intel-Compact-Erkennung; die Anzeige ändert weder Takt noch benutzergewählte Profile. 720p/60 ist ein Cloud-Ziel, keine Zusage. Bestehende automatische Intel-Cloud- und Pi-Grafikprofile bleiben unverändert.

Treiber- und Firmwareaktualisierungen gehören in ein geprüftes, signiertes A/B-Systemupdate mit Rückfall. Hardware, deren Treiber nicht im Abbild enthalten ist, benötigt ein ergänztes und getestetes Abbild. Keine universelle Treiberinstallation aus dem Internet. Unterstützung von Intel Arc/Xe und Radeon muss auf realer Hardware geprüft werden, insbesondere Video, HDMI, Funk und Vulkan. Proprietäre NVIDIA-Treiber sind nicht Teil dieses Entwurfs.

## Freigabeprüfung
- Paketlisten und Hardware-Mocktests (Teil des OS-Builds).
- Vollständige CI-Builds und Prüfungen für beide Architekturen.
- Physisch: Pi 5 und AK1, zusätzlich Intel iGPU/Arc sowie AMD APU: Kaltstart, HDMI/Ton, Bluetooth, LAN/WLAN, Hotplug, Hardwaredekodierung, Vulkan/OpenGL, 60-min-Spielelast, Update/Rollback.
- Nächste Ausbaustufe: hardwarevalidierte automatische Spielprofile, zusätzliche Treiber nach Bedarf, Diagnose ungebundener PCI/USB-Geräte; OTA-Versionierung und Freigabe erst nach Review.
