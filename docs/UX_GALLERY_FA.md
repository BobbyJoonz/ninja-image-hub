# گالری تصاویر UX — Night Darkroom / Mission Control / Studio Pro / Craft

این تصاویر از **پنل واقعی** (FastAPI + Chrome headless) در تاریخ ۲۰۲۶-۱۲-۱۷ گرفته شده‌اند، روی یک
پنل seed‌شده با **fake gateway** و تصاویر مصنوعی که فقط برای دموی اسکرین‌شات ساخته شده‌اند.
هیچ تصویری خروجی واقعی ChatGPT نیست و هیچ سرویس بیرونی در ساخت آن‌ها دخیل نبوده است.

> **جهت جدید بصری — Night Darkroom / Contact Sheet:** زمینهٔ گرمِ اتاق تاریک، فونت‌های
> Big Shoulders Display / Public Sans / IBM Plex Mono، یک لهجهٔ safelight (نارنجی‑قرمز)،
> کانتکت‌شیت واقعی از خروجی‌ها و ریل فیلم برای صف. شرح کامل تصمیم‌ها، توکن‌ها و امضای
> محصول در [design/DIRECTION.md](design/DIRECTION.md) و نقد صادقانه در
> [design/CRITIQUE.md](design/CRITIQUE.md) است.

- دادهٔ دمو: ۳ حساب (`Atelier Tehran` فعال/verified، `Editorial Lab` با هویت mismatch،
  `Campaign Lab` با dispatch paused)، ۳ Job تکمیل‌شده با تصاویر متفاوت، ۱ Job `unknown`،
  ۳ Job صف‌شده با دلیل‌های `identity_blocked ×2` و `account_paused ×1`، ۲ پریست، و یک
  Quality Loop با نمرهٔ ۸٫۳ همراه با تصویر «قبل» برای compare.
- viewport: ۱۴۴۰×۹۰۰ (موبایل: ۳۹۰×۸۴۴)؛ اسکرین‌شات‌های کامل با CDP `captureBeyondViewport`
  گرفته شده‌اند. در زمان ضبط، `data-motion="reduce"` موقتاً فعال شد تا ترنزیشن‌ها نیمه‌کاره
  ثبت نشوند (ترجیحات ذخیره‌شدهٔ کاربر دست‌نخورده است).
