# Mission Control، Studio Pro، Craft و Night Darkroom — راهنمای UX (فاز ۱ تا ۵)

این سند قابلیت‌های رابط کاربری اضافه‌شده در فازهای ۱ (Mission Control)، ۲ (Studio Pro) و
۳ (Craft: طراحی، دسترس‌پذیری، آنبوردینگ، ترجیحات) را شرح می‌دهد: چه چیزی اضافه شد، چطور
کار می‌کند، چه APIهایی پشت آن است و چه محدودیت‌هایی دارد.

> جهت طراحی و تصمیم‌های بصری در [UX_DIRECTION_FA.md](UX_DIRECTION_FA.md) است. قابلیت‌های
> سخت‌سازی (هویت، صف، Quality Loop، نشست) در [HARDENING_PHASES_FA.md](HARDENING_PHASES_FA.md)
> و [OPERATIONS_FA.md](OPERATIONS_FA.md) مستند شده‌اند. تصاویر همهٔ نماها و حالت‌ها در
> [UX_GALLERY_FA.md](UX_GALLERY_FA.md) است.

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

- **توکن‌ها/فونت**: `frontend/fonts/fonts.css` فونت‌های **Big Shoulders Display** (نمایشی،
  مچاله/سینمایی)، **Public Sans** (UI و بدنهٔ متراکم) و **IBM Plex Mono** (شناسه/زمان/کد صف)
  را **محلی** (`/static/fonts/*.woff2`, مجوز SIL OFL همراه فایل‌ها) سرو می‌کند و
  Vazirmatn برای متن فارسی در همهٔ استک‌ها fallback است. هیچ @import گوگل‌فونت یا CDN
  در CSS/JS باقی نمانده (تست می‌شود).
- **موبایل ≤ ۸۰۰px**: نوار کناری به نوار ناوبری پایین ثابت تبدیل می‌شود، محتوا padding
  پایین می‌گیرد، جدول Jobs به کارت‌های `data-label` تبدیل می‌شود، کشوی Job تمام‌عرض
  می‌شود، و دکمهٔ پالت فشرده می‌شود. بررسی واقعی در ۳۹۰×۸۴۴: هیچ view سرریز افقی ندارد.
- **حرکت**: فقط `transform/opacity`، مدت ۱۶۰–۲۴۰ms، `prefers-reduced-motion: reduce`
  همهٔ انیمیشن‌ها/اسکرول نرم را غیرفعال می‌کند.
- **فوکوس**: `:focus-visible` سراسری؛ دیالوگ‌ها native `<dialog>` با مدیریت فوکوس؛ ردیف‌های
  Jobs با `tabindex="0"` و Enter/Space باز می‌شوند.
- **آیکون‌ها**: فقط از sprite موجود Lucide؛ هیچ آیکون تازه‌ای اضافه نشد (build_icons --check
  پاس). `command.css` چیدمان/رنگ/حرکت فاز ۱–۲، `craft.css` توکن‌ها/ترجیحات/آنبوردینگ و
`darkroom.css` جهت بصری Night Darkroom را اضافه می‌کند (به‌ترتیب بارگذاری می‌شوند).

---

## فاز ۳ — Craft (طراحی، دسترس‌پذیری، آنبوردینگ، ترجیحات)

### ۱. سیستم طراحی و لایهٔ `craft.css`

- فایل جدید `frontend/styles/craft.css` (بارگذاری پس از `command.css`) اسکیل‌های spacing/type/
  duration/z-index را به‌صورت توکن تعریف می‌کند و چهار حالت سراسری را روی `<html data-*>` پیاده
  می‌کند:
  - **کنتراست بالا** (`data-contrast="high"`): توکن‌های روشن‌تر برای متن ثانویه/خطوط، حذف
    کامل blur/translucency، پس‌زمینهٔ مات برای topbar/hero، ضخیم‌ترشدن حلقهٔ فوکوس. اگر سیستم‌عامل
    `prefers-contrast: more` را بخواهد و کاربر «Standard» را انتخاب نکرده باشد، همان توکن‌ها
    خودکار اعمال می‌شوند.
  - **فشردگی** (`data-density="compact"`): padding پنل‌ها/کارت‌ها/جدول‌ها/مراحل آنبوردینگ و
    فاصلهٔ hero کم می‌شود تا ردیف‌های بیشتری روی صفحه جا شوند؛ در موبایل حداقل ارتفاع لمس‌ها
    کوچک نمی‌شود.
  - **کاهش حرکت** (`data-motion="reduce"`): همهٔ انیمیشن‌ها/ترنزیشن‌ها/View Transitions/
    اسکرول نرم خاموش می‌شوند؛ علاوه بر `prefers-reduced-motion` سیستم‌عامل.
  - **زبان اعداد/تاریخ** (`locale`): بخش ۲.
