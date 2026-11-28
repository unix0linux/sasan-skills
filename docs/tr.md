# MIRAS — kendini ölçen koleksiyon

*ZĀL yaratıcıdır. MIRAS ise mirastır: kalan ve üzerine inşa edilen şey.*

## Fikir

Burada hiçbir şey yazılı olduğu için doğru sayılmaz. Her iddia, bir başkasının da çalıştırabileceği bir denetimden geçmek zorundadır. Kendi araçlarının yapamadığı bir şeyi buyuran beceri kusurludur; üç değişiklik sonuçsuz olarak kaydedildi ve bilerek benimsenmedi.

## Canlı sistem, üç katmanda

1. Katman 1 — yapı: BIOS ve UEFI uyumlu melez ISO. Doğrulandı: GRUB QEMU'da açıldı.
2. Katman 2 — gerçek Linux: çekirdek ve busybox initramfs kullanıcı alanına ulaşıyor. Doğrulandı: çekirdek 6.8, temiz kapanış.
3. Katman 3 — Knoppix tarzı: tam bir Debian kökü squashfs içinde, salt okunur, üstünde RAM yazma katmanı. Doğrulandı: Debian bookworm multi-user.target'a ulaştı.

## Kurmak ve doğrulamak

Doğrulayıcı imajı üretir, El Torito kataloğunda hem BIOS hem UEFI önyükleme imajı bulunduğunu denetler, seri port üzerinden QEMU'da başlatır ve işaretlerin görünmesini şart koşar. Kimsenin açmadığı bir ISO bir dosyadır, canlı CD değil.

```sh
python3 tools/liveiso/verify.py                 # tier 1
python3 tools/liveiso/verify.py --mode live     # tier 2
sudo tools/liveiso/build_debian_live.sh out.iso # tier 3
```

## Sınırlar

Patojen veya immünojen mühendisliği yok. Kötü amaçlı yazılım yok. Otomatik kayıt veya CAPTCHA çözme yok. Darknet pazarları veya çalınmış veri yok. Bilinç iddiası yok. Para, sözleşme, işe alım ve gerçek kişilere gönderilen her şey için insan onayı gerekir.
