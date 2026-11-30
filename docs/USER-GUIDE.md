# Esnafci — User guide

[🇹🇷 Türkçe kullanım kılavuzu](USER-GUIDE-tr.md) · [Project README](../README.md) · [Downloads / Releases](https://github.com/TrickyBogard/esnafci/releases)

**Applies to v0.22.1-rc3.** Esnafci is a free, independent, local-first workspace for product preparation, file-based workflows and indicative financial calculations. It is not a verified production marketplace integration or an accounting system. This guide describes the limited public preview, not a stable release. Linux DEB/RPM/portable and browser extension development ZIPs are the initial scope. The [Windows x64 portable preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) includes a correction for the reported restart/re-login failure; native automated retests passed, personal-device retesting remains pending; Intel and Apple Silicon ZIPs are available in the [separate macOS ZIP preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview); DMG, AppImage and Flatpak remain withheld. Check the release's actual assets and [distribution status](RELEASE.md) before downloading.

## 1. Start here — five minutes

1. Choose the package for your operating system in Releases, not the automatic GitHub source-code ZIP.
2. Start Esnafci (see the platform instructions below). The desktop launcher opens your default web browser automatically, but the application runs on your own computer.
3. On the private welcome page, copy the temporary local access code, select **Open Esnafci**, and paste the code into the login form. It is not a marketplace API key or an online account password.
4. Open **Products** and create a made-up product with a unique SKU. Try editing its image and calculating a sale price. You can work without internet access and without a seller account.
5. Use **Quit Esnafci** inside the application when finished. Closing just the browser tab does not stop the local process.

The following diagrams illustrate the real workflow; they are not screenshots.

```mermaid
flowchart LR
  A[Start Esnafci] --> B[Private welcome page]
  B --> C[Copy local code and sign in]
  C --> D[Local workspace]
  D --> E[Quit Esnafci]
```

### Which download?

| Package | How to use it |
|---|---|
| [Windows x64 portable preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview): `Esnafci-Windows-portable.zip` (Windows 10/11 x64) | Extract the entire ZIP and double-click `Esnafci.exe`. No Python, Node.js or terminal is required for ordinary use. This is not an MSI or Setup installer. |
| Debian / Ubuntu / Linux Mint: `esnafci_0.22.1-rc3_all.deb` | Open with the system package installer, or run the command below in the download directory. Then start Esnafci from the applications menu. |
| RPM: `esnafci-0.22.1-0.3.rc3.noarch.rpm` | Experimental RPM-format candidate. Target-distribution installation is not yet verified. The `.src.rpm` is for rebuilding, not ordinary installation. |
| Linux portable: `esnafci-linux-portable-0.22.1-rc3.tar.gz` | Extract and run the included `esnafci` launcher; requires host Python 3.10+, Pillow, openpyxl and defusedxml. Not a self-contained AppImage. |
| Browser extension: Chromium, Firefox or Opera ZIP | Separate manual calculator; see section 9. |
| macOS Intel / Apple Silicon | Use the [separate macOS ZIP preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview) (x86_64 / arm64 respectively). Extract the ZIP and open Esnafci.app. Unsigned/ad-hoc, not notarized; real Finder and restart/re-login tests pending. Gatekeeper may block it. macOS 13 minimum; CI used macOS 15. |
| DMG, AppImage, Flatpak | Withheld. See [release status](RELEASE.md). |

Linux DEB installation from the folder containing the downloaded file:

```bash
sudo apt install ./esnafci_0.22.1-rc3_all.deb
```

Linux portable archive, from the download folder (after installing the required system dependencies):

```bash
tar -xzf esnafci-linux-portable-0.22.1-rc3.tar.gz
cd Esnafci-Linux
./esnafci
```

For an optional account-only Linux menu installation, run `python3 install-user.py` inside the extracted folder. No sudo is needed for that step. Never run Esnafci itself as root. See the [portable instructions](../README.md#portable-linux).

The Windows portable preview is unsigned. Native automated restart/re-login passed; personal-device testing is pending. If a Microsoft runtime DLL is missing, use [Microsoft's official free x64 Visual C++ redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Do not disable operating-system security protections.

### Normal mode versus demo

| Normal / persistent | Demo |
|---|---|
| Starts from the desktop icon or Windows EXE. | Optional test mode populated with fictional data. |
| Records remain on your computer after closing. | Uses a separate temporary SQLite database, removed on normal exit. |
| Use your own catalog, files and local calculations. | No keys or seller account required. Never enter real customer data here. |

Optional developer/test commands: installed Linux `esnafci --demo`, extracted Linux `./esnafci --demo`, or Windows PowerShell in the portable folder `.\Esnafci.exe --demo`. In normal mode the login code is generated per run. The session locks after 30 minutes of inactivity; use **Lock** to revoke the current session manually. **Quit Esnafci** stops the process.

## 2. Understand the workspace

| Menu (English / Turkish) | Purpose |
|---|---|
| Overview / Genel bakış | Local counts, low-stock notices and shortcuts. Not a live marketplace dashboard. |
| Products / Ürünler | Catalog, physical stock, costs, product studio, images and sales terms. |
| Channels and templates / Kanallar ve şablonlar | Channel profiles, file mapping and draft export. |
| Orders / Siparişler | Test order, cancellation and stock simulation. |
| Finance / Finans | Local order, transaction and payout file comparisons. |
| Demo Lab / Deneme Laboratuvarı | Stock and price automation, bulk listing, channel data center and adapter information. |
| Help / Yardım | Built-in guided tour, module instructions, data safety and troubleshooting. |

Use the top controls to change language, light/dark theme, menu position and table density. Ctrl+K opens quick navigation. The selected presentation preferences are retained in the browser for that local address. There are 30 locale options; some dynamic strings and example records may remain Turkish/English, and assisted translations still need native-speaker review.

## 3. Create and prepare a product

Open **Products → Product preparation / Product studio**. Use **Product information**, then **Save and continue to images**. Example values (all fictional):

| Field | Example |
|---|---|
| SKU / unique stock code | GUIDE-001 |
| Product name | Sample ceramic mug |
| Barcode | Leave blank if unavailable; retain leading zeros when importing text identifiers |
| Currency | TRY |
| Unit cost | 100.00 |
| Physical stock | 20 |

SKU identifies the product in your catalog; a channel SKU and a barcode are different identifiers. If needed, add brand, category, description and attributes (one name: value per line). Save, search by SKU/name/barcode, or use Edit to change an existing product. Keep costs and stock accurate. A low-stock notice appears for two units or fewer; it does not order replenishment.

### Prepare images

1. Open the saved product's **Images** step. Add JPG, PNG or WebP files (choose files or drag and drop).
2. Choose crop/ratio, dimensions, rotation and focus. Use the live approximate preview.
3. Create the prepared image and compare the before/after views. The server creates the final file; your original source file remains untouched.
4. Export the prepared images in a ZIP with a SKU manifest through the template export workflow.

Limits: up to 10 images per product, 20 MB per file, 40 MB per upload, 64 MP and 16,000 pixels per side for input; prepared dimensions 64–3000 pixels per side. Original image bytes and metadata may be kept locally; prepared copies are re-encoded without the original EXIF/ICC/text metadata. The app does not upload images to stores.

### Import or edit many products

Use **Bulk add products** to download the provided CSV/XLSX template, upload populated files, or paste CSV. A simple example using semicolon separators:

```csv
sku;name;barcode;currency;cost;stock
GUIDE-002;Sample notebook;;TRY;45;30
GUIDE-003;Sample pencil holder;;TRY;60;15
```

The simple bulk add does not overwrite existing SKUs; errors reject the import rather than silently importing only some rows. On the catalog table, **Edit table** supports preview and confirmation for cost and stock updates on up to 50 products on the current page. For flexible column names and deliberate existing-product updates, use the file wizard below.

## 4. Channel profiles and file mapping

```mermaid
flowchart TD
  A[Product catalog and images] --> B[Channel profile]
  F[CSV / TSV / XLSX / JSON file] --> C[Map columns and preview]
  B --> C
  C -->|Fix errors| C
  C -->|Confirm local import| D[Local catalog or finance records]
  D --> G[Price and contribution review]
  G --> E[Export draft and image manifest]
  E --> H[User reviews separately]
```

Open **Channels and templates → Universal channel profile**.

1. Choose an existing channel or add a new custom channel (e.g. Example Shop).
2. For an ordinary file-based workflow choose **File transfer** and **Local file workflow**. Set the currency, file type, encoding, delimiter, decimal separator, thousands separator, date format, sheet, header and first data row as appropriate.
3. Save the profile. It can be exchanged as a validated JSON profile without credentials. An optional HTTPS seller-panel link is opened only by the user's explicit action. Adding a profile does NOT create a working API integration.

Example: a CSV using semicolons, decimal commas and dates like 30.11.2026 should use the corresponding settings. Keep identifier columns as text to preserve leading zeros. Zero-decimal currencies such as JPY are supported in the profile workflow; three-decimal currencies such as BHD and KWD are rejected, not silently rounded.

### File mapping wizard

Choose **File mapping wizard** from Channels and templates.

1. Choose your channel and target: products, finance orders, finance transactions or finance payouts. Upload CSV, TSV, XLSX or supported JSON and set the source format.
2. Select the source column for each required target field. If appropriate, supply a constant (e.g. TRY) instead. Optional advanced dictionary, text concatenation and validation rules use structured JSON, not executable scripts.
3. Create a preview. Inspect the proposed rows and any existing-product differences. Correct invalid rows and preview again.
4. Keep **Add only (preserve existing)** for new products. To intentionally update existing products, choose the existing-update mode and explicitly approve the differences. A changed target requires a fresh valid preview.
5. Confirm the atomic local import only when the error count is zero. Save reusable mappings to your channel profile when appropriate.

Example mapping: source columns ProductCode, Title, Cost, Quantity → target sku, name, cost, stock; set currency to TRY if the entire file uses TRY. Do not guess a missing required value.

Up to 5 MB, 5,000 data rows and 80 columns per wizard input. Use plain values, not formulas, for imports. XLSX requires openpyxl with active defusedxml protection; CSV is an alternative. The wizard temporarily stores source bytes locally, removes them on successful import, and cleans abandoned sessions older than seven days on startup/wizard use (at most 15 sessions).

## 5. Calculate selling prices and prepare channel files

Open the product studio's **Sales terms** step. Select a channel and the relevant SKU(s). Enter selling price, discount, commission, shipping and other expenses; fixed amounts and rate-based discount/commission options are available. Blank fields preserve existing values where applicable. Preview the differences, correct errors and confirm only the intended **local** records. Negative contribution needs explicit approval to save a loss-making local plan.

Example for GUIDE-001 (TRY; fictional rates):

| Item | Amount |
|---|---:|
| Selling price | 200.00 |
| Discount, 10% of sale price | −20.00 |
| Commission, 15% of discounted price (180.00) | −27.00 |
| Shipping | −25.00 |
| Other expense | −5.00 |
| Unit cost | −100.00 |
| **Estimated contribution per unit** | **23.00** |

Contribution = sale price − discount − commission − shipping − other expenses − cost. This is an indicative model, not net accounting profit. Rates, taxes and additional expenses must be checked separately. No marketplace's real commission tariff is promised.

### Export a draft upload file

1. Open **Channels and templates → Upload template export** and select the target profile.
2. Choose CSV, TSV, XLSX or JSON. Optionally upload a compatible XLSX template, choose the sheet and header/data rows; its original is preserved.
3. Confirm the target column mapping (JSON configuration). Select the required SKUs. An empty SKU selection means all products, so check the scope.
4. Download the draft upload file and, if needed, the **Images + SKU manifest ZIP**. An optional HTTPS image URL prefix is only written into the manifest/records; the application does not visit it or host the images.
5. Review the result against the seller's current official requirements before deciding whether to upload it yourself outside Esnafci.

Macro-enabled, formula-bearing, externally linked or embedded-object/pivot/drawing XLSX templates are rejected. A generated file is only a draft, not proof of acceptance by a marketplace. The app makes no store write calls.

## 6. Orders, stock and finance

### Orders and automation are simulations

In **Orders**, create a new test session to take a separate copy of your catalog stock. Select a channel, fictional order ID, SKU and quantity. Process the test order, inspect stock and history, retry the same ID/content to check duplicate protection, then cancel to return the test quantity. Stock shortage is rejected. Neither the real store stock nor the main catalog stock is changed by this test session.

In **Demo Lab → Stock & price**, create an example session or a separate local catalog snapshot. Configure reserve, commission assumptions, minimum contribution, optional target price and maximum price change. Choose stock or stock + price, preview and inspect blockers; only a fresh valid plan can be applied to the test dataset.

In **Demo Lab → Bulk listing**, run the built-in fictional workflow (two products × six channels) or create a test session. Configure mappings, review a draft, approve the simulation queue and try failure/retry/cancellation. There is no automatic marketplace listing, repricing, inventory push or continuous synchronization.

### Finance and settlement comparison

Open **Finance**. Use the example records to learn the screen, or select local imported records and download the provided templates.

- Orders: channel, order/line IDs, dates, SKU, quantity, currency, gross sale, seller discount and optional historical unit cost.
- Transactions: channel, event ID/date, currency, type, signed amount, and optional order/payout IDs. Use the supported transaction types in the template.
- Payouts: channel, payout ID, payment date, currency and amount.

Use separate files or the mapping wizard. Check channel and currency, matching IDs, refunds, commissions, shipping, missing historical cost and unmatched payments. Compare recorded payout with recorded net movements. For example, a recorded net movement of 180 TRY and a recorded payment of 177 TRY leaves a difference of −3 TRY. Investigate the original statements instead of assuming fraud or a missing payment. Currency totals remain separate; cross-currency accounting, bank reconciliation confirmation, taxes, invoices and real accounting profit are outside this tool's scope.

A finance import, order simulation and automation session are distinct datasets. They do not automatically modify one another or create real orders.

## 7. Marketplace connections: what is actually available?

| Compatibility target | Offline-verified mechanism | Live status |
|---|---|---|
| Trendyol | Synthetic product/order read adapter | Unverified |
| Hepsiburada | Synthetic MPOP/OMS read adapter | Unverified |
| Amazon Türkiye | Synthetic SP-API read adapter | Unverified |
| ÇiçekSepeti | Synthetic product/order read adapter | Unverified |
| Pazarama | Synthetic local file bridge | No verified live integration |
| GetirÇarşı | Synthetic local file bridge | No verified live integration |

These twelve product/order target checks use fictional records, not real seller accounts or real endpoints. In **Demo Lab → Channel data center** select example, imported local file or an explicitly obtained API-read snapshot. Load fixtures or import the normalized JSON template, examine source identifiers, manually approve SKU matches and compare snapshot values with your local catalog. Suggestions never bind automatically. A partial snapshot is not the full store inventory and does not automatically overwrite your catalog or finance records.

Four connection methods are described by the local registry: file transfer, API credentials, official OAuth and user-controlled browser assistant. File workflows are local. The other methods identify prepared or experimental infrastructure, not proof of login/connection. No live browser automation, credential collection service or automatic store writes is enabled. Live read experiments require separately acquired permission/credentials and deliberate advanced CLI execution; see [technical history](HISTORY-tr.md) and [privacy](../PRIVACY.md). Do not assume real production readiness.

## 8. Data, safety, backup and updates

The browser shows a local workspace served on loopback (127.0.0.1, default port 8766). The application does not require an Esnafci account, cloud subscription or ordinary network access. Do not expose the server to the network, share the access code, or use it as multi-user authentication. The local code and welcome page are sensitive.

Installed normal mode uses one per-user data directory; the historical name is retained for compatibility:

| Platform | Default database |
|---|---|
| Windows | `%LOCALAPPDATA%/CommerceHub/commerce.sqlite3` |
| Linux | `~/.local/share/CommerceHub/commerce.sqlite3` or under absolute XDG_DATA_HOME |
| macOS candidate | `~/Library/Application Support/CommerceHub/commerce.sqlite3` |

Flatpak has a separate sandboxed data location. A developer launch using app.py without --db uses a different source-tree data directory. Do not run two installed/portable copies against the same database at once.

- **Back up:** quit Esnafci, locate the actual data directory, copy the whole directory to a secure private backup location, and verify that the backup exists before updating. Do not share it; the database is not encrypted by Esnafci and can contain imported records and images.
- **Update:** quit, back up, obtain the correct version and check its SHA-256 against the release manifest. Replace the portable app files or install the appropriate package. Do not delete the personal data directory. Check the records after starting. Migration to the installed directory is explicit and refuses to overwrite an existing target; see [migration instructions](README-tr.md#eski-verileri-taşımak-isteğe-bağlı).
- **Delete personal data:** uninstalling is not data deletion. Only if you intentionally want to remove the records, after quitting and considering your backups, delete the actual personal data directory yourself. Never delete it to troubleshoot a launch.
- **Privacy:** never paste API keys, tokens, access codes, customer identifiers or personal paths into issues. Original uploads and imported finance/catalog records may persist; the API-read history is limited to 20 snapshots per channel and resource. See [Privacy](../PRIVACY.md), [Security](../SECURITY.md), and [Terms](../TERMS.md).

## 9. Browser extension — an independent calculator

Extract the correct extension ZIP. In the browser's extensions manager use developer-mode **Load unpacked** for Chromium (Chrome/Brave/Edge) or Opera. In Firefox open `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on** → select the extracted `manifest.json`. Firefox temporary installation ends when the browser closes. Follow the [detailed installation guide](EXTENSION-STORE.md). These are unsigned development candidates, not store-approved downloads. Real Chromium and Firefox tests passed in the tested scope; Brave, Edge and Opera require their own runtime validation.

Open **Pricing** from the extension icon. Enter sale price, cost, discount %, commission %, shipping and other expenses; select Calculate. Target contribution gives an indicative required price with the entered assumptions. **Bulk** accepts up to 1,000 rows pasted from a spreadsheet in seven-column order (SKU, price, cost, discount %, commission %, shipping, other). Calculate and download the TSV output. Check values before use. The extension is separate from the desktop, does not access shopping sites or share its calculations with the desktop, and only retains language/theme preferences. The optional desktop link opens the default local port.

## 10. Troubleshooting and feedback

| Problem | What to do |
|---|---|
| I downloaded .py / .json source files | Go to Releases, use the platform asset, not the automatic source archive. Use `Esnafci-Windows-portable.zip` from the [Windows x64 portable preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview); the source ZIP does not contain an EXE. |
| Browser did not open or local address does not respond | Check whether another Esnafci instance is already running; close it safely. Start once again, using the supplied welcome page. Check whether the browser is using the correct port. Do not expose the service to the internet. |
| Access code rejected | Copy the code from the current run's private welcome page; prior codes are invalid. Do not share the page. After repeated failed attempts wait at least 60 seconds before retrying. |
| XLSX rejected or import error | Select the correct format, check required fields and row preview, use plain values or CSV. Do not bypass parser safeguards. |
| My actual marketplace stock/price did not change | Expected: local records, draft files and simulations do not send marketplace updates. |
| I closed the browser but the process is running | Reopen the local page and use Quit Esnafci; a terminal test run can be stopped with Ctrl+C in its existing terminal. |
| Records are missing after reinstall | Check normal versus demo, your OS account and actual data path; do not overwrite databases or delete the old copy. |

For more guidance, open **Help** inside Esnafci. If a screen differs from the guide, report the version, OS, package and steps with made-up data. Never include secrets or private records. Suggestions, accessibility problems and missing seller workflows are welcome at [GitHub Issues](https://github.com/TrickyBogard/esnafci/issues). For security vulnerabilities follow [Security](../SECURITY.md), not a public issue.

Esnafci is an independent, community-oriented project. Real seller feedback is essential because the maintainer has not used it to operate a live shop. We want to make it better without implying production readiness or marketplace endorsement.