- `prefers-reduced-motion: reduce` همچنان در CSS و JS رعایت می‌شود؛ `::view-transition-old/new`
  فقط وقتی حرکت مجاز است اجرا می‌شوند.
- polish: `:focus-visible` روی همهٔ کنترل‌های درون‌خطی، `content` بدون پنهان‌سازی پیش‌فرض،
  اسکرول‌بار نازک، انیمیشن شمارنده‌ها، افکت‌های hover ملایم روی کارت‌ها، skeleton shimmer.
- **View Transitions:** جابه‌جایی نماها در `controller.js` داخل `document.startViewTransition`
  انجام می‌شود (با fallback فوری برای مرورگرهای قدیمی/حرکت کاهش‌یافته و یک safety-net در صورت
  supersede شدن ترنزیشن). عنوان صفحه (`document.title`) و ناحیهٔ `#a11yAnnouncer` هم به‌روز
  می‌شوند.

### ۲. اعداد و تاریخ فارسی (Intl)

- ماژول جدید `frontend/modules/locale.js`:
  - انتخاب زبان: انگلیسی (ارقام لاتین/تاریخ میلادی) یا فارسی (`fa-IR`، ارقام فارسی، تقویم
    جلالی). انتخاب در `localStorage` (`ninja.locale`) می‌ماند.
  - `formatNumber`/`formatCompact` (جداکننده و ارقام فارسی)، `formatDate`/`formatDateTime`
    (تقویم شمسی)، `relativeLabel` («همین حالا»، «۵ دقیقه پیش»، «۳ ساعت پیش»…).
- `dom.js` (`relativeTime`, `fmtWhen`, `compact`, `fmtSec`, `relativeMinutes`)، `views.js`
  (ستون CREATED/زمان‌ها، کارت‌ها، تنظیمات)، `accounts.js` (تاریخ پلن/cooldown)،
  `analytics_view.js` (بازهٔ نمودار/عنوان ستون‌ها/رخدادها) و `command.js` (فعالیت اخیر) از این
  توابع استفاده می‌کنند. تغییر زبان بدون رفرش اعمال و داده‌ها دوباره رندر می‌شوند.
- متن پرامپت‌ها و نام حساب‌ها همیشه `dir="auto"` دارند؛ جهت کل رابط LTR باقی می‌ماند.

### ۳. چک‌لیست راه‌اندازی (Onboarding)

- مدل خالص `frontend/modules/onboarding_model.js` شش گام را از وضعیت واقعی مشتق می‌کند:
  ۱) نصب بودن gateway runtime، ۲) وجود حساب فعال، ۳) اتصال حداقل یک نشست (`connected`)،
  ۴) اولین تصویر تکمیل‌شده (فقط وقتی `image_count>0` یا `images` دارد)، ۵) اختیاری: auto-login،
  ۶) اختیاری: وجود پریست. حساب آرشیوشده نادیده گرفته می‌شود.
- کارت `#onboardingCard` در Overview: نوار پیشرفت `role="progressbar"`، هر گام با وضعیت
  انجام/باقی‌مانده/اختیاری و دکمهٔ اقدام (`Add account`, `Open Login`, `Open Image Studio`,
  …)، دکمهٔ «Run the 8-step tour» و «Hide checklist».
- پنهان‌کردن در `localStorage` (`ninja.onboarding.dismissed`) ذخیره می‌شود؛ از Settings، Help یا
  پالت («Show setup checklist») قابل بازگردانی است. وقتی همهٔ گام‌های الزامی تمام شوند کارت
  «Setup complete» را نشان می‌دهد و همچنان قابل بستن است.

### ۴. تور راهنما (Guided tour)

- مدل خالص `frontend/modules/tour_model.js`: ۸ گام (کنترل‌روم، هشدارها، استودیو، مربی پرامپت،
  Quality Loop/متن تضمینی، Jobs/دلیل صف، Accounts/هویت، Command palette) با `view` و `target`.
