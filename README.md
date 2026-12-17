<p align="center"><img src="docs/logo.svg" width="140" alt="Buzcam logosu"></p>

# Buzcam

Thermalright sıvı soğutucuların ekranında istediğin videoyu oynatan, hafif bir Windows programı. TRCC'nin yerine geçer.

[English below](#english)

![Kütüphane](docs/kutuphane.png)

## Kimler için?

- Thermalright soğutucusunun ekranı olan ve **TRCC'nin donmasından, çökmesinden bıkanlar**
- Videoyu önce dönüştürmekle uğraşmadan **dosyayı bırakıp oynatmak isteyenler**
- Ekranda CPU/GPU değerlerini ya da saati sade bir tasarımla görmek isteyenler
- Bu ekranların nasıl çalıştığını merak eden, kendi programını yazmak isteyen geliştiriciler

Soğutucunun ekranı yoksa, sadece RGB ışığı varsa ya da fan hızı ayarlamak istiyorsan bu program sana göre değil. Linux kullanıyorsan [thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) daha uygun.

## Neler yapıyor?

- MP4, MKV, WebM, MOV, AVI, GIF, PNG, JPG ve daha fazlasını dönüştürmeden oynatır (ses çıkmaz)
- Ekran destekliyorsa saniyede 60 kareye kadar çıkar, gerçek hızı gösterir
- Görüntüyü fareyle kaydırma ve yakınlaştırma; hız, parlaklık ve yön ayarı
- Tek videoyu döngüye alma ya da hepsini sırayla oynatma
- Videonun üstünde 4 gösterge düzeni: halka, ikili, alt şerit, saat
- USB bağlantısı koparsa kendisi yeniden bağlanır
- Arka planda çalışır, istersen Windows'la birlikte açılır

![Göstergeler](docs/gostergeler.png)

## Kurulum

1. [Releases](../../releases) sayfasından `Buzcam-Kurulum.exe` dosyasını indir, aç ve kur. Masaüstüne Buzcam kısayolu gelir.
2. TRCC'yi kapat. İki program ekranı aynı anda süremez.
3. Buzcam'i aç ve yönetici iznini onayla. İzin, USB disk gibi görünen ekranlara komut göndermek ve TRCC'yi kapatabilmek için istenir.

Program imzasız olduğu için Windows uyarı gösterebilir: **Ek bilgi > Yine de çalıştır**. İstersen aşağıdaki gibi kendin derle. Kurmadan kullanmak için `Buzcam-Windows.zip` dosyasını bir klasöre çıkarman yeterli.

## Hangi ekranlar?

Aynı isimli soğutucular farklı USB kartlarıyla satılabiliyor; belirleyici olan USB kimliği.

| USB kimliği | Durum |
| --- | --- |
| `87AD:70DB` | Frozen Warframe Pro 360 (320×320) üzerinde denendi |
| `0402:3922`, `87CD:70DB` | Kod hazır, gerçek cihazda denenmedi |
| `0416:5302` | Kod hazır, gerçek cihazda denenmedi |
| `0416:5406`, `0418:5303`, `0418:5304` | Kod hazır, gerçek cihazda denenmedi |

Denenmemiş bir ekranın varsa sonucu yaz, çok işe yarar. **Ayarlar > Tanı bilgisini kopyala** düğmesinin verdiği metni [Issues](../../issues) sayfasına yapıştır. Metinde son açtığın dosyaların adı geçebilir; paylaşmadan önce göz at.

## Bilinen sınırlar

- CPU sıcaklığı için [HWiNFO](https://www.hwinfo.com) açık olmalı ve "Shared Memory Support" seçili olmalı.
- GPU değerleri şimdilik yalnızca AMD kartlarda okunuyor.
- Arayüz yalnızca Türkçe.
- RGB ışık ve fan kontrolü yok.

## Geliştirme

```
pip install -r requirements.txt pytest
python -m buzcam
python -m pytest tests
```

Windows paketini üretmek için: `pip install zstandard pefile ziglang` ve ardından `python build/pack.py`. Kurulum dosyası ve zip `dist/` klasörüne çıkar.

## Lisans ve teşekkür

[GPL-3.0](LICENSE). USB protokolü bilgisi büyük ölçüde [thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) projesinin emeğine dayanır; ayrıntılar [UCUNCU_TARAF.md](UCUNCU_TARAF.md) dosyasında.

Buzcam bağımsız bir projedir, Thermalright ile bağlantısı yoktur. Kodun büyük kısmı Claude (yapay zekâ) yardımıyla yazıldı.

## English

Buzcam is a lightweight Windows app that plays any video on the LCD of Thermalright liquid coolers, as a replacement for TRCC.

**Who it is for:** owners of Thermalright coolers with an LCD who are tired of TRCC freezing, people who want to drop in a file without converting it first, and developers curious about how these panels work. It does not control RGB lighting or fans. On Linux, use [thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) instead.

**Status:** tested on one real device, a Frozen Warframe Pro 360 (`87AD:70DB`, 320×320, up to 60 fps). Other USB ids are implemented but untested. The interface is in Turkish only for now.

**Install:** download and run `Buzcam-Kurulum.exe` from [Releases](../../releases), close TRCC, start Buzcam. A portable zip is there too.
