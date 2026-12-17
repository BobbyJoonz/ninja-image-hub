# Mission Control و Studio Pro — راهنمای UX (فاز ۱ و ۲)

این سند قابلیت‌های رابط کاربری اضافه‌شده در برنچ `feat/ux-mission-control-studio` را شرح می‌دهد:
چه چیزی اضافه شد، چطور کار می‌کند، چه APIهایی پشت آن است و چه محدودیت‌هایی دارد.

> جهت طراحی و تصمیم‌های بصری در [UX_DIRECTION_FA.md](UX_DIRECTION_FA.md) است. قابلیت‌های
> سخت‌سازی (هویت، صف، Quality Loop، نشست) در [HARDENING_PHASES_FA.md](HARDENING_PHASES_FA.md)
> و [OPERATIONS_FA.md](OPERATIONS_FA.md) مستند شده‌اند.

---

## فاز ۱ — Mission Control (اتاق فرمان زنده)

### ۱. به‌روزرسانی زنده بدون رفرش (SSE)

- `GET /api/events` (نیازمند نشست ادمین) یک جریان `text/event-stream` است که فقط یک **هش
  کوتاه** (`{"rev": "<16 hex>"}`) می‌فرستد؛ هیچ پرامپت، نام حساب، مسیر یا رمزی داخل آن نیست.
- هر ~۱.۵ ثانیه هش تغییر وضعیت (شمارش وضعیت Jobها، ۳ Job آخر، وضعیت dispatch/هویت/پلن
  حساب‌ها، تنظیمات dispatch و تعداد Jobهای فعال) دوباره محاسبه می‌شود؛ فقط وقتی عوض شود
  رویداد `revision` می‌رود.
- مرورگر با `EventSource` گوش می‌دهد؛ با هر تغییر، `refreshData()` را با debounce ۱۶۰ms
  صدا می‌زند. اگر SSE قطع یا غیرفعال باشد (یا مرورگر `EventSource` نداشته باشد)، نشانگر
  بالا **POLLING** می‌شود و همان polling هر ۷.۵ ثانیه ادامه دارد. قطع کامل → **OFFLINE**.
- نشانگر `#liveBadge` در نوار بالا: `LIVE` (سبز تپنده)، `POLLING` (کهربایی)، `OFFLINE`.
- پس از بازگشت تب (`visibilitychange`) داده‌ها تازه و اتصال دوباره برقرار می‌شود.

### ۲. دلیل صف (Queue reason) — «چرا این Job صف است؟»

سرور برای هر Job در وضعیت `queued` دو فیلد می‌دهد: `queue_reason` (کد) و `queue_message`
(جملهٔ خوانا). غیر از `queued` هر دو `null` هستند. ترتیب اولویت دقیقاً همان چیزی است که
dispatcher بررسی می‌کند:

| اولویت | کد | معنی | اقدام پیشنهادی |
|---|---|---|---|
| ۱ | `account_paused` | `dispatch_enabled=0` برای این حساب | Resume dispatch از کارت حساب |
| ۲ | `identity_blocked` | `identity_state` برابر `mismatch` یا `workspace_changed` | Review / Verify حساب |
| ۳ | `cooldown` | `cooldown_until` در آینده (بعد از 429) | صبر تا پایان cooldown |
| ۴ | `worker_stopped` | worker با توقف دستی اپراتور متوقف است | Start worker |
| ۵ | `dispatch_paused` | Pause سراسری صف | Resume dispatch |
| ۶ | `disk_low` | فضای دیسک زیر `min_free_disk_mb` | آزادکردن فضا / Operations |
| ۷ | `waking_worker` | worker هنوز بالا نیامده (on-demand) | صبر؛ خودکار بیدار می‌شود |
| ۸ | `account_busy` | سقف parallel این حساب پر است | صبر تا تکمیل یک Job |
| ۹ | `queue_busy` | همهٔ اسلات‌های `global_max_inflight` پر هستند | صبر |
| ۱۰ | `waiting` | در انتظار tick بعدی dispatcher | — |

نمایش: زیر ستون STATUS در جدول Jobs (چیپ با `data-reason`)، در کشوی Job، در «Queue — waiting
& why» در Overview با دکمه‌های اقدام، در ریل زندهٔ صف و در هشدارهای بالای صفحه.