- `onboarding.js`: تور را با `dialog.show()` (غیرمودال) باز می‌کند، نما را عوض می‌کند، هدف را
  با کلاس `.tour-target` (outline + سایهٔ تیرهٔ ۹۹۹۹px) هایلایت می‌کند و کارت را پایین صفحه
  نشان می‌دهد. کنترل‌ها: `Next/Back/Skip/Close`، کلیدهای `→/←` و `Esc`. فوکوس قبلی پس از بستن
  بازگردانده می‌شود و `#tourStepLabel` («Step 2 of 8») + نقطه‌های پیشرفت به‌روز می‌شوند.
- شروع از دکمهٔ کارت آنبوردینگ، Help، Settings یا پالت («Run quick tour»). اتمام تور در
  `ninja.tour.done` ثبت می‌شود (اجرای خودکار ندارد تا مزاحم نباشد).

### ۵. راهنما و میان‌برها

- دکمهٔ **Help** در نوار بالا (دسکتاپ) و در Settings/پالت: دیالوگ `#helpDialog` با چهار بخش
  (میان‌برها، جریان روزانه، گاردریل‌های ایمنی، مستندات) و دکمه‌های «Run the tour» و
  «Show setup checklist». محتوای آن با `version` واقعی `/api/health` به‌روز می‌شود.
- میان‌برها: `Ctrl/⌘+K` پالت، `?` پالت (وقتی در فیلد تایپ نمی‌کنید)، `Esc` بستن دیالوگ/کشو/تور،
  `Enter` روی ردیف Job، `←/→` در تور و مقایسه/لایت‌باکس.

### ۶. ترجیحات (Appearance & language)

- پنل `#prefTitle` در Settings با چهار کنترل ذخیره‌شونده در `localStorage`:
  `prefContrast` (`ninja.contrast`)، `prefDensity` (`ninja.density`)، `prefMotion`
  (`ninja.motion`)، `localeSelect` (`ninja.locale`). `preferences.js` مقادیر را نرمال‌سازی،
  اعمال (`<html data-*>`/`lang`) و persist می‌کند؛ مقادیر نامعتبر به پیش‌فرض برمی‌گردند.
- تغییر زبان، toast راهنما نشان می‌دهد و داده‌های نمایشی را دوباره رندر می‌کند.

### ۷. دسترس‌پذیری (Axe + قواعد ساختاری)

- **axe-core 4.10.3** (MPL-2.0) فقط برای تست در `tests/vendor/axe.min.js` قرار گرفته و هرگز از
  فرانت‌اند لود نمی‌شود؛ `tests/browser_smoke.mjs` آن را روی هر ۸ نما + دیالوگ Help + پالت +
  کشوی Job اجرا می‌کند و هر نقض **serious/critical** را fail می‌کند.
- اصلاحات حاصل از audit:
  - سلسله‌مراتب هدینگ‌ها: عنوان صفحات `h1` → عنوان بخش‌ها `h2` → عنوان‌های داخلی دیالوگ/کشو
    `h3` (به‌جای پرش h1→h3/h4). CSS سلکتورهای قبلی با `h2` هم‌راستا شد.
  - کنتراست: `--muted` از `#6e849f` به `#8ea6c2` (روی همهٔ سطوح ≥ ۶:۱) و در حالت کنتراست بالا
    ≥ ۱۱:۱.
  - جدول‌ها: سرستون ACTION برای Jobs، `tabindex="0" role="region" aria-label=…` روی نواحی
    اسکرول‌شو (جدول‌های Jobs/Account report) تا با کیبورد اسکرول شوند.
  - نمودار میله‌ای: حذف `aria-label` از divهای بدون role (عنوان `title` باقی است؛ خود نمودار
    `role="img"` دارد).
  - `<aside class="ops-side">` داخل `<main>` به `<div>` تبدیل شد (landmark تودرتو نباشد).
  - `aria-label` روی نشانگر «Done» با `role="img"`؛ `aria-live` برای اعلام تغییر نما.
- تست Node هم نسبت کنتراست توکن‌ها (WCAG AA) و پوشش قواعد motion/contrast/density/tour در
  `craft.css` را assert می‌کند.
