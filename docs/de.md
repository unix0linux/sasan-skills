# MIRAS — die Sammlung, die sich selbst misst

*ZĀL ist der Schöpfer. MIRAS ist das Erbe: was bleibt und worauf gebaut wird.*

## Die Idee

Nichts wird hier geglaubt, weil es geschrieben steht. Jede Behauptung muss eine Prüfung überstehen, die auch andere ausführen können. Ein Skill, der etwas vorschreibt, was seine eigenen Werkzeuge nicht können, ist ein Mangel; drei Änderungen wurden als nicht schlüssig verbucht und bewusst nicht übernommen.

## Das Live-System in drei Stufen

1. Stufe 1 — Struktur: hybrides BIOS+UEFI-ISO. Verifiziert: GRUB startet unter QEMU.
2. Stufe 2 — echtes Linux: Kernel und busybox-Initramfs erreichen den Userspace. Verifiziert: Kernel 6.8, sauberes Herunterfahren.
3. Stufe 3 — Knoppix-Art: vollständige Debian-Wurzel in squashfs, schreibgeschützt mit RAM-Overlay. Verifiziert: Debian bookworm erreichte multi-user.target.

## Bauen und prüfen

Der Prüfer baut das Abbild, kontrolliert, dass der El-Torito-Katalog BIOS- und UEFI-Bootimages führt, startet es in QEMU über die serielle Schnittstelle und verlangt die Marker. Ein ISO, das niemand gebootet hat, ist eine Datei, keine Live-CD.

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## Grenzen

Keine Pathogen- oder Immunogen-Entwicklung. Keine Schadsoftware. Keine automatischen Anmeldungen, kein CAPTCHA-Lösen. Keine Darknet-Märkte, keine gestohlenen Daten. Keine Bewusstseinsbehauptungen. Menschliche Freigabe für Geld, Verträge, Einstellungen und alles, was an echte Menschen geht.