- اسکریپت‌های fixture (seed و ضبط) در `D:\AAA\tmp\scripts\` هستند
  (`gen-shot-images.py`، `make-shot-vendor.py`، `seed-shots.py`، `take-shots.mjs`،
  `take-dialog-shots.cjs`، `make-contact-sheet.py`) و بخشی از محصول نیستند.
- مجموعاً **۴۱ تصویر** در `docs/images/ux/`: ۸ نمای اصلی + Contact sheet + کشوی Job (۲) +
  پالت/Help/تور/لایت‌باکس + فارسی/RTL/کنتراست بالا + موبایل (۵، شامل شیت More) + **۷ دیالوگ**
  (Add account، Account details، Login، Auto-login، Resolve، Logs، Preset).

![Contact sheet](images/ux/contact-sheet.png)

> **بازبینی دوم (پس از بازخورد اسکرین‌شات):** نقطهٔ عنوان‌ها که به‌دلیل تداخل کلاس
> `.dot` وضعیت با `.dot` عنوان به یک میلهٔ بژ کشیده تبدیل شده بود با `.title-dot` و
> ریست کامل CSS اصلاح شد (هر ۸ عنوان)، و در همین پاس نتیجهٔ استودیو/کشوی Job دیگر
> برش عمودی ۳۶۰px ندارد، کارت‌های موبایل Jobs از سرمه‌ای قدیمی به پنل گرم تغییر کردند،
> برچسب‌های گالری به جمله‌ای/۱۳px برگشتند و Help بدون شکستن مسیر فایل‌ها چیده شد.
> جزئیات در [design/CRITIQUE.md](design/CRITIQUE.md) «Round 2».

---

## ۱. Mission Control (Overview)

صفحهٔ اول: هشدارهای عملیاتی، چک‌لیست راه‌اندازی، hero با متریک‌های زنده، ریل صف، آمار،
«Queue — waiting & why»، فعالیت اخیر و کارت حساب‌ها.

![Overview full page](images/ux/overview.png)

![Overview viewport](images/ux/overview-viewport.png)

## ۲. Studio Pro

فرم تولید با کتابخانهٔ پریست، مربی پرامپت، گزینه‌های Quality Loop/متن تضمینی/چندتصویری مستقل؛
و پنل نتیجه با تصویر، کارت Quality Loop، مقایسهٔ قبل/بعد و اقدامات (Copy/Edit/Regenerate/Details).

![Studio full page](images/ux/studio.png)

![Studio viewport](images/ux/studio-viewport.png)

## ۳. کشوی Job (جزئیات + Quality Loop + Before/After)

با کلیک روی ردیف Jobs یا گالری باز می‌شود؛ شامل پرامپت (با `dir="auto"` برای فارسی)، تصاویر،
اسلایدر قبل/بعد، نمره و تاریخچهٔ Quality Loop، جزئیات و اقدامات است.

![Job drawer](images/ux/job-drawer.png)

![Job drawer quality section](images/ux/job-drawer-quality.png)

## ۴. Jobs — دلیل صف

هر Job صف‌شده دلیل dispatcher را نشان می‌دهد (`identity_blocked` روی Editorial Lab و
`account_paused` روی Campaign Lab)؛ Jobهای `unknown` دکمهٔ Resolve دارند و ردیف‌ها با کلیک
کشوی Job را باز می‌کنند.

ستون STATUS یک `.status-stack` ساخت‌یافته است: برچسب وضعیت → دلیل صف (در صورت وجود) →
تعداد تصاویر → ردیف جداگانهٔ نشان‌ها (Effort و Quality Loop با فاصله) → نتیجهٔ اپراتور.
برچسب‌ها در طراحی جدید مستطیلی و مونو هستند و فاصله‌ها با `overlap audit` تست می‌شوند.

![Jobs status close-up](images/ux/jobs-status-closeup.png)

![Jobs full page](images/ux/jobs.png)

![Jobs viewport](images/ux/jobs-viewport.png)

## ۵. Accounts — پلن، هویت، Dispatch

کارت‌ها پلن و روزهای باقی‌مانده، وضعیت dispatch، هویت (verified / mismatch با ایمیل
تشخیص‌داده‌شده و موردانتظار) و صف هر حساب را نشان می‌دهند.

![Accounts full page](images/ux/accounts.png)

![Accounts viewport](images/ux/accounts-viewport.png)

## ۶. Gallery و Lightbox

اصل‌ها با متادیتا، دانلود اصل، ZIP، «Use as reference» و «Open job»؛ کلیک روی تصویر لایت‌باکس
زوم‌شو را باز می‌کند.

![Gallery](images/ux/gallery-viewport.png)

![Lightbox](images/ux/lightbox.png)

## ۷. Analytics

نمودار بر اساس دادهٔ واقعی Jobها (نه برآورد)، تفکیک وضعیت، جدول حساب‌ها و رخدادها؛
در این دمو، سه تصویر در بازهٔ ۵ ساعته با زمان‌های پخش‌شده دیده می‌شود.

![Analytics full page](images/ux/analytics.png)

![Analytics viewport](images/ux/analytics-viewport.png)

## ۸. Operations و Settings

کنترل Dispatch/ظرفیت، Audit تغییرات؛ و در Settings: پنل **Appearance & language** (کنتراست،
فشردگی، حرکت، اعداد/تاریخ) در کنار محیط runtime و راه‌اندازی gateway.

![Operations full page](images/ux/operations.png)

![Settings full page](images/ux/settings.png)

![Settings viewport](images/ux/settings-viewport.png)

## ۹. Command Palette، Help و Guided Tour

- پالت: `Ctrl/⌘+K` یا `?` — نماها، Actions، Presets، حساب‌ها و Jobهای اخیر.
- Help: میان‌برها، جریان روزانه، گاردریل‌های ایمنی و مستندات.
- تور: ۸ گام با Spotlight روی هدف؛ در این تصویر گام ۳ (پرامپت استودیو).

![Command palette](images/ux/command-palette.png)

![Help dialog](images/ux/help.png)

![Guided tour step 3](images/ux/tour.png)

## ۱۰. فارسی/RTL، کنتراست بالا و فشردگی

- `persian-jobs` و `persian-rtl-overview`: locale = `fa` حالا **RTL واقعی** است — سایدبار
  به راست، جدول/کشو/هشدارها/bench آینه، اعداد و تاریخ‌ها فارسی/شمسی، و متادیتای ترکیبی با
  `bidi`/`<bdi>` در جهت طبیعی خود (بدون جابه‌جایی نقطه/عدد).
- `high-contrast-compact`: کنتراست بالا (حذف blur/شفافیت، مرزهای قوی‌تر) + فشردگی، روی Jobs.

![Persian locale Jobs](images/ux/persian-jobs-viewport.png)

![Persian RTL overview](images/ux/persian-rtl-overview.png)

![High contrast + compact Jobs](images/ux/high-contrast-compact-viewport.png)

## ۱۱. موبایل (۳۹۰×۸۴۴)

ناوبری پایین ۶ آیتم دارد (Overview، Accounts، Image Studio، Jobs، Gallery، More)؛
Analytics/Operations/Settings در شیت **More** هستند و دکمهٔ شناور **Open Studio** در همهٔ
نماها به‌جز Studio دیده می‌شود. جدول Jobs کارتی می‌شود، کشوی Job تمام‌عرض است و هیچ سرریز
افقی وجود ندارد (تست خودکار چیدمان).

| Overview (+CTA) | Jobs (+CTA) | Studio (بدون CTA) | Job drawer | More sheet |
|---|---|---|---|---|
| ![Mobile overview](images/ux/mobile-overview.png) | ![Mobile jobs](images/ux/mobile-jobs.png) | ![Mobile studio](images/ux/mobile-studio.png) | ![Mobile job drawer](images/ux/mobile-job-drawer.png) | ![Mobile More sheet](images/ux/mobile-more.png) |

---

## ۱۲. دیالوگ‌ها و Login — پالت Night Darkroom

همهٔ دیالوگ‌ها با پالت و فونت‌های Darkroom بازبینی و اصلاح شدند (رفع بلوک‌های سرمه‌ای
موجود در Existing accounts، گزینه‌های Resolve، لاگ‌ها و ستون‌های باریک Account details).
صفحه‌های مستقل `/accounts/<id>/login` و `/live` هم به همان توکن‌ها مهاجرت کردند؛
اسکرین‌شات‌های وابسته به استریم واقعی (Live view / remote interaction) حذف شدند چون با
fake gateway قابل ثبت نیستند.

| دیالوگ | تصویر | توضیح |
|---|---|---|
| Add account | ![Add account](images/ux/dialogs-add-account.png) | حساب‌های موجود با پلن/هویت/dispatch، هینت‌های email و Project URL |
| Account details | ![Account details](images/ux/dialogs-account-details.png) | پلن، سشن، هویت و Runtime در یک دیالوگ ۸۶۰px |
| Login (سه روش) | ![Login](images/ux/dialogs-login.png) | Remote/Live، پنجرهٔ مرئی، و لاگین خودکار |
| Auto-login | ![Auto-login](images/ux/dialogs-login-auto.png) | بخش Automatic login با فیلدهای ایمیل/رمز/TOTP |
| Resolve unknown | ![Resolve](images/ux/dialogs-resolve.png) | سه گزینهٔ یک‌بارمصرف + یادداشت اپراتور |
| Worker logs | ![Logs](images/ux/dialogs-logs.png) | لاگ مونواسپیس با کادر تیره (خطوط دموی fixture) |
| Save preset | ![Preset](images/ux/dialogs-preset.png) | ذخیرهٔ پرامپت + تنظیمات فعلی Studio |

> اسکرین‌شات Add account در ارتفاع ۱۱۴۰px گرفته شده تا کل دیالوگ دیده شود؛ بقیه ۱۴۴۰×۹۰۰ هستند.

---

## بازتولید

```text
python D:\AAA\tmp\scripts\gen-shot-images.py        # 3 تصویر مصنوعی + نسخهٔ «قبل»
python D:\AAA\tmp\scripts\make-shot-vendor.py       # fake gateway با ۳ تصویر و یک 500
# پنل را با DATA_DIR=D:\AAA\tmp\shots-data، GATEWAY_VENDOR_DIR=D:\AAA\tmp\shot-vendor و پورت 8095 اجرا کنید
python D:\AAA\tmp\scripts\seed-shots.py             # حساب‌ها/Jobها/پریست‌ها/Quality Loop/زمان‌ها
node D:\AAA\tmp\scripts\take-shots.mjs              # ضبط ۸ نما/کشو/پالت/موبایل در docs/images/ux
node D:\AAA\tmp\scripts\crop-status.mjs             # برش ۲x ستون STATUS
node D:\AAA\tmp\scripts\take-dialog-shots.cjs       # ۷ دیالوگ + Login (پنل و workerهای online)
node D:\AAA\tmp\scripts\take-phase5-shots.cjs        # Overview راست‌به‌چپ فارسی + شیت More موبایل
python D:\AAA\tmp\scripts\make-contact-sheet.py     # بهینه‌سازی + contact sheet
# برای دیالوگ Logs، چند خط دموی worker.log به اکانت Campaign Lab (stopped) اضافه شد.
```

> پایداری چیدمان در `tests/browser_smoke.mjs` هم به‌صورت خودکار بررسی می‌شود:
> `overlap audit` هیچ هم‌پوشانی بین pill/chip/badge/buttonها در ۸ نما، دیالوگ‌ها و موبایل
> نمی‌پذیرد و فاصلهٔ عمودی فرزندان `.status-stack` باید ≥ ۳px باشد.

> این تصاویر برای مستندات و بازبینی بصری‌اند؛ تست‌های خودکار (axe، چیدمان ۱۴۴۰/۳۹۰، جریان‌های
> تعاملی) در `tests/browser_smoke.mjs` و مستندات در `docs/UX_MISSION_CONTROL_FA.md` هستند.