- محدودهٔ audit: ۸ نما + Help + پالت + کشوی Job در ۱۴۴۰px؛ axe در حالت موبایل/دیالوگ‌های
  Accounts/Login/Add جداگانه اجرا نشده (بررسی موبایل با تست‌های چیدمان ۳۹۰px انجام می‌شود).

---

---

## بازطراحی بصری (Night Darkroom / Contact Sheet)

با درخواست «جذاب‌تر شدن همهٔ بخش‌ها» و با استفاده از اسکیل‌های web-designer و
superpowers (brainstorming → سه جهت روی صفحهٔ اول → انتخاب → ساخت → scan/matrix →
نقد صادقانه) جهت بصری کامل عوض شد. سند کامل: [design/DIRECTION.md](design/DIRECTION.md)
و نقد: [design/CRITIQUE.md](design/CRITIQUE.md)؛ سه کاوش در
[design/explore/](design/explore/).

**چه چیزی عوض شد:**

- **زمینه/پالت:** از سرمه‌ای سرد + لیمویی به **اتاق تاریک گرم** (`#0d0c0b`، سطح‌ها
  `#151311/#1c1815`) با یک لهجهٔ **safelight** (`#ff5d3d`) برای کنش اصلی/«نیاز به تو»؛
  وضعیت‌ها: sage (مثبت)، amber (توجه)، coral (بحرانی). همهٔ جفت‌ها در تست واحد AA اندازه‌گیری
  شده‌اند (متن اصلی ≥ ۷:۱).
- **تایپوگرافی:** Big Shoulders Display + Public Sans + IBM Plex Mono + Vazirmatn؛
  برچسب‌های ابرو/شماره‌دار مونو و هیروی بازاریابی حذف شدند؛ عنوان‌ها، ناوبری، سرستون جدول‌ها
  و تگ‌های وضعیت با صدای «لبهٔ فیلم»؛ بدنه ۱۳–۱۴px و کف متادیتا ۱۲px.
- **Overview بازنویسی شد:** بدون hero/KPI-card؛ خط آرام bench
  (`accounts · completed · active · jobs · waiting · need you`) → ops strip → هشدارها →
  **Recent frames / Contact sheet** از خروجی‌های واقعی (فریم اول بزرگ‌تر، شمارهٔ فریم، مهر
  `Q 8.3` یا `OK`، پرامپت، حساب، زمان) → **ریل صف** به‌شکل نوار فیلم با دلیل هر Job →
  آنبوردینگ/«Waiting — and why»/«Bench log» → Account health → اعلان‌ها.
- **امضای محصول — «developing onto the contact sheet»:** وقتی Job تازه‌ای تکمیل می‌شود،
  فریمش با اسلاید/اسکیل ملایم وارد شیت می‌شود و مهر کیفیت با spring روی آن مهر می‌خورد
  (`frame.is-new`، `@keyframes frame-develop` / `mark-stamp`). رندر اول و `prefers-reduced-motion`
  (یا `data-motion="reduce"`) کاملاً ساکن‌اند. در `tests/browser_smoke.mjs` با تزریق یک Job
  تکمیل‌شده و بررسی کلاس و animationName تست می‌شود.
- **Shell:** همان سایدبار/ناوبری کاربردی ولی بازطراحی‌شده (بنچ تیره، ناوبری Big Shoulders،
  نشانگر فعال safelight، هدر زمینهٔ ۵۴px، موبایل با ناوبری پایین ۶۲px و برچسب‌های ۱۱٫۵px).
- **همهٔ نماها:** Jobs (جدول hairline، سرستون‌های نمایشی، کارت‌های موبایل)، Accounts (کارت‌های
  تخت، هویت/پلن/صف)، Studio (پنل proof، پریست‌ها، مربی، کارت کیفیت، مقایسه)، Gallery
  (فریم‌های ۲px با کپشن)، Analytics (نوارهای solid safelight، بدون gradient)، Operations،
  Settings/ترجیحات، پالت/Help/تور/لایت‌باکس/کشوی Job/toast/auth همگی روی توکن‌های جدید.
- **حذف slop:** بدون gradient/glow/dot-grid/blur در لایهٔ darkroom (assert در تست)، بدون
  فونت‌های default-reach، بدون KPI-row/هیروی دوضربه‌ای؛ اسکرول‌بار/فوکوس/کاهش حرکت/کنتراست
  بالا حفظ شد.

**شواهد پذیرش:**

