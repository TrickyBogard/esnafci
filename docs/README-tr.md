# Esnafci — Türkçe kurulum ve kullanım

<img src="../assets/esnafci.svg" alt="Esnafci logosu" width="88" height="88">

Türkiye'de başlayan ücretsiz ve açık kaynaklı bağımsız proje. Bu sınırlı bir halka açık ön sürümdür (prerelease), kararlı veya üretimde doğrulanmış sürüm değildir. Yeni marka adı için resmî marka incelemesi henüz tamamlanmadı; tescil veya hukuki uygunluk garantisi ileri sürülmez. Eski yerel veri yolları ve dosya formatları uyumluluk için aynen korunur.

v0.22.1-rc3, evrensel kanal profili, dosya eşleştirme sihirbazı, güvenli yükleme şablonu dışa aktarımı ve RC2 özelliklerini koruyan açık kaynak yayın adayıdır. Ücretli özellik, abonelik, hesap zorunluluğu, izleyici veya reklam ağı yok. Masaüstünde ve eklentide 30 dil desteği vardır (Türkçe ana kaynak, İngilizce temel sözlük ve 28 dil için yardımcı masaüstü çevirileri — ana dili konuşan insan incelemesi ve etkileşimli RTL erişilebilirlik kontrolü beklenmektedir). Dinamik hata istisnaları ve örnek veri kayıtlarının bir kısmı Türkçe/İngilizce kalabilir. Canlı API doğrulanmadı; mağazaya yazma ve canlı tarayıcı otomasyonu kapalıdır. Makro, formül, harici bağlantı, gömülü nesne, pivot/çizim içeren XLSX şablonları ve 3 ondalıklı para birimleri (ör. BHD, KWD) desteklenmez ve açıkça reddedilir.

**Canlı pazaryeri durumu: TEST EDİLMEDİ / DOĞRULANMADI.** Gerçek satıcı hesaplarına ve gerekli erişim bilgilerine ulaşamadığımız için hiçbir canlı pazaryeri API veya gerçek mağaza uçtan uca testi tamamlanmadı. Altı pazaryeri hedefi için yalnızca sentetik verilerle çevrimdışı otomatik test yapılmıştır.