### ۳. مرکز هشدار (Alert rail)

در Overview (`#missionAlerts`) و Accounts (`#accountsAlerts`) هشدارهای مشتق‌شده از
`/api/health` + حساب‌ها + Jobها نمایش داده می‌شوند؛ هر هشدار دکمهٔ اقدام دارد:

| هشدار | منبع | اقدام‌ها |
|---|---|---|
| Disk below the safety floor | `health.disk_low`, `disk_free_mb` | Open Operations |
| Dispatch is paused | `health.dispatch_paused` | Resume dispatch / Operations |
| Account(s) blocked by identity | `identity_state` یا `health.accounts_identity_blocked` | Review accounts / Verify |
| N queued jobs blocked | `queued_stuck` و گروه‌های مسدود | Open Jobs / اقدام گروه اول |
| Login blocker روی حساب | `session_blocker` | Open Login / Verify identity |
| N unknown jobs need a verdict | `health.unresolved_unknown` | Open Problems (فیلتر Problems در Jobs) |
| Oldest queued job waited ≥ 5m | `health.oldest_queued_age_sec` | Open Jobs |
| Plan(s) expire within 3 days | `health.accounts_plan_expiring` | Open Accounts |

هشدارها با `role="alert"` برای موارد `bad` و `role="status"` برای بقیه اعلام می‌شوند.

### ۴. ردیف زندهٔ صف (امضای محصول) و فعالیت اخیر

- **Queue rail** (`#queueRail`): هر Job صف‌شده یک تراشهٔ `#<6 کاراکتر>` با رنگ دلیل است؛ کلیک
  روی آن کشوی همان Job را باز می‌کند. تعداد کل، تعداد مسدود و اسلات‌های فعال کنار آن است.
- **Queue — waiting & why** (`#queueExplainer`): گروه‌بندی بر اساس دلیل، نمونهٔ پرامپت‌ها و
  دکمه‌های اقدام group-level.
- **Recent activity** (`#activityFeed`): ۶ Job آخر با نقطهٔ وضعیت، حساب، تعداد تصویر و زمان
  نسبی؛ کلیک → کشوی Job. اگر داده‌ای نباشد، دکمهٔ Open Image Studio.

### ۵. کشوی جزئیات Job (Job drawer)

کلیک روی هر ردیف جدول Jobs (یا دکمهٔ Details، یا تراشهٔ ریل صف، یا آیتم پالت) یک کشوی
کناری (`<dialog id="jobDrawer">`) باز می‌کند که با `GET /api/jobs/{id}` پر می‌شود و با
رویدادهای `ninja:data` زنده به‌روز می‌ماند:

- **پرامپت** کامل با `dir="auto"` (مناسب فارسی/عربی)، دکمه‌های Copy و «Edit in Studio».
- **خطا**ی کامل (بدون کوتاه‌شدن) و در صورت وجود، **نتیجهٔ اپراتور** (resolve + note).
- **تصاویر**: پیش‌نمایش، بازکردن در لایت‌باکس، دانلود اصل، «Use as reference».
- **Before / after Quality Loop**: اگر `quality_meta.refined` باشد و نسخهٔ اصلی هنوز روی
  worker موجود باشد، اسلایدر مقایسه با کلیدهای جهت‌نما؛ منبع تصویر اصلی از
  `GET /api/jobs/{id}/original/0` می‌آید (نه لینک مستقیم به پورت gateway).
- **Quality Loop**: نمرهٔ کل و زیرنمره‌ها (text/numbers/spelling/layout)، رأی، ایرادها،
  تاریخچهٔ تلاش‌ها و یادداشت خطا.
- **جزئیات**: حساب، ID، زمان‌های ساخت/شروع/پایان (نسبی + مطلق)، نسبت تصویر، کیفیت، تعداد
  دورهای Quality، Overlay، مستقل، تعداد مراجع.
- **اقدامات**: Copy prompt، Open in Studio، Queue as new job، Resolve unknown (فقط unknown
  حل‌نشده)، Cancel queued / Delete (فقط غیر running).

`Esc`، کلیک روی حاشیه یا دکمهٔ Close کشو را می‌بندد. هنگام حذف Job، کشو خودش بسته می‌شود.