- `shoot.mjs --app --full` روی preview ساخته‌شده: **۰ FAIL** در ۳۹۰ و ۱۴۴۰ (warnها در
  CRITIQUE پاسخ داده شده‌اند).
- `matrix.mjs`: windows-125، windows-150، windows-hc، linux، mac، android، reflow-320،
  motion، l10n و l10n-phone همگی **۰ FAIL** (Firefox/Safari روی این ماشین نصب نیستند).
- `tests/browser_smoke.mjs`: ۸ نما، SSE، پالت، reference، پریست، کشوی Job، compare،
  lightbox، آنبوردینگ، Help، تور، ترجیحات، **contact sheet**، **امضای develop**، **axe ۰**،
  **overlap audit ۰**، چیدمان ۱۴۴۰/۳۹۰، zero exceptions.
- `tests/frontend.test.mjs`: ۲۵ تست (شامل کنتراست توکن‌های darkroom/high-contrast و قرارداد
  حضور فونت‌ها/امضا/contact sheet در CSS/HTML).
- اسکرین‌شات‌های گالری با طراحی جدید بازتولید شدند ([UX_GALLERY_FA.md](UX_GALLERY_FA.md))؛
  `jobs-status-closeup.png` نیز با استایل جدید به‌روز شد.

**محدودیت‌ها (صادقانه):** در این نشست مدل/ناقد بینایی‌محور در دسترس نبود؛ نمره‌دهی
CRITIQUE بر پایهٔ scan/matrix/axe/هندسهٔ DOM است نه تماشای PNGها. موتور Firefox/Safari
نصب نبود و دو pass آن skipped شد. تم روشن اضافه نشد؛ زبان برچسب‌ها انگلیسی و فارسی فقط
برای اعداد/تاریخ است. اندازه‌گذاری ۷۶۸px tablet و دستگاه‌های واقعی انجام نشد.

## فاز ۵ — RTL واقعی فارسی، شیت More و CTA موبایل

- **RTL:** `locale.js` تابع `layoutDir()` را دارد و `setLocale`/`applyPreferences` وقتی locale
  فارسی است `document.documentElement.dir = "rtl"` می‌گذارند (و `ltr` برای انگلیسی).
  `darkroom.css` پوسته را آینه می‌کند: `html[dir="rtl"] .sidebar` (مرز چپ، سایدبار راست)،
  نوار فعال/شمارنده، هشدارها/نوتیس‌ها/کارت blocked/result/dispatch-bar، جداکننده‌های
  bench-line، جدول Jobs، کشوی Job از چپ، toast، فریم‌ها (شماره/مهر) و CTA.
  متن‌ها با `unicode-bidi: plaintext` و `<bdi>` در رندرهای contact sheet/activity
  ایزوله شده‌اند تا جمله‌ها و «حساب · زمان · نسبت» در RTL به‌هم نریزند؛ `--font-mono` هم
  Vazirmatn را به‌عنوان fallback دارد تا ارقام فارسی در ستون‌های داده دیده شوند.
- **موبایل (≤۸۰۰px):** از ۸ آیتم به ۶ آیتم: Overview، Accounts، Image Studio، Jobs،
  Gallery، More. `#navMore` شیت `#moreSheet` را باز می‌کند: Analytics، Operations،
  Settings + Search or jump (پالت)، Help، Run the tour. More وقتی نمای مخفی فعال باشد
  `aria-current="page"` می‌گیرد و `aria-expanded` با باز/بسته شدن شیت همگام است. شیت در
  فاز capture بسته می‌شود تا View Transition با top-layer تداخل نکند.
  `#mobileStudioCta` («Open Studio») در همهٔ نماها به‌جز Studio شناور است (44px، بالاى
  نوار پایین) و در Studio مخفی می‌شود؛ `data-go="studio"` از bootstrap استفاده می‌کند.
- **تست‌ها:** `tests/frontend.test.mjs` تابع `layoutDir`، قرارداد HTML/CSS/ماژول
  `mobile_nav.js` و `initMobileNav()` را چک می‌کند؛ `tests/test_wave3_frontend.py` قرارداد
  static را pin می‌کند (`test_mobile_more_sheet_cta_and_rtl_contract`)؛
  `browser_smoke.mjs` در locale فارسی `dir=rtl` و آینه‌شدن مرزها/جدول را، و در موبایل ۶
  آیتم، شیت More، ناوبری به Settings با `aria-current`، و CTA (نمایش/مخفی‌شدن) را تست
  می‌کند. `test_login_and_live_pages_use_night_darkroom_palette` هم پالت صفحه‌های مستقل
  Login/Live را تضمین می‌کند.
