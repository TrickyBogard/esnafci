# Privacy notice / Gizlilik bildirimi

**Status:** Draft for review. This document describes the current application design; it is not a legal determination that every use is outside privacy law.  
**Project:** Esnafci (maintainer-approved candidate name; trademark clearance is pending).
**Contact:** For non-sensitive project or privacy questions, open a GitHub issue without personal data. No personal email address is published. For vulnerabilities use the repository Security tab's private reporting facility when available, as described in [SECURITY.md](SECURITY.md). Do not post vulnerability details publicly.

## 1. What the software does

Esnafci is a locally operated desktop application and a separate browser calculator extension. Ordinary desktop use does not require an account and does not intentionally send catalog, image, pricing, finance or imported file contents to the project maintainer. The desktop server binds to loopback (127.0.0.1). Persistent mode has a temporary local access code/session; the application is not a hosted multi-user service.

The browser extension has no host permissions, content scripts or background network service. It stores only theme and language preferences in browser local storage. Calculator inputs and TSV rows are held in the panel's memory and are not transmitted by the extension. Clicking a link can open the destination chosen by the user; that destination has its own privacy practices.

## 2. Data that may be stored locally

Depending on features used, the local SQLite database and image records can contain:
- product names, SKU/barcodes, descriptions, attributes, costs, prices, inventory and channel profiles;
- financial/order/settlement records imported by the user;
- original image uploads, including the original bytes and any embedded EXIF/ICC/text metadata, stored locally; prepared editing/export copies are re-encoded without those metadata fields;
- normalized product/order snapshots from explicit marketplace API reads;
- user-created mappings between marketplace product IDs and local SKUs, plus a local hash used to bind read history to a selected seller identity (not the API credential itself);
- local preferences and workflow metadata.

The file-mapping wizard temporarily stages uploaded CSV, TSV, XLSX or JSON source bytes in the local database. The source file is deleted in the same database transaction after a successful import. Abandoned wizard sessions are removed after 7 days on application startup or wizard use; the wizard retains at most 15 sessions and accepts files up to 5 MB each. A failed or interrupted session can therefore remain until the cleanup runs.

Normalized marketplace read history is retained locally, up to the latest 20 snapshots per channel and resource. This is a count-based limit, not a fixed number of days. Older snapshots are removed when the application starts or a new snapshot is stored. User-created external-product-ID-to-local-SKU mappings can be removed through the local mapping workflow. Seller-identity hash records are separate; there is currently no per-account reset control, so they remain until the local database is deleted.

## 3. Marketplace connections and external transfers

No marketplace connection is made during ordinary desktop use, demo mode, extension calculation, or offline tests. Real API reads require the user to deliberately run the CLI with explicit live and environment options and provide their own credentials or OAuth configuration. The application may send the minimum request data required by the selected marketplace API and receive seller/product/order data. Some marketplace APIs use POST for an authentication token exchange or read-only query; this is not the same as a marketplace write operation. The current adapters do not provide seller catalog/order mutation endpoints, but live API compatibility and platform permissions are not yet independently verified.

Credentials are read from the user's environment or hidden terminal prompt; the project does not operate a credential collection service. Users must protect their terminal, environment, computer account and database. Do not paste credentials into issues, source files, shared logs or support requests.

If a user exports a file, shares a database, sends an API report, or opens an external website, that transfer is initiated by the user and is outside the application's ordinary local-only behavior.

## 4. Storage and security limits

Default installed data locations are per-user:
- Linux: `~/.local/share/CommerceHub/commerce.sqlite3` (or an absolute `XDG_DATA_HOME`);
- Windows: `%LOCALAPPDATA%/CommerceHub/commerce.sqlite3`;
- macOS: `~/Library/Application Support/CommerceHub/commerce.sqlite3`.
- Source/developer launch via `python app.py` without `--db`: `data/commerce.sqlite3` inside the source tree (the directory is created with restrictive POSIX permissions where supported). Use the installed desktop launcher for the per-user installed path.

Linux/POSIX default directories and database files use restrictive permissions (0700/0600). Windows relies on the current user's local profile ACL. macOS uses a per-user Application Support location and POSIX permissions. These controls are not full-disk encryption. The SQLite database is **not encrypted by the application**; use device encryption, OS account security and protected backups. Backups, WAL/journal files, exported files and files copied by the user may outlive the application.