### ۶. Command Palette

- `Ctrl+K` / `⌘K` (یا `?` وقتی در فیلد تایپ نمی‌کنی) پالت را باز/بسته می‌کند؛ دکمهٔ
  «Search or jump» در نوار بالا هم همین کار را می‌کند.
- آیتم‌ها: ۸ نما، Actions (Refresh، Pause/Resume dispatch، Show problem jobs، Save current
  prompt as preset)، Presets، حساب‌های فعال (بازکردن جزئیات)، ۱۰ Job آخر.
- جستجو case-insensitive روی چند کلمه؛ `↑/↓` حرکت، `Enter` اجرا، `Esc` بستن؛
  `role="listbox"/"option"` و `aria-activedescendant` برای screen reader.

### ۷. مدیریت حساب‌ها — یکپارچگی

- کارت حساب `is-blocked` و چیپ قرمز دلیل مسدودبودن را دارد؛ «Dispatch» وضعیت واقعی را
  می‌گوید (`blocked` / paused / dispatching) و تعداد Jobهای صف‌شده را نشان می‌دهد.
- هویت: ایمیل تشخیص‌داده‌شده/موردانتظار و برای `mismatch`/`workspace_changed` توضیح راهنما
  در دیالوگ Details؛ دکمهٔ «This is the right account» تا وقتی هویتی تشخیص داده نشده باشد
  غیرفعال است.
- **Cancel queued**: از منوی «⋯» کارت حساب یا دکمهٔ اقدام گروه صف؛ فقط Jobهای `queued`
  آن حساب لغو می‌شوند (running دست‌نخورده)، آپلودهای مرجع آزاد می‌شوند و audit ثبت می‌شود.
  `POST /api/accounts/{id}/cancel-queued` → `{"ok": true, "canceled": n}`.
- فرم افزودن/ویرایش: خطاهای ۴۲۲ به‌صورت جملهٔ خوانا (`field: message`) والبته فیلد مربوطه
  `aria-invalid` می‌شود؛ ۴۰۹ (نام/ایمیل تکراری) به‌صورت متن داخل دیالوگ و فوکوس روی فیلد
  مرتبط نمایش داده می‌شود؛ دکمهٔ Submit هنگام ارسال غیرفعال است.

### ۸. Toast و خطاها

- خطاها (`toast(message, true)`) تا زمان بستن توسط کاربر باقی می‌مانند و `role="alert"`
  دارند؛ پیام‌های موفقیت خودکار (۴.۵ ثانیه) بسته می‌شوند. حداکثر ۵ اعلان هم‌زمان.
- `formatApiDetail` آرایهٔ ۴۲۲ FastAPI را به «فیلد: پیام» تبدیل می‌کند و `error.fields`
  برای نشانه‌گذاری فرم در دسترس است.
- `refreshData` دیگر با شکست یک endpoint کل رفرش را از دست نمی‌دهد؛ بخش‌های سالم به‌روز
  می‌شوند و شکست‌ها (در صورت درخواست) به‌صورت toast خطا گزارش می‌شوند.

---

## فاز ۲ — Studio Pro (تولید حرفه‌ای)

### ۱. کتابخانهٔ پرامپت (Presets)

- در Image Studio نوار «Prompt library» (`#presetBar`) بالای فرم: چیپ‌های پریست (کلیک =
  اعمال؛ × = حذف) و دکمهٔ «Save current as preset».
- هر پریست **پرامپت + همهٔ تنظیمات** را ذخیره می‌کند: `aspect_ratio`,
  `quality_preference`, `n`, `quality_rounds`, `text_overlay`, `independent_images`.
- دیالوگ ذخیره (`#presetDialog`) نام می‌خواهد؛ خطای نام تکراری/اعتبارسنجی داخل دیالوگ
  نمایش داده می‌شود و دیالوگ باز می‌ماند. سقف ۱۰۰ پریست.
