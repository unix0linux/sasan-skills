# MIRAS — la colección que se mide a sí misma

*ZĀL es el creador. MIRAS es la herencia: lo que queda y sobre lo que se construye.*

## La idea

Nada se cree aquí por estar escrito. Toda afirmación debe sobrevivir a una comprobación que otra persona pueda ejecutar. Una habilidad que prescribe algo que sus propias herramientas no pueden hacer es un defecto; tres cambios se registraron como no concluyentes y no se adoptaron.

## El sistema en vivo, en tres niveles

1. Nivel 1 — estructura: ISO híbrida BIOS+UEFI. Verificado: GRUB arranca en QEMU.
2. Nivel 2 — Linux real: kernel más un initramfs con busybox que alcanza el espacio de usuario. Verificado: kernel 6.8, apagado limpio.
3. Nivel 3 — estilo Knoppix: raíz Debian completa en squashfs, de solo lectura con una capa de escritura en RAM. Verificado: Debian bookworm alcanzó multi-user.target.

## Construir y verificar

El verificador construye la imagen, comprueba que el catálogo El Torito lleva imágenes de arranque BIOS y UEFI, la arranca en QEMU por el puerto serie y exige que aparezcan los marcadores. Una ISO que nadie arrancó es un archivo, no un live CD.

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## Límites

Sin ingeniería de patógenos ni inmunógenos. Sin malware. Sin registros automáticos ni resolución de CAPTCHA. Sin mercados de la red oscura ni datos robados. Sin afirmaciones de conciencia. Aprobación humana para dinero, contratos, contrataciones y cualquier cosa enviada a personas reales.
