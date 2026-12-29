# Authy-iOS-Export

[![CI](https://github.com/enesdaggg/Authy-iOS-Export/actions/workflows/ci.yml/badge.svg)](https://github.com/enesdaggg/Authy-iOS-Export/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-green)](LICENSE)

<a href="README.md"><img src="docs/images/flag-gb.svg" alt="" height="14"> English</a>

Kendi Authy hesaplarını başka bir doğrulama uygulamasına taşı. Authy'nin dışa aktarma özelliği yok. Bu rehber, iPhone veya iPad'de oturum açarken Authy'nin indirdiği şifreli hesap listesini yakalamayı anlatır. `authy-export` aracı da bu listeyi yedek parolanla çözer ve [2FAS Auth](https://2fas.com), [Aegis](https://getaegis.app) ya da [KeePassXC](https://keepassxc.org) için şifreli bir yedek oluşturur.

- Çözülen anahtarlar bellekte kalır. Aracın yazdığı tek dosya parolayla korunan yedektir.
- Araç çevrimdışı çalışır ve var olan bir dosyanın üzerine yazmaz.
- Çözülemeyen hesaplar adıyla listelenir, böylece hiçbiri fark edilmeden kaybolmaz.

Yalnızca kendi Authy hesabınla kullan.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-accounts-dark.png">
  <img src="docs/images/window-accounts-light.png" alt="Pencerede yedi uydurma hesap ve güncel kodları görünüyor. Soldaki panelde 2FAS Auth, Aegis veya KeePassXC için yedek oluşturulabiliyor." width="820">
</picture>

Pencere, sisteminin açık veya koyu temasını izler. Görüntülerdeki hesaplar uydurmadır.

```mermaid
flowchart LR
    A["iOS'ta Authy"] -->|şifreli liste| B[mitmproxy]
    B -->|authenticator_tokens.json| C[authy-export]
    C -->|şifreli yedek| D[2FAS Auth, Aegis veya KeePassXC]
```

## Komutlar

`authenticator_tokens.json`, 2. adımda mitmproxy'den kaydettiğin şifreli hesap listesidir. Komutlar bu dosyayı yalnızca okur, değiştirmez.

Aracı üç yolla kullanabilirsin: pencere (`authy-export gui`), her adımı soran menü (komut yazmadan `authy-export`) ve aşağıdaki komutlar. Aracın dili İngilizcedir.

| Komut | Ne yapar? |
| --- | --- |
| `authy-export check authenticator_tokens.json` | Yedek parolasını dener ve çözülemeyen hesapları listeler |
| `authy-export 2fas authenticator_tokens.json -o hesaplar.2fas` | 2FAS Auth için şifreli yedek oluşturur |
| `authy-export aegis authenticator_tokens.json -o hesaplar.json` | Aegis için şifreli yedek oluşturur |
| `authy-export keepassxc authenticator_tokens.json -o keepassxc.json` | KeePassXC'nin içe aktarabildiği şifreli bir dosya oluşturur |
| `authy-export codes hesaplar.2fas` | Yedekteki hesapların güncel kodlarını gösterir; uygulamalarınla karşılaştırabilirsin. `authenticator_tokens.json` ile de çalışır |
| `authy-export sample -o sample.2fas` | İçe aktarmayı denemek için uydurma hesaplarla yedek oluşturur |
| `authy-export gui` | Authy dosyasını çözmek, kodları karşılaştırmak ve yedek kaydetmek için bir pencere açar |

`codes` numaralı bir liste yazar. Bu örnek, uydurma hesaplardan geliyor:

```text
Valid for 21 more seconds:
   1   742 224   Sample only
   2   739 079   Sample with issuer / test@example.com
   3   137 210   Café with accents
   4  6082 1293  Sample 8 digits
```

## Gerekenler

- Python 3.11 veya üstü ve [mitmproxy](https://www.mitmproxy.org) kurulu bir bilgisayar
- Tercihen ana cihazın olmayan bir iPhone veya iPad
- Authy'de açık bulut yedeği ve yedek parolan
- Bilgisayarda BitLocker, FileVault veya LUKS gibi tam disk şifrelemesi

> [!WARNING]
> Authy'yi tek cihazda kullanıyorsan uygulamayı silmeden önce [çoklu cihaz özelliğini aç](https://help.twilio.com/articles/19753646900379-Enable-or-Disable-Authy-Multi-Device). Açmazsan Twilio hesabını kurtarana kadar tekrar giremezsin; bu da en az 24 saat sürer.

## 1. adım: mitmproxy'yi hazırla

1. Bilgisayarda `mitmweb --allow-hosts "api.authy.com"` komutunu çalıştır. Böylece yalnızca Authy trafiği çözülür.
2. iOS cihazında Ayarlar > Wi-Fi > (ağın) > Proxy'yi Ayarla bölümünde Elle seçeneğini işaretle. Bilgisayarının yerel IP adresini (genellikle `192.168.x.x` veya `10.x.x.x`) ve `8080` portunu gir.
3. Safari'de `http://mitm.it` adresini aç. Sayfa HTTPS ile açılmadığı için `http://` kısmını da yaz. iOS sertifikasını indir.
4. Ayarlar'da "Profil İndirildi" satırına dokunup profili yükle.
5. Ayarlar > Genel > Hakkında > Sertifika Güven Ayarları bölümünde mitmproxy sertifikasına tam güveni aç. Bu adımı atlarsan Authy SSL hatası verir.

mitmproxy bu sertifikayı senin bilgisayarında üretir ve kimseyle paylaşmaz. Özel anahtarını ele geçiren biri, sertifikaya güvenen cihazın trafiğini okuyabilir. Bu yüzden 5. adımda kaldır.

## 2. adım: Hesap listesini yakala

1. Authy'yi iOS cihazından silip yeniden kur. Uygulamada çıkış düğmesi yok.
2. Proxy açıkken oturum aç ve Authy yedek parolasını sorduğunda dur.
3. mitmweb'in akış listesinde `authenticator_tokens` ara. Yanıtı şöyle başlayan isteği aç:

   `{"message": "success", "authenticator_tokens": [{"account_type": "authenticator", "digits": 6, "encrypted_seed": ...`

4. Flow sekmesinde Download'u seç ve dosyayı `authenticator_tokens.json` adıyla kaydet.
5. Cihazda proxy'yi kapat, sonra mitmweb'i Ctrl+C ile durdur.

> [!NOTE]
> Authy "attestation" veya bütünlük (integrity) hatası verirse proxy'yi kapat, telefon numaranı gir ve SMS, arama ya da mevcut cihaz seçeneğine dokunmadan önce proxy'yi tekrar aç. Kullanıcılar bunun işe yaradığını [bildirdi](https://github.com/AlexTech01/Authy-iOS-MiTM/issues/8). Twilio bu yöntemi her an engelleyebilir.

## 3. adım: Yedeği oluştur

Bu depoyu indir:

```sh
git clone https://github.com/enesdaggg/Authy-iOS-Export.git
cd Authy-iOS-Export
```

Aracı kur. Windows'ta PowerShell kullan:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install .
.\.venv\Scripts\Activate.ps1
```

macOS ve Linux'ta:

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install .
source .venv/bin/activate
```

Önce yedek parolanı dene. Bu komut dosya yazmaz:

```sh
authy-export check authenticator_tokens.json
```

Sonra yeni uygulaman için yedeği oluştur:

```sh
authy-export 2fas authenticator_tokens.json -o hesaplar.2fas
authy-export aegis authenticator_tokens.json -o hesaplar.json
authy-export keepassxc authenticator_tokens.json -o keepassxc.json
```

Araç, ürettiği yedek dosyası parolasını bir kez gösterir. Parola yöneticine kaydet ve bir kopyasını kâğıtta sakla, çünkü bu parolayı kimse kurtaramaz. Kendi parolanı belirlemek için `--choose-password` ekle.

Pencerede dosyayı seç, yedek parolanı gir ve Save backup düğmesine bas. Üretilen parola burada da gösterilir:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-saved-dark.png">
  <img src="docs/images/window-saved-light.png" alt="Kaydettikten sonra pencerede yedek dosyasının parolası, Copy düğmesi ve sonraki üç adım görünüyor." width="820">
</picture>

Gerçek hesaplardan önce içe aktarmayı denemek istersen uydurma hesaplarla bir yedek oluştur: `authy-export sample -o sample.2fas`.

## 4. adım: İçe aktar ve karşılaştır

1. Yedek dosyasını telefonuna gönder.
2. 2FAS'ta 2FAS yedekleme ayarlarını açıp dosyayı içe aktar. Aegis'te ayarlardaki içe/dışa aktarma bölümünü kullan. Yedek dosyasının parolasını gir.
3. Bilgisayarda `authy-export codes hesaplar.2fas` komutunu çalıştır. Her hesabın güncel kodunu listeler. Listeyi yeni uygulamayla ve Authy ile karşılaştır.

### KeePassXC

Kodları bilgisayarındaki KeePassXC de üretebilir. Anahtarları standart `otpauth://` adresleri olarak saklar ve her birini QR kod olarak gösterebilir. Böylece bu kopya tek bir telefon uygulamasına bağlı kalmaz.

1. KeePassXC'de Veri tabanı > İçe aktar… bölümünü aç ve "Bitwarden (.json)" seçeneğini işaretle. Araç bu biçimi, KeePassXC şifreli hâlini okuyabildiği için kullanır. Bitwarden'a ihtiyacın yok.
2. `keepassxc.json` dosyasını seç, yedek dosyasının parolasını gir ve hesapları kendi parolası olan yeni bir veritabanına aktar. İki adımlı doğrulama kodların şifrelerinle aynı veritabanında durursa onu açan kişi ikisine de ulaşır.
3. Kodu görmek için kayda sağ tıkla ve Tek kullanımlık parola > Tek kullanımlık parolayı görüntüle seçeneğini aç. Kayıt listesinde yalnızca bir saat simgesi görünür.
4. Kodları karşılaştır, sonra `keepassxc.json` dosyasını sil. Bu dosyanın parolasına artık gerek kalmaz. Veritabanının bir kopyasını başka bir cihazda sakla.

İki cihazın da saati doğru olmalı. Bütün hesaplar eşleşene kadar Authy'yi silme.

| Uygulama | Durum |
| --- | --- |
| iOS için 2FAS Auth | İçe aktarma ve kodlar, Aralık 2026'da bir iPhone'da örnek hesaplarla denendi; gerçek bir hesap listesi de içe aktarıldı |
| Android için 2FAS Auth | Dosya formatı aynı, içe aktarma denenmedi |
| Aegis | Aegis projesinin [çözme betiğiyle](https://github.com/beemdevelopment/Aegis/blob/master/docs/decrypt.py) açılıyor, uygulamada içe aktarma denenmedi |
| KeePassXC 2.8.0 | İçe aktarma ve kodlar, Aralık 2026'da Windows'ta denendi |

## 5. adım: Temizlik

1. iOS cihazında Proxy'yi Ayarla seçeneğini Kapalı yap.
2. Ayarlar > Genel > VPN ve Aygıt Yönetimi bölümünden mitmproxy profilini kaldır.
3. `authenticator_tokens.json` dosyasını sil. Bu dosyayı koruyan tek şey yedek parolandır.
4. mitmproxy'yi başka bir iş için kullanmıyorsan ev dizinindeki `.mitmproxy` klasörünü sil.
5. E-posta, banka ve parola yöneticisi gibi en önemli hesaplarında iki adımlı doğrulamayı yeniden kur. Böylece eski anahtarların bir yerde kalmış kopyaları işe yaramaz.

Aracın neye karşı koruduğu ve neyi önleyemediği [SECURITY.md](SECURITY.md) dosyasında (İngilizce) yazıyor.

## Sorun giderme

| Sorun | Çözüm |
| --- | --- |
| "No account could be decrypted" | Yedek parolasını kontrol et. Bu, Authy PIN'in veya Twilio parolan değildir. Boşluklar ve büyük/küçük harfler önemlidir. Parola doğruysa `authenticator_tokens.json` bozuk veya eksik olabilir. |
| "the seed is not Base32 (the IV may be wrong)" | Parola büyük olasılıkla doğru, ama `unique_iv` değeri bu hesaba ait değil. Listeyi yeniden yakala. |
| "missing" veya "invalid" value | Authy bu hesabın değerini göndermemiş ya da araç değeri okuyamıyor. Diğer hesaplar etkilenmez. Listeyi yeniden yakala. Mesaj değişmezse bu hesabı yeni uygulamana elle ekle, diğerlerini `--skip-failed` ile aktar. |
| "Passwords can only be typed in an interactive terminal" | Git Bash yerine PowerShell veya Windows Terminal kullan. |
| "The window cannot be opened" | Tekrar dene ya da yalnızca `authy-export` yazıp menüyü kullan. Windows'ta Python 3.13.0, sanal ortamdan pencere açamıyor. Daha yeni bir sürüm kur. |
| "may upload" | Dosya OneDrive gibi bir bulut klasöründe. Yerel bir klasöre taşı, sonra çevrimiçi kopyayı sil ve çevrimiçi geri dönüşüm kutusunu boşalt. |
| "Same seed" | İki kayıt aynı hesabın kopyası. 2FAS yalnızca birini tutar. |
| Kodlar farklı | İki cihazda da saati otomatik ayarla ve tekrar karşılaştır. |

Authy'nin kendi oluşturduğu, genellikle 7 haneli kod üreten hesaplar `authenticator_tokens` listesinde yer almaz. Bu sitelerde iki adımlı doğrulamayı yeniden kurman gerekir.

Yöntem root'suz Android cihazlarda çalışmaz, çünkü Android'deki Authy yalnızca sistem sertifikalarına güvenir.

## Lisans

[MIT](LICENSE). Bu proje, yakalama yöntemini anlatan Alex K'nin [Authy-iOS-MiTM](https://github.com/AlexTech01/Authy-iOS-MiTM) deposunun fork'u olarak başladı.

Authy, Twilio'nun ticari markasıdır. Bu projenin Twilio, 2FAS, Aegis, KeePassXC veya Bitwarden ile bir bağlantısı yoktur. Geliştirme notları [İngilizce README](README.md#development) dosyasındadır.