- API:
  - `GET /api/presets` → `{"presets": [...], "max": 100}` (مرتب بر اساس جدیدترین تغییر)
  - `POST /api/presets` (CSRF، ۲۰۱) → پریست ساخته‌شده
  - `PUT /api/presets/{id}` (CSRF) → جایگزینی کامل
  - `DELETE /api/presets/{id}` (CSRF) → `{"ok": true, "preset_id": "..."}`
  - نام‌ها case-insensitive یکتا هستند؛ ترکیب‌های نامعتبر (مثل `independent_images` با
    `n>4` یا با `n>1` و `quality_rounds>0`) همان‌جا ۴۲۲ می‌گیرند.
- audit: `preset.save` / `preset.delete` فقط `preset_id` و `name` را ثبت می‌کنند (نه متن
  پرامپت).
- Backend: جدول `prompt_presets` در `hub/database.py` (ساخته‌شده با `meta.create_all`)،
  منطق در `hub/presets.py`، ثبت در `hub/factory.py`.

### ۲. مربی پرامپت (Prompt coach)

زیر فیلد پرامپت (`#promptCoach`) با هر تغییر زنده به‌روز می‌شود (منطق خالص در
`frontend/modules/prompt_lint.js`):

- پرامپت کوتاه (< ۲۴ کاراکتر) → هشدار محتوا.
- **Guaranteed text روشن ولی رشتهٔ دقیقی پیدا نشد** → هشدار: رشته‌ها را در «…» یا "…" یا
  `Label: value` قرار بده.
- Guaranteed text با رشته‌های پیدا‌شده → تأیید سبز با نمایش رشته‌هایی که تایپ می‌شوند.
- پرامپت شامل درخواست متن/عدد/عنوان ولی Overlay و Quality Loop خاموش → پیشنهاد فعال‌کردن.
- ترکیب نامعتبر `independent_images` با `n>4` یا با `quality_rounds>0` → خطای قرمز قبل از
  ارسال.
- سقف `max_batch_images` سایت هم چک می‌شود.
- استخراج رشته‌ها با همان قواعد سرور (`hub/text_overlay.py`) هم‌خوان است.

### ۳. گزینهٔ Independent multi-image turn

- چک‌باکس `#independentImages` در بخش «Images per request» با توضیح صریح: یک نوبت
  ChatGPT چند فایل مستقل برمی‌گرداند (حداکثر ۴)، با Quality Loop سازگار نیست.
- مقدار به‌صورت `independent_images` در `POST /api/generate` ارسال می‌شود و در پریست‌ها
  ذخیره می‌شود.

### ۴. پنل نتیجهٔ غنی (Latest result)

`renderLatest` در `frontend/modules/latest_view.js` حالا برای Jobهای تمام‌شده:

- شبکهٔ نتیجه (`result-grid`) با دکمهٔ بازکردن لایت‌باکس، دانلود اصل، و «Use as reference».
- پیام خطای کامل Job در صورت وجود (مثلاً `partial`).
- کارت Quality Loop: نمره، رأی، برچسب repaired/attempts، ایرادها و یادداشت خطا؛ اگر
  Quality درخواست شده ولی اجرا نشده باشد، `Quality verdict: skipped` با توضیح.
- **Before / after compare** وقتی `quality_meta.refined` باشد.
- نوار اقدامات: Copy prompt، Edit in Studio، Queue as new job، Details.
- برای Jobهای `queued`/`running`: کارت دلیل صف/در حال تولید با پیام زنده.
- رفتار قبلی (عدم بازنویسی DOM وقتی داده عوض نشده؛ پیام «No active generation» برای
  خالی بودن) حفظ شده تا هم تست‌های قبلی و هم کارایی حفظ شوند.

### ۵. مقایسهٔ قبل/بعد (Quality Loop)

- فقط وقتی نمایش داده می‌شود که `quality_meta.refined === true`، `original_urls` غیرخالی
  و تصویر خروجی موجود باشد.
- تصویر «قبل» از `GET /api/jobs/{id}/original/0` می‌آید: سرور URL ذخیره‌شده در
  `quality_meta` را اعتبارسنجی می‌کند (فقط `http`, `127.0.0.1/localhost`، همان پورت حساب،
  مسیر `/images/<uuid>.<ext>`) و فایل را فقط از
  `data/accounts/<account>/gateway/public/images/` و داخل همان پوشه سرو می‌کند؛ هر چیز
  دیگر `404`. (**هیچ درخواست شبکه‌ای به URL نمی‌زند.**)
