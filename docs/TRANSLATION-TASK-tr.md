# Esnafci — Ayrıntılı 30 dil çeviri tamamlama görevi

**Sadece çeviri.** Mevcut v0.21 masaüstü ve eklenti işlevlerini, veri yollarını, güvenlik ve Excel korumalarını, API kilitlerini, tema ve arayüz düzenini koru. Yeni özellik, yeniden tasarım, ağ servisi, API anahtarı, ücretli bağımlılık yok. Türkçe kaynak ve İngilizce temel sözlük sabit kalacak.

## Kaynaklar

- `locales/desktop-en.json`: 955 tam kaynak anahtarı ve İngilizce değer.
- `locales/desktop-LOCALE.json`: 28 dile ait başlangıç kısmi çeviri dosyaları.
- `locales/desktop-core.psv`: temel terminoloji (58 etiket).
- `locales/desktop-notices.json`: kısmi çeviri uyarıları.
- `python packaging/build_desktop_core.py --export de` örneği kalan statik metni gösterir (28 dilin her biri için kullanılabilir; bu komut çeviri yapmaz).
- Diller: es, zh-Hans, zh-Hant, hi, ar, fr, bn, pt, ru, ur, id, de, ja, vi, ko, ta, te, mr, pa, fa, sw, it, th, ms, nl, pl, uk, tl.

## İstenen çalışma

Her dil dosyasındaki eksik/İngilizce kalan gerçek kullanıcı metinlerini tamamla. Uzun HTML parçalarında yalnız görünen metni çevir; mevcut çevirileri terminoloji açısından düzeltmek gerekirse düzelt, özgün anahtarı değiştirme. HTML etiketlerini, form alanı adlarını ve değerlerini, bağlantıları, makine kimliklerini, komutları, para birimleri, SKU ve örnek CSV/JSON şema adlarını aynen koru. Uyarılar ve koşullar anlam kaybına uğramasın. Birim katkı muhasebe kârı değildir. Canlı API hazır değildir. Kullanıcı verisi çevrilmeyecek veya dışarı gönderilmeyecek.

Bir dosyayı tamamladıktan sonra diğerine geç; 28 ayrı kullanıcı onayı veya yeni sürüm üretme. Uzun iş için tamamlanan dil dosyalarını koru. Çevirileri uydurma: İngilizce bırakılan marka/teknik ad/sabit komutları ve çevirilemeyen kısımları ayrı raporla. Sadece anahtar sayısı ve test başarılı diye dilsel doğruluk iddia etme. Sağdan sola dillerin ayrıntılı ekran erişilebilirliğini ayrıca değerlendir; emin değilsen mevcut karışık dil uyarısını koru ve raporla.

## Doğrulama

- `python -m unittest discover -s tests -p 'test_v021.py' -v`
- `python -m unittest discover -s tests -p 'test_desktop_core_localization.py' -v`
- Tüm 28 dosya için kaynak anahtar kapsamı, İngilizce kalan gerçek metinler ve gerekçeli değişmeyen teknik terimlerin raporu.
- Kısmi uyarı ve erişilebilirlik metadata'sı, gerçekten tamamlandığında dar kapsamda güncellenebilir; tamamlanmamış alanı tam diye işaretleme.
- Bu aşamada paket üretme veya GitHub'a yükleme. Nihai doğrulamayı tamamlanan bütün dil dosyaları üzerinden tek defa yapacağız.