**[Güncel ön sürümü GitHub Releases üzerinden indirin](https://github.com/TrickyBogard/esnafci/releases).** İlk dağıtım kapsamı: Linux DEB, deneysel RPM ve kaynak RPM, taşınabilir Linux, Chromium/Firefox/Opera imzasız eklenti ZIP'leri. [Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) yeniden giriş düzeltmesini içerir; gerçek Windows CI testleri geçti, kişisel cihazda yeniden deneme bekleniyor. Intel ve Apple Silicon paketleri [ayrı macOS ZIP ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview) üzerinden sunulur; DMG, Flatpak ve AppImage bekletilir. MSI veya Setup kurucusu yoktur.

**İlk defa mı kullanıyorsunuz?** [Adım adım kullanım kılavuzu (Türkçe)](USER-GUIDE-tr.md) · [English user guide](USER-GUIDE.md). Doğru paketi indirme, ilk ürünü oluşturma, görsel hazırlama, dosya eşleştirme, fiyat/katkı hesabı, finans, simülasyonlar ve yedekleme rehberde örneklerle anlatılır.

## Proje durumu

Esnafci bağımsız bir açık kaynak yazılım projesidir. Herhangi bir pazaryerinin resmî entegratörü, iş ortağı veya onaylı ürünü değildir. Pazaryeri adları yalnızca uyumluluk hedeflerini belirtmek için kullanılır; bağlılık veya onay iddiası yoktur. Canlı bağlantılar ve üretim kullanımı doğrulanmadan üretime hazır olduğu ileri sürülmez.

**Gerçekte test edilenler:** Trendyol, Hepsiburada, Amazon Türkiye ve ÇiçekSepeti için sentetik API yanıtlarıyla ürün/sipariş okuma; Pazarama ve GetirÇarşı için sentetik yerel dosya köprüleri. 12 kaynak/hedef kombinasyonu otomatik ve çevrimdışı kontrol edilmiştir. Bu, gerçek mağaza hesabı veya canlı API testi değildir.

**Çıkış noktası:** Ben aktif bir e-ticaret satıcısı değilim ve pazaryerlerinin gerçek operasyon süreçlerinde deneyimim yok. Esnafci'yi, çevrimiçi satış yapan bir yakınıma yardımcı olmak amacıyla yapay zekâ desteğiyle geliştirdim. Proje, profesyonel satıcı desteği ya da resmî entegrasyon vaadi değil, ücretsiz ve açık kaynaklı pratik bir araçtır.

**Esnafci'yi birlikte geliştirelim:** Programı gerçek bir mağazada günlük işlerimi yürütmek için kullanmadığımdan, gözümüzden kaçan ihtiyaçlar veya geliştirilmesi gereken işlevler olabilir. Eksik gördüğünüz özellikleri, kullanım ve erişilebilirlik zorluklarını, çeviri düzeltmelerini ve önerilerinizi [GitHub Issues](https://github.com/TrickyBogard/esnafci/issues) üzerinden paylaşmanız bizi çok mutlu eder. Anonimleştirilmiş veya sentetik örnekler kullanabilirsiniz; lütfen parola, API anahtarı, gerçek müşteri kaydı ya da başka kişisel veri paylaşmayın. Amacımız, Esnafci'yi gerçek kullanıcıların deneyimleriyle birlikte geliştirmek ve herkes için ücretsiz, anlaşılır ve kullanıcı dostu tutmaktır. Projenin kapsamı ve güvenlik sınırları içinde mümkün olan iyileştirmeleri yapmaya çalışacağız.

## Windows ve macOS

[Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview): Windows 10/11 x64 hedeflenir. [Windows CI](https://github.com/TrickyBogard/esnafci/actions/runs/46504738326) üzerinde yeniden başlatma, yeni kodla giriş, eski oturum ve çift başlatmayı reddetme, güvenli çıkış ve veri koruma testleri geçti. Kişisel Windows cihazında yeniden girişin elle tekrar doğrulanması bekleniyor. ZIP'i bütünüyle ayıkla ve `Esnafci.exe` dosyasına çift tıkla; normal kullanımda terminal, Python veya Node.js gerekmiyor. Eksik Microsoft çalışma zamanı DLL uyarısı alırsan [resmî ücretsiz Microsoft x64 çalışma zamanı](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) ayrı kurulabilir. Paket imzasızdır; işletim sistemi güvenlik korumalarını devre dışı bırakma.

macOS Intel ve Apple Silicon için ZIP/DMG yayın adaylarının yerel mimarilerde CI derleme ve temel çalıştırma testleri geçti. Noter onayı, Developer ID imzası ve kişisel Mac üzerinde Finder testi doğrulanmadı. [ayrı macOS ZIP ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview) içinden Apple Silicon için arm64, Intel için x86_64 ZIP seçin, arşivi çıkarın ve Finder'da Esnafci.app'i açın. Paketlere yalnızca ek yerel lisans bildirimleri eklendi; uygulama ikilileri değişmedi. En az macOS 13 gerekir (CI macOS 15 üzerinde çalıştı). Kişisel Mac'te yeniden giriş ve Finder testi yapılmadı; Gatekeeper imzasız uygulamayı engelleyebilir. Sistem güvenlik korumalarını kapatmayın. DMG bekletilir.

## Linux Mint / Ubuntu

İndirilen DEB dosyasının bulunduğu klasörde terminal aç (kaynaktan derlediğinde dosya `dist/` içindedir).

```bash
sudo apt install ./esnafci_0.22.1-rc3_all.deb
esnafci --demo
```

Kurulum bağımlılıkları eksikse apt bunları dağıtım deposundan indirir; mevcut veri silinmez. Uygulama menüsünden Esnafci'ı açarsan **normal**, kalıcı mod başlar. Demo için terminalden --demo seç. Masaüstünden başlatınca terminal açılmaz; varsayılan tarayıcıda özel bir karşılama sayfası açılır. Giriş kodunu kopyalayıp **Esnafci’yi aç** düğmesini seç ve yerel giriş ekranına yapıştır. Uygulama içindeki **Esnafci’den çık** düğmesi sunucuyu durdurur; yalnızca tarayıcı sekmesini kapatmak sunucuyu durdurmaz. Normal çıkışta geçici karşılama dosyası silinir. Komut satırını tercih edenler `esnafci --no-browser` ile mevcut terminallerinde URL ve giriş kodunu görebilir. Her hedef paket için grafiksel başlatma ayrıca doğrulanmalıdır. Çalışan eski sürüm varsa kapat veya örneğin `esnafci --demo --port 8767` kullan.

Veriler Linux'ta varsayılan olarak `~/.local/share/CommerceHub/commerce.sqlite3` içinde tutulur (mutlak XDG_DATA_HOME verilirse onun altında). Windows hedefi `%LOCALAPPDATA%/CommerceHub/commerce.sqlite3`, macOS hedefi `~/Library/Application Support/CommerceHub/commerce.sqlite3`. Windows ACL denetimi ayrıca gerekli; yerel kullanıcı profilinin izinlerine dayanır.

## Kurulum yapmadan Linux taşınabilir paket

İndirilen taşınabilir arşivin bulunduğu klasörde (kaynak derlemesinde `dist/`):

```bash
tar -xzf esnafci-linux-portable-0.22.1-rc3.tar.gz
cd Esnafci-Linux
./esnafci --demo
```

Sistemde Python, Pillow, openpyxl ve defusedxml gerekir. AppImage değildir. Normal modda kurulu uygulamayla aynı kişisel veri konumunu kullanır; iki kopyayı eş zamanlı çalıştırma. Eski v0.19 kurulumun normal veri yolu değişmedi; zaten kurulu veri dosyan varsa yeniden taşıma yapma.

## Eski verileri taşımak (isteğe bağlı)

Demo için gerekmez. **Önce eski sunucuyu durdur.** Normal masaüstü uygulamasını ilk defa çalıştırmadan önce, gerçek eski veritabanı dosyasının yoluyla:

```bash
esnafci --migrate "$HOME/İndirilenler/commerce-hub-v0.18/data/commerce.sqlite3"
```

Hedef varsa üzerine yazılmaz. Kaynak değişmez. Kurulu uygulama dosyaları ile kişisel veriler ayrı tutulur. Normal yedekleme için uygulama kapalıyken veritabanını güvenli kişisel bir konuma kopyala.

## Eklenti kurulumu (geliştirme testi)

1. Kendi tarayıcına uygun eklenti ZIP dosyasını çıkart (kaynak derlemesinde doğrudan `dist/` altındaki klasör de kullanılabilir):
   - Chrome / Brave / Edge: extension-chromium
   - Firefox: extension-firefox
   - Opera: extension-opera
2. Chrome'da chrome://extensions, Brave'de brave://extensions, Edge'de edge://extensions. Geliştirici modu, Paketlenmemiş öğe yükle; klasörü seç.
3. Firefox: about:debugging#/runtime/this-firefox → Geçici eklenti yükle → klasördeki manifest.json. Bu geçici yükleme tarayıcı kapanınca kaybolabilir.
4. Opera: opera://extensions → geliştirici modu → paketlenmemiş klasörü seç (tarayıcı sürümüne göre değişebilir).
5. Araç çubuğundaki simgeden hesaplayıcıyı aç. Desteklenen arayüzlerde yan panel de mevcut. Üç tarayıcı paketi oluşturuldu; gerçek Chromium ve Mozilla Firefox çalışma testleri geçti. Brave, Edge, Opera'nın kendi ortamlarındaki çalışma testleri ve mağaza onayı henüz tamamlanmadı.

Fiyat / Toplu / Yardım sekmeleri; dil ve tema kaydedilir. İlk açılışta tarayıcı dili seçilir; sağ üst dil listesi ile değiştir. 30 seçeneğin hepsinde eklenti çevirisi var. Dil değişimi masaüstünde de üst menüden yapılabilir. Fiyatlar manuel girilir. Bulk bölümünde Excel'den sütunları kopyala, sonuç TSV olarak indir. Ürün verileri tarayıcı eklentisi tarafından kalıcı kaydedilmez veya gönderilmez. Yerel panel bağlantısı 8766 portu içindir; başka port başladıysa adresi elle aç.

## Doğrulama

Excel aktarımı için openpyxl ve etkin defusedxml koruması gerekir. Koruma eksik veya kapalıysa XLSX reddedilir; CSV çalışmaya devam eder.

```bash
python3 test_all.py
```

Python + Node testlerinin yanında altı kanalın çevrimdışı örnekleri çalışır. Canlı API veya gerçek tarayıcı testinin yerini tutmaz. Önceki sürümlerin tam işlev ve gelişim notları [burada](HISTORY-tr.md).

## Projenin amacı

Esnafci ücretsiz kalacak. Ayrı proje: [AI-MAM Core](https://ai-mam-core.pages.dev). Bu yalnızca ayrı projeye şeffaf bir bağlantıdır. Sponsorluk için hesap açılmadı; vergi/SGK şartları teyit edilmeden gelir tahsil edilmeyecek.

Linux için tüm regresyon ve paket kontrollerini tek komutla çalıştır: `python3 verify_linux.py`. Sadece paket denetimi için `python3 verify_linux.py --packages-only`. Python, Node, Pillow, openpyxl, defusedxml, dpkg-deb ve tar gerekir. Kurulum yapmaz, gerçek veritabanına dokunmaz.

Diğer Linux dağıtımlarında (Python, Pillow, openpyxl ve defusedxml önceden kuruluysa) taşınabilir arşivi açıp `python3 install-user.py` ile yalnız kendi hesabına kurabilirsin. Sudo gerekmez; DEB paketinin dosyalarını değiştirmez. Aynı sürümün üzerine yazmayı reddeder.

Gerçek Chromium testi için `python3 verify_linux.py --browser`, gerçek Mozilla Firefox testi için `python3 verify_linux.py --firefox` (Playwright / yerel tarayıcı gerekir). İndirme veya mağaza işlemi yapmaz. Tarayıcı/eklenti yükleme engellenirse BLOCKED bildirir; Brave, Edge ve Opera gerçek çalışma testi kendi ortamlarında ayrıca yapılmalıdır.

Mağaza ilan bilgileri, gizlilik beyanları, izin gerekçeleri ve Safari fizibilite notu için [EXTENSION-STORE.md](EXTENSION-STORE.md) ve [RELEASE.md](RELEASE.md) belgelerine bakın.

## Gizlilik ve veri saklama

Masaüstü uygulaması normal kullanımda yerel çalışır. Dosya sihirbazına yüklenen kaynak dosyalar başarılı aktarımda aynı işlem içinde silinir; terk edilen oturumlar uygulama açıldığında veya sihirbaz kullanıldığında 7 günden eskiyse temizlenir. En fazla 15 oturum ve dosya başına 5 MB sınırı vardır. Normalize edilmiş API okuma geçmişi her kanal ve kaynak için en fazla 20 kayıtla sınırlandırılır. Veritabanı uygulama tarafından şifrelenmez; cihaz ve yedek güvenliği kullanıcıya aittir. Uygulamayı kaldırmak veritabanını silmez. Ayrıntılar için [Gizlilik Bildirimi](../PRIVACY.md) ve [Kullanım Koşulları](../TERMS.md) belgelerine bakın.