- اسلایدر با ماوس/لمس/کیبورد (`ArrowLeft/Right/Up/Down`, `Home/End`)، نمایش `Before` و
  `After`؛ اگر تصویر اصلی دیگر روی worker نباشد، پیام جایگزین نشان داده می‌شود.
- کامپوننت در `frontend/modules/compare.js` است و در کشوی Job، پنل Latest و هر جای دیگر
  قابل استفاده است.

### ۶. «Use as reference» و «Queue as new job»

- **Use as reference** (در نتیجهٔ Latest، کشوی Job، و گالری): تصویر را از
  `/api/images/{job}/{position}` (همان‌مبدأ، با کوکی) می‌گیرد، به `File` تبدیل می‌کند و به
  فهرست تصاویر مرجع استودیو اضافه می‌کند (پیش‌نمایش ۹۶px، همان مسیر آپلود امن). سپس به
  Image Studio می‌رود؛ آپلود واقعی هنگام ارسال Job بعدی انجام می‌شود.
- **Queue as new job** (کشو، Latest): `POST /api/jobs/{id}/regenerate` با کلید idempotency
  تازه. سرور Job جدیدی در صف می‌سازد که همهٔ تنظیمات Job مبدأ را کپی می‌کند
  (`prompt`, `aspect_ratio`, `quality_preference`, `n`, `quality_rounds`, `text_overlay`,
  `independent_images`, و در صورت وجود `reference_upload_id`).
  - Job مبدأ دست نمی‌خورد؛ این **هرگز retry خودکار نیست**، یک Job جدید صریح است.
  - اگر حساب مبدأ حذف/آرشیو شده باشد → `409`.
  - اگر تصاویر مرجع Job مبدأ منقضی/پاک شده باشند → `409` با پیام «Reference images from
    the original job expired; re-attach them in Studio.» (کاربر باید دوباره ضمیمه کند).
  - audit `job.regenerate` با `source_job_id` و `new_job_id`.
- دکمه‌ها هنگام کار غیرفعال می‌شوند تا دوبار کلیک Job تکراری نسازد.

### ۷. لایت‌باکس گالری و نتیجه

- `frontend/modules/lightbox.js` + `<dialog id="lightbox">`: تمام‌صفحه، زوم با دکمه‌های
  `+/−/Reset`، چرخ ماوس، دابل‌کلیک (۱× ↔ ۲×)، پن با درگ وقتی بزرگ‌نمایی > ۱، نمایش درصد زوم،
  دکمهٔ دانلود، کپشن ابعاد/فرمت/حجم، بستن با `Esc`/دکمه/کلیک روی حاشیه.
- دسترسی: `aria-label` روی دیالوگ و دکمه‌ها؛ `focus-visible` واضح؛ احترام به
  `prefers-reduced-motion`.
- گالری: هر آیتم لایت‌باکس + دانلود اصل + ZIP Job + «Use as reference» + «Open job» دارد.
- لود تنبل تصاویر (`loading="lazy"`، ابعاد مشخص) حفظ شده.

---

## دسترس‌پذیری، موبایل و بصری

- **توکن‌ها/فونت**: `frontend/fonts/fonts.css` فونت‌های DM Sans و Space Grotesk را
  **محلی** (`/static/fonts/*.woff2`, مجوز SIL OFL همراه فایل‌ها) سرو می‌کند و
  Vazirmatn از قبل موجود برای متن فارسی در استک فونت است. هیچ @import گوگل‌فونت یا CDN
  در CSS/JS باقی نمانده (تست می‌شود).
- **موبایل ≤ ۸۰۰px**: نوار کناری به نوار ناوبری پایین ثابت تبدیل می‌شود، محتوا padding
  پایین می‌گیرد، جدول Jobs به کارت‌های `data-label` تبدیل می‌شود، کشوی Job تمام‌عرض
  می‌شود، و دکمهٔ پالت فشرده می‌شود. بررسی واقعی در ۳۹۰×۸۴۴: هیچ view سرریز افقی ندارد.
- **حرکت**: فقط `transform/opacity`، مدت ۱۶۰–۲۴۰ms، `prefers-reduced-motion: reduce`
  همهٔ انیمیشن‌ها/اسکرول نرم را غیرفعال می‌کند.
