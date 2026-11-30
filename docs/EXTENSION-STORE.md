# Browser Extension Store & Sideload Guide / Tarayıcı Eklentisi Mağaza ve Kurulum Rehberi

## 1. Store Listing Metadata (Unsigned Candidates)

- **Name / Ad:** Esnafci
- **Version / Sürüm:** `0.22.1` (extension manifests require numeric dotted version)
- **Short description (EN):** Free, offline-first e-commerce unit contribution calculator and bulk TSV pricing companion.
- **Kısa açıklama (TR):** Ücretsiz, çevrimdışı çalışan e-ticaret birim katkı hesaplayıcı ve toplu TSV fiyatlandırma yardımcısı.
- **Full description (EN):**
  Esnafci is an independent, local-only browser companion for e-commerce sellers. Calculate unit contribution after gross discount, commission, shipping, and other expenses, find the minimum price for a target contribution, and process up to 1,000 spreadsheet TSV rows in bulk without leaving your browser.
  - 30 UI languages (including Arabic, Persian, and Urdu RTL support) and light/dark theme.
  - Locale-aware decimal digit normalization; exact integer-cent math with half-up rounding.
  - Strictly offline: no marketplace scraping, no automatic desktop bridge, no accounts, no analytics, and no network requests.
  - Contribution is an indicative model, not accounting profit or official marketplace commission advice.
- **Ayrıntılı açıklama (TR):**
  Esnafci, e-ticaret satıcıları için bağımsız ve yalnızca yerel çalışan bir tarayıcı yardımcısıdır. İskonto, komisyon, kargo ve diğer giderlerden sonra birim katkıyı hesaplayın, hedef katkı için gereken minimum fiyatı bulun ve 1000 satıra kadar Excel/TSV verisini tarayıcı içinde toplu olarak işleyin.
  - 30 arayüz dili (Arapça, Farsça, Urduca RTL desteği dahil) ve açık/koyu tema.
  - Yerel ondalık rakam desteği ve tam kuruş aritmetiği.
  - Tamamen çevrimdışı: mağaza kazıması, otomatik masaüstü köprüsü, hesap zorunluluğu, izleyici veya ağ isteği yoktur.
  - Katkı tahmini gösterge niteliğindedir; muhasebe kârı veya resmî komisyon tavsiyesi değildir.

## 2. Privacy Disclosure & Permission Justification

- **Permissions / İzinler:**
  - **Chromium (`esnafci-chromium-0.22.1.zip`):** `"permissions": ["sidePanel"]` only — required solely to display `panel.html` in the browser side panel alongside the popup action.
  - **Firefox (`esnafci-firefox-0.22.1.zip`):** No extra API permissions (`"permissions"` omitted); uses `sidebar_action` and `browser_specific_settings.gecko.data_collection_permissions.required: ["none"]`.
  - **Opera (`esnafci-opera-0.22.1.zip`):** No extra API permissions (`"permissions"` omitted); uses `sidebar_action`.
- **Host permissions:** None (`host_permissions` is absent).
- **Content scripts:** None (`content_scripts` is absent).
- **Background scripts / remote code:** None. `content_security_policy.extension_pages` enforces `script-src 'self'; object-src 'none'; connect-src 'none'; base-uri 'none'`.
- **Data handling:** Only theme (`light`/`dark`) and UI language code are stored in local browser storage (`localStorage`). Calculator inputs and TSV rows stay in panel memory and are never transmitted. User-clicked links (`http://127.0.0.1:8766/` and `https://ai-mam-core.pages.dev`) use `rel="noopener noreferrer"`.

## 3. Manual / Unpacked Installation Guide

1. **Chrome / Brave / Edge (`dist/extension-chromium` or unzip `dist/esnafci-chromium-0.22.1.zip`):**
   - Open `chrome://extensions` (or `brave://extensions`, `edge://extensions`).
   - Enable **Developer mode**.
   - Click **Load unpacked** and select the extracted `extension-chromium` folder.
   - Note: Branded Google Chrome builds (137+) may disable `--load-extension` CLI flags in automated runs; interactive UI loading via `chrome://extensions` remains the supported developer sideload path.
2. **Firefox (`dist/extension-firefox` or unzip `dist/esnafci-firefox-0.22.1.zip`):**
   - Open `about:debugging#/runtime/this-firefox`.
   - Click **Load Temporary Add-on...** and select `manifest.json` inside `extension-firefox`.
   - Note: Temporary add-ons unload when Firefox closes; permanent installation requires signing via AMO.
3. **Opera (`dist/extension-opera` or unzip `dist/esnafci-opera-0.22.1.zip`):**
   - Open `opera://extensions`, enable **Developer mode**, and click **Load unpacked** on `extension-opera`.

## 4. Safari Feasibility Note (macOS)

- **Current status:** Not built or packaged in this Linux RC (`BLOCKED` — requires Xcode on macOS and an Apple Developer Program account for signed distribution).
- **Technical feasibility:** The shared panel implementation (`panel.html`, `panel.css`, `panel.js`, `math.js`, `locales.js`) uses standard Web APIs, `localStorage`, `Intl.NumberFormat`, and `Blob` download with **zero** Chromium/Firefox-specific runtime APIs. Only Chromium's `sidePanel` manifest key is browser-specific; `action.default_popup` works standalone.
- **Minimal port path (when macOS + Xcode + Apple Developer decision exists):** Strip the `sidePanel` permission/key from a base MV3 manifest and run Apple's built-in `xcrun safari-web-extension-converter --macos-only` (included free with Xcode) or App Store Connect's Safari Web Extension Packager to wrap it in a macOS container app. No new rewrite or paid third-party SDK is required, and macOS users can already run the Chromium or Firefox extension bundles on macOS without waiting for Safari.