Uninstalling the desktop application does not intentionally remove the user's database or images. The application does not automatically age out catalog images or finance/catalog records. The user must close the application and manually delete the application data directory if they want to erase them. Removing a row/image from the UI deletes it from the database but does not necessarily shrink the database file; secure_delete reduces recovery from free SQLite pages but is not a certified forensic-erasure process. Deletion from a filesystem or SSD does not guarantee forensic erasure. Browser extension preferences can be removed by clearing the browser's extension data or uninstalling the extension.

## 5. Cookies, logs and telemetry

The desktop local UI uses a short-lived HttpOnly, SameSite=Strict session cookie in persistent mode and presentation preference cookies for theme, layout, density and language. The local HTTP request logger suppresses raw paths, query strings, headers and form data. The application does not include analytics, advertising SDKs, a project-operated telemetry endpoint, silent updates or a remote account service.

The normal desktop launch opens a private local HTML welcome file containing the per-run access code. It is stored in a new per-user directory (0700/0600 on POSIX; user-profile ACL on Windows), not in the browser URL or opener arguments. No third-party resources are loaded. Normal application exit removes the file; a crash may leave an old file whose code is invalid after that application run. Do not share the welcome page or its code. Explicit command-line use may print the per-run access code and local data path to the user's existing terminal; redact before sharing.

## 6. Who decides purposes and legal basis?

The project does not receive the local database in ordinary use and cannot decide why a user imports or processes a customer's personal data. The person or organization operating the software must determine whether it is a controller, processor or otherwise subject to applicable privacy law for its own activity; provide notices, establish a lawful basis, honor data-subject rights, minimize fields, set retention, secure devices and backups, and comply with marketplace contracts and local law.

A local-first architecture does not automatically exempt a business user from KVKK, GDPR or other privacy obligations. Whether the maintainer or a distributor has a separate role depends on the actual facts of distribution, support, telemetry, hosting and access—not simply on the software being local.

## 7. Children's data and sensitive data

Esnafci is not designed to collect children's data or special-category/sensitive personal data. Do not import such information unless you have independently confirmed a lawful and necessary basis and adequate safeguards. Avoid importing customer names, addresses, phone numbers, email addresses or other identifiers when the feature does not need them.

## 8. Changes and contact

This notice must be reviewed whenever data flows, telemetry, hosting, marketplace connectors, support channels or distribution methods change. For non-sensitive privacy questions, use a GitHub issue. Private vulnerability reporting must be enabled and verified before publishing the initial download release; follow the current online security policy. Never include actual customer records or secrets in a public report.

---

# Türkçe özet

Esnafci masaüstü uygulaması normal kullanımda yerel çalışır. Proje sahibine otomatik katalog, görsel, finans veya müşteri verisi göndermez. Tarayıcı eklentisi tema ve dil tercihini tarayıcıda saklar; hesaplama girdileri panel açıkken bellekte kalır.

Dosya sihirbazı yüklenen dosyayı geçici olarak yerel veritabanına alır. Başarılı aktarımda kaynak dosya aynı işlem içinde silinir. Tamamlanmayan oturumlar uygulama açıldığında veya sihirbaz kullanıldığında 7 günden eskiyse temizlenir. En fazla 15 oturum ve dosya başına 5 MB sınırı vardır. Gerçek API okuması yalnız kullanıcının açık CLI komutuyla yapılır; normalize edilmiş geçmiş her kanal/kaynak için en fazla 20 kayıtla sınırlandırılır. Harici ürün ID–yerel SKU eşleştirmeleri yerel eşleştirme ekranından kaldırılabilir. Satıcı kimliği hash kaydı ayrıdır; şu anda hesap bazında sıfırlama kontrolü yoktur ve yerel veritabanı silinene kadar tutulur.

Veritabanı uygulama tarafından şifrelenmez. Linux/macOS dosya izinleri, Windows ise kullanıcı profilinin ACL izinleri kullanılır. Tam disk şifrelemesi, yedek güvenliği ve cihaz güvenliği kullanıcının sorumluluğundadır. Uygulamayı kaldırmak kişisel veritabanını silmez.

Yazılımı kullanan işletme, kendi veri işleme amaçları ve hukuki yükümlülüklerini değerlendirmelidir. Yerel çalışma, KVKK veya GDPR'dan otomatik muafiyet sağlamaz. Bu metin hukuki danışmanlık veya her kullanım için uyumluluk garantisi değildir.
