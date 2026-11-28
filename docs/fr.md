# MIRAS — la collection qui se mesure elle-même

*ZĀL est le créateur. MIRAS est l'héritage : ce qui reste et sur quoi l'on bâtit.*

## L'idée

Rien n'est cru ici parce que c'est écrit. Toute affirmation doit survivre à une vérification qu'une autre personne peut exécuter. Une compétence qui prescrit ce que ses propres outils ne savent pas faire est un défaut ; trois changements ont été consignés comme non concluants et non adoptés.

## Le système live, en trois niveaux

1. Niveau 1 — structure : ISO hybride BIOS+UEFI. Vérifié : GRUB démarre sous QEMU.
2. Niveau 2 — Linux réel : noyau et initramfs busybox atteignant l'espace utilisateur. Vérifié : noyau 6.8, extinction propre.
3. Niveau 3 — façon Knoppix : racine Debian complète en squashfs, en lecture seule avec une surcouche en RAM. Vérifié : Debian bookworm a atteint multi-user.target.

## Construire et vérifier

Le vérificateur construit l'image, contrôle que le catalogue El Torito porte bien les amorces BIOS et UEFI, la démarre dans QEMU via le port série et exige l'apparition des marqueurs. Une ISO que personne n'a démarrée est un fichier, pas un live CD.

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## Limites

Pas d'ingénierie de pathogènes ni d'immunogènes. Pas de logiciels malveillants. Pas d'inscriptions automatiques ni de résolution de CAPTCHA. Pas de marchés du dark web ni de données volées. Aucune prétention à la conscience. Validation humaine pour l'argent, les contrats, les embauches et tout envoi à de vraies personnes.