- **فوکوس**: `:focus-visible` سراسری؛ دیالوگ‌ها native `<dialog>` با مدیریت فوکوس؛ ردیف‌های
  Jobs با `tabindex="0"` و Enter/Space باز می‌شوند.
- **آیکون‌ها**: فقط از sprite موجود Lucide؛ هیچ آیکون تازه‌ای اضافه نشد (build_icons --check
  پاس). `command.css` فقط چیدمان/رنگ/حرکت و کلاس‌های جدید را اضافه می‌کند.

## تست‌ها و شواهد

| لایه | پوشش |
|---|---|
| `tests/test_ux_backend.py` (پایتون، ۱۴ تست) | دلایل صف و اولویت، cancel-queued و race/audit، CRUD پریست + ۴۰۹/۴۲۲/سقف، regenerate + ۴۰۹/۴۰۴/idempotency، پروکسی تصویر اصلی + رد URL/مسیر/سیم‌لینک، شمارنده‌های health، revision و SSE |
| `tests/frontend.test.mjs` (Node، ۱۶ تست) | `command_model` (هویت، گروه‌های صف، هشدارها، پالت)، `prompt_lint`، `formatApiDetail`، زمان نسبی، `renderLatest`، رگرسیون importهای گم‌شدهٔ Operations/Analytics |
| `tests/browser_smoke.mjs` (Chrome واقعی، گسترش‌یافته) | ۸ نما، هشدار روی unknown seed، SSE زنده، `Ctrl+K` و فیلتر/Enter پالت، «Use as reference» از گالری، ذخیره/اعمال پریست، کشوی Job از ردیف، اسلایدر مقایسه (مقدار + کیبورد)، لایت‌باکس (زوم/ریست/بستن)، عدم سرریز در ۱۴۴۰ و ۳۹۰، ناوبری پایین موبایل، نبود id تکراری/دکمهٔ بی‌نام |
| `pytest -q` کامل + doctor + `build_icons --check` + `preview/build.py` | در گزارش نهایی برنچ ثبت شده |

## محدودیت‌های صادقانه

- **مقایسهٔ قبل/بعد** به ماندن فایل اصلی روی worker وابسته است؛ اگر worker/فایل پاک شده
  باشد فقط تصویر تحویلی نمایش داده می‌شود (پیام روشن). فایل‌های اصلی در
  `data/accounts/<id>/gateway/public/images/` توسط retention هاب مدیریت نمی‌شوند.
- **SSE** یک هش سبک است (polling ~۱.۵ثانیه‌ای سمت سرور)، نه رویداد لحظه‌ای هر Job؛ تأخیر
  قابل‌قبول ۰.۲–۲ ثانیه است. در چند worker/چند replica پشتیبانی نمی‌شود (مطابق معماری
  تک‌پروسه‌ای).
- **پریست‌ها** فقط با نام جدید ذخیره می‌شوند (به‌روزرسانی پریست از UI فعلاً نیست؛ API
  `PUT` دارد). حذف پریست تأیید مرورگر (`confirm`) دارد.
- **پالت** `?` را در فیلدهای متنی باز نمی‌کند و در دیالوگ باز، `?` کاری نمی‌کند.
- **مربی پرامپت** قاعده‌محور است (نه مدل زبانی)؛ پیشنهادها راهنما هستند نه تضمین.
- **Use as reference** تصویر را دوباره آپلود می‌کند (هزینهٔ آپلود/حجم)؛ رفرنس‌های Job اصلی
  به‌صورت خودکار بازیابی نمی‌شوند.
- **بازتولید** عمداً Job جدید است و سهمیه مصرف می‌کند؛ برای `unknown` همچنان باید ابتدا
  resolve شود (دکمهٔ Resolve) و هیچ retry خودکاری وجود ندارد.
- تست‌های Node/مرورگر از mock/fake gateway و دادهٔ seed استفاده می‌کنند و ادعای رفتار
  واقعی ChatGPT نیستند. بررسی چشمی اسکرین‌شات در این محیط انجام نشد (مدل متن‌محور)؛
  به‌جای آن تست‌های DOM/چیدمان/دسترس‌پذیری خودکار اجرا شدند.