- **محدودیت:** برچسب‌های UI هنوز انگلیسی‌اند (RTL چیدمان + اعداد/تاریخ فارسی، نه ترجمهٔ
  کامل)؛ اسکرین‌شات استریم واقعی Live/remote interaction با fake gateway قابل ثبت نیست.

## تست‌ها و شواهد

| لایه | پوشش |
|---|---|
| `tests/test_ux_backend.py` (پایتون، ۱۵ تست) | دلایل صف و اولویت، cancel-queued و race/audit، CRUD پریست + ۴۰۹/۴۲۲/سقف، regenerate + ۴۰۹/۴۰۴/idempotency، پروکسی تصویر اصلی + رد URL/مسیر/سیم‌لینک، شمارنده‌های health، revision و SSE |
| `tests/frontend.test.mjs` (Node، ۲۷ تست) | `command_model` (هویت، گروه‌های صف، هشدارها، پالت)، `prompt_lint`، `formatApiDetail`، زمان نسبی، `renderLatest`، رگرسیون importها، locale/تقویم شمسی، مدل آنبوردینگ و تور (هدف‌ها در `index.html`)، نرمال‌سازی ترجیحات، نسبت کنتراست توکن‌ها و قرارداد `craft.css` |
| `tests/browser_smoke.mjs` (Chrome واقعی، گسترش‌یافته) | ۸ نما، هشدار روی unknown seed، SSE زنده، `Ctrl+K` و فیلتر/Enter پالت، «Use as reference» از گالری، ذخیره/اعمال پریست، کشوی Job از ردیف، اسلایدر مقایسه (مقدار + کیبورد)، لایت‌باکس (زوم/ریست/بستن)، چک‌لیست آنبوردینگ + بستن/بازگردانی از پالت، Help، تور (شروع/گام بعد/Spotlight/`Esc`)، ترجیحات (فارسی با ارقام فارسی در Jobs، کنتراست/فشردگی/حرکت و persist)، **contact sheet با تصویر بارگذاری‌شده**، **امضای develop/mark**، عدم سرریز در 1440 و 390، **RTL فارسی (`dir=rtl` + آینه‌سازی)**, **شیت More و CTA شناور موبایل**، ناوبری پایین موبایل، نبود id تکراری/دکمهٔ بی‌نام، **axe: صفر نقض serious/critical در ۸ نما + Help + پالت + کشوی Job**، **overlap audit: صفر هم‌پوشانی pill/chip/badge/button و فاصلهٔ ≥۳px در `.status-stack` (دسکتاپ + موبایل + کشو + پالت + Help)**، zero exceptions |
| `shoot.mjs --app` + `matrix.mjs` (web-designer) | **۰ FAIL** در ۳۹۰/۱۴۴۰ و passهای windows-125/150، high-contrast، linux، mac، android، reflow-320، motion، l10n/l10n-phone (Firefox/Safari skipped)؛ گزارش در `docs/design/` |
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
  به‌جای آن تست‌های DOM/چیدمان/دسترس‌پذیری خودکار (از جمله axe) اجرا شدند.
- **فاز ۳**: زبان رابط هنوز انگلیسی است؛ انتخاب فارسی فقط **اعداد، تاریخ شمسی و زمان نسبی** را
  فارسی می‌کند (ترجمهٔ کامل برچسب‌ها/RTL کل رابط انجام نشده). تم روشن (light theme) اضافه نشد؛
  حالت‌های «کنتراست بالا» و «فشرده» جایگزین آن‌اند. `dir` کل صفحه LTR می‌ماند و فقط محتوای
  کاربر (`dir="auto"`) جهت خود را می‌گیرد. `axe` فقط روی ۸ نما + Help + پالت + کشوی Job در
  ۱۴۴۰px اجرا می‌شود؛ دیالوگ‌های Accounts/Login/Add و چیدمان ۳۹۰px با axe جدا تست نشده‌اند.
  فونت‌ها همچنان محلی‌اند؛ برای فارسی از Vazirmatn موجود در استک استفاده می‌شود.
