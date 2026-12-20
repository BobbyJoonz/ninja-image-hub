# گزارش ارزیابی Ninja Image Hub

## مجموعه‌های تصویری وب

در Gemini و Qwen، تعداد و رفرنس مشترک در فرم و مسیر اجرایی مدیر پشتیبانی می‌شود. نگاشت گروه به ردیف‌های قبلی هاب با جدول افزودهٔ provider_parts انجام می‌شود. وضعیت و بازبینی مستقل است. آزمون‌های این نسخه بدون حساب واقعی هستند و کیفیت، رعایت دقیق رفرنس توسط مدل و دسترس‌پذیری دکمه‌های زنده را اثبات نمی‌کنند.

## درگاه آزمایشی Gemini

نسخهٔ تک‌درخواست مرورگر Gemini با قفل، بازیابی و تحویل مشترک هاب اضافه شد. آزمون‌های این مسیر روی صفحهٔ شبیه‌سازی‌شده و با پروفایل موقت اجرا می‌شوند. ورود، سهمیه، کیفیت و تولید واقعی با حساب گوگل در این مرحله بررسی نشده‌اند. نحوهٔ استفاده و محدودیت‌ها در docs/OPERATIONS_FA.md آمده است.

## درگاه آزمایشی Qwen

اتصال تک‌درخواستِ مجزا برای محیط مجاز اضافه شد. آزمون ایزوله روی VPS با Chrome و یک فایل نمونهٔ ۶۴۰×۶۴۰، تطبیق بایت‌ها تا review و رد تحویل مجدد را تأیید کرد. تصویر واقعی Qwen در این آزمایش تولید نشد. راهنما و محدودیت‌ها در docs/OPERATIONS_FA.md ثبت شده‌اند.

## ۰٫۳۱٫۰

پروفایل جداگانهٔ Gemini و Qwen روی لینوکس و تحویل انتخابی یک فایل دانلودشده به پیش‌نمایش هاب اضافه شد. ورود، ارسال درخواست و کلیک دانلود در سایت به کاربر سپرده می‌شود. آزمون اتصال نمایشگر، موفقیت ورود یا تولید واقعی تصویر را اثبات نمی‌کند.

## ارزیابی ۰٫۳۰٫۰

- زمان‌سنجی محلی انتخاب از صف با ۵۰ حساب مصنوعی، ۱۰۰۰ درخواست و ۱۰۰ نوبت متناوب برای هر نسخه انجام شد. با اولویت برابر، ترتیب شناسه‌ها یکسان ماند. میانه از ۱۰۶٫۶۵ به ۶۱٫۱۲، صدک ۹۵ از ۱۶۴٫۴۵ به ۱۱۴٫۵۹ و صدک ۹۹ از ۱۷۴٫۷۶ به ۱۲۹٫۴۰ میلی‌ثانیه رسید. این سنجه به میزبان آزمون و متن حدود ۲۲۸۰ نویسه محدود است.
- یک آزمون زندهٔ سرور با یک حساب پولی ChatGPT و یک کلید که دو بار ارسال شد، یک کار و یک اصل معتبر ۱۲۵۴ در ۱۲۵۴ پیکسل داد. صف ۲٫۶۳ و کل ۷۴٫۷۸ ثانیه بود. RSS مشاهده‌شدهٔ درخت مرورگر تا ۱۵۷۷٫۳ مگابایت رسید و نمونهٔ پس از جمع‌شدن مرورگر، ۶۴٫۴ مگابایت برای سرویس بدون فرزند نشان داد. صرفه‌جویی قطعی نسبت به نسخهٔ قبل اندازه‌گیری نشده است.
- هزار مشاهدهٔ مصنوعی فشار حافظه، هم‌زمانی ثبت درخواست، رد تداخل کلید، کنترل فایل دستکاری‌شده و تحویل پس از تأیید آزموده شدند. تست‌های تحویل Gemini و Qwen با فایل کنترل‌شده اجرا شدند. این آزمون‌ها اثبات تولید واقعی توسط آن سایت‌ها نیستند.
- پایش غیرفعال ۷۲ساعته با فاصلهٔ ۳۰ ثانیه آغاز شد. برای ارزیابی واقعی هم‌زمانی چندسروری، کیفیت فارسی، هزینه و پایداری تولید در مقیاس بالا هنوز نمونه کافی نداریم.

## وضعیت ۰٫۲۵٫۰

بازیابی یک تصویر از همان گفت‌وگو در سرور با یک درخواست واقعی و بازخوانی مستقل آزموده شد. در دیتابیس آزمایشی، خطای ۵۰۴ تزریق شد و فایل پس از یک خواندن با هش یکسان ثبت شد. این آزمون، قطع واقعی سرویس‌دهنده هنگام تولید نبود. شبیه‌سازی دو مقصد و آزمون شبکه روی لوپ‌بک انجام شد. گره دوم واقعی، ظرفیت ده‌ها مرورگر هم‌زمان و هزینه واقعی هنوز اثبات نشده‌اند. برای محاسبه هزینه فقط مجموع هزینه معلوم همان بازه وارد شود.

تاریخ: ۱۵ آبان ۱۴۰۵ / ۶ نوامبر ۲۰۲۶

v0.7.0 یک انتشار **سخت‌سازی + بهره‌برداری** است، نه افزودن قابلیت تولید تصویر. کد، تست‌ها و اسکریپت‌ها نهایی‌اند؛ این سند فقط تغییرات و شواهد را ثبت می‌کند. این پروژه همچنان ابزار محلی و آزمایشی است و هیچ SLA برای حساب Plus ارائه نمی‌دهد.

## چه چیزی در v0.5 شکسته بود

- روی ویندوز، رجیستری پسوند `.js` را به `text/plain` نگاشت می‌کرد؛ مرورگر ماژول ES را اجرا نمی‌کرد و پنل روی صفحهٔ ورود می‌ماند. کلیک «Sign in» **هیچ درخواستی به `/api/*`** نمی‌فرستاد.
- مقایسهٔ رمز با `hmac.compare_digest` روی `str` انجام می‌شد؛ گذرواژهٔ غیر ASCII (مثلاً فارسی) در `login` خطای `TypeError` می‌داد و HTTP 500 برمی‌گرداند.
- فرایند Node دروازهٔ مرورگر کل `os.environ` را به ارث می‌برد؛ یعنی `APP_SECRET`، `ADMIN_PASSWORD`، `AGENT_API_KEY` و `DATABASE_URL` در اختیار کد شخص ثالث و فرزندان مرورگرش بود.
- SQLite بدون WAL و با timeout پیش‌فرض اجرا می‌شد؛ نوشتن هم‌زمان scheduler و رشته‌های Job می‌توانست «database is locked» بدهد و تصویری را که تازه منتشر شده بود از دست بدهد.
- probe سلامت workerها داخل قفل جهانی صف انجام می‌شد؛ هر حساب تا حدود ۰٫۶ ثانیه صف را متوقف می‌کرد و `POST /api/generate` و پاک‌سازی Job را کند می‌کرد.
- اگر probe پیش از ارسال شکست می‌خورد، Job به‌جای بازگشت به صف، **به‌طور قطعی failed** می‌شد؛ درحالی‌که هیچ درخواستی به ارائه‌دهنده نرسیده بود.
- worker خراب‌شده خودکار راه‌اندازی نمی‌شد و توقف دستی اپراتور هم از راه‌اندازی مجدد قابل تشخیص نبود.
- `prepare_gateway.py` پس از `npm ci` متوقف می‌شد و Playwright/patchright را نصب نمی‌کرد؛ worker هرگز نمی‌توانست مرورگر باز کند.
- کلید idempotency درخواست در حافظهٔ تب بود؛ reload در میانهٔ ارسال مبهم، کلید را از دست می‌داد و Job تکراری می‌ساخت.
- ساخت `preview/dist` با encoding لوکال و بازنویسی CRLF روی ویندوز، byte-reproducible نبود.
- تست symlink در `tests/test_delivery.py` روی میزبان بدون دسترسی symlink به‌جای skip، خطا می‌داد.
- هیچ endpoint سلامت عمومی، doctor پیش از اجرا و سرور preview با MIME درست وجود نداشت.

## چه چیزی در v0.6 اصلاح شد

| مشکل (v0.5) | رفع (v0.6) | شاهد |
|---|---|---|
| MIME اشتباه `.js` روی ویندوز، بوت‌نشدن پنل | در `hub/factory.py` هنگام import، `text/javascript` برای `.js` و `.mjs` و `application/json` برای `.json` pin می‌شود | تست MIME؛ Chrome واقعی: ۷ ماژول JS بارگذاری و داشبورد رندر شد |
| HTTP 500 برای گذرواژهٔ غیر ASCII | مقایسهٔ گذرواژه و کلید ایجنت در `hub/security.py` روی byteهای UTF-8 انجام می‌شود | تست ورود با گذرواژهٔ فارسی؛ ۴۰۱ برای رمز غلط |
| نشت secrets به فرایند Node | `WORKER_ENV_ALLOWLIST` و `worker_env()` در `hub/workers.py`؛ فقط متغیرهای OS مجاز به ارث می‌رسند | تست `worker_env`؛ نبودِ چهار secret حساس در env فرزند |
| «database is locked» و از دست رفتن تصویر | `journal_mode=WAL`، `busy_timeout=15000`، `synchronous=NORMAL` و timeout اتصال ۱۵ ثانیه در `hub/database.py` | تست PRAGMA WAL؛ مسیر save دیگر با قفل SQLite شکست نمی‌خورد |
| probe سلامت داخل قفل صف | `_refresh_health` بیرون از قفل، snapshot را در `health_cache` می‌گذارد و dispatcher فقط می‌خواند | بازبینی کد؛ ترتیب حلقه supervise → refresh → dispatch |
| failed شدن Job بدون ارسال | شکست probe پیش از ارسال، Job را به `queued` برمی‌گرداند (`started_at=None`) | تست requeue؛ وضعیت نهایی `queued` |
| worker خراب برنمی‌گشت | `_supervise_workers` با backoff ۳۰/۱۲۰/۶۰۰/۱۸۰۰ ثانیه و سقف ۸ تلاش (Start دستی دوباره فعالش می‌کند)؛ توقف اپراتور در `suppressed_workers` ثبت می‌شود و احیا نمی‌شود | تست supervisor و suppression؛ E2E با kill کردن worker |
| نصب ناقص دروازه (بدون مرورگر) | `prepare_gateway.py` بازنویسی شد: `npm ci` و سپس `npx playwright install chromium` و `npx patchright install chrome`؛ `--skip-browsers` برای نصب دستی | تست متن اسکریپت؛ doctor وجود Chrome و کش Playwright را بررسی می‌کند |
| از دست رفتن کلید idempotency با reload | کلید درخواست در `sessionStorage` همان تب نگه داشته می‌شود | تست/بازبینی `frontend/app.js`؛ رفتار E2E |
| preview غیرقابل بازتولید | `preview/dist` بازسازی شد و با `frontend/` byte-identical است | تست بازتولید بایت‌به‌بایت |
| symlink test روی ویندوز بدون privilege | تست symlink در `tests/test_delivery.py` روی چنین میزبانی `pytest.skip` می‌شود | ۱ تست skip در اجرای نهایی |
| نبود ابزار preflight و preview server | `scripts/doctor.py` و `scripts/serve_preview.py` اضافه شدند؛ `GET /api/health` بدون احراز هویت | تست doctor و health؛ اجرای واقعی روی همین ماشین |
| فقدان شمارندهٔ سلامت ماشین‌خوان | `hub/system.py: health(ctx)` فقط شمارنده/بولین برمی‌گرداند: بدون path، prompt، secret یا cookie | تست «health عمومی است و path لو نمی‌دهد» |

## شواهد اجراشده

- `python -m pytest -q` → **۲۰۷ passed، ۱ skipped** (حدود ۶۰ ثانیه). تست skip مربوط به symlink روی میزبان بدون privilege است.
- `node --test tests/frontend.test.mjs` → **۵ pass**.
- `node --check frontend/app.js` و هر ۶ ماژول `frontend/modules/` و `preview/demo.js` → **OK**.
- E2E زنده روی کد اصلاح‌شده با دروازهٔ جعلیِ سازگار با قرارداد: worker آنلاین و `session: connected`؛ Job با `n=2` → `completed` با **۲ فایل اصلی متمایز**؛ گالری **۲ آیتم**؛ خروجی ZIP با کد **۲۰۰** و امضای **`PK`**؛ kill کردن فرایند worker به‌طور خودکار بازیابی شد و Job بعدی هم `completed` شد. این E2E با دروازهٔ شبیه‌سازی‌شده است، نه ChatGPT Plus واقعی.
- Chrome واقعی (headless) روی اپلیکیشن واقعی: **۷ ماژول JS** بارگذاری شد، ورود موفق بود و داشبورد رندر شد. پیش از رفع، کلیک Sign in **صفر** درخواست `/api/*` می‌فرستاد و پنل روی پوستهٔ ورود می‌ماند.
- `python scripts/doctor.py` روی همین ماشین، پیش از setup: **۱۰ pass / ۳ warn / ۴ fail** (FAIL ها: نبود `.env`، `APP_SECRET`، `ADMIN_PASSWORD` و نبود دروازه؛ WARN ها: MIME پیش‌فرض ویندوز، پورت ۸۰۸۰ اشغال، `AGENT_API_KEY` خالی) — روی clone تازه انتظار می‌رود.
- `preview/dist` پس از بازسازی با `frontend/` byte-identical است.
- روی همین ماشین، `github.com:443` در دسترس نبود؛ نصب دروازه از tarball سایت `codeload.github.com` انجام شد (۱۲۴ پکیج `npm ci`) و دانلود مرورگرهای Playwright توسط میزبانی geo-blocked رد شد، اما worker با **Google Chrome نصب‌شده** (`channel=chrome`) بالا آمد، به `chatgpt.com` وصل شد و وضعیت `online` گرفت. این مسیرهای جایگزین اکنون در اسکریپت نصب تعبیه شده‌اند.

## workers روی تقاضا

هر اکانت روشن یک Chrome واقعی (~۱GB رم) نگه می‌داشت. اکنون worker بی‌کار پس از `idle_worker_shutdown_minutes` (پیش‌فرض ۲۰) متوقف می‌شود و با اولین Job یا باز شدن صفحهٔ Login خودکار بیدار می‌شود؛ سشن از `session.json` بازیابی می‌شود. حساب Stopشدهٔ اپراتور بیدار نمی‌شود. gateway یتیمِ پنلِ hard-killed فقط اگر متعلق به همان حساب باشد بسته می‌شود و کل درخت پروسه (Node+Chrome) پاک می‌شود.

**اثبات زنده:** idle=1 → پس از ۳۷ ثانیه `running_workers=0, idle_workers=1`؛ سپس Job → بیدارباش خودکار → `completed` با ۱ تصویر.

## فایل‌های تغییرکرده

| فایل | تغییر |
|---|---|
| `hub/factory.py` | pin کردن MIME در import؛ ثبت `GET /api/health`؛ bind کردن `_refresh_health` و `_supervise_workers`؛ نسخهٔ FastAPI برابر 0.6.0 |
| `hub/system.py` | تابع جدید `health(ctx)` با `ok`, `version: "0.6.0"`, `gateway_installed`, `accounts`, `running_workers`, `dispatch_paused` و شمارنده‌های وضعیت Job |
| `hub/database.py` | WAL، `busy_timeout=15000`، `synchronous=NORMAL`، timeout اتصال ۱۵ ثانیه |
| `hub/security.py` | مقایسهٔ گذرواژه و کلید ایجنت روی byteهای UTF-8 |
| `hub/workers.py` | `WORKER_ENV_ALLOWLIST` و `worker_env()`؛ ثبت توقف اپراتور در `ctx.suppressed_workers` هنگام `stop_worker` |
| `hub/scheduler.py` | probe سلامت بیرون از قفل؛ `_supervise_workers` با backoff و سقف ۸ تلاش؛ requeue در شکست probe پیش از ارسال؛ ترتیب supervise → refresh → dispatch |
| `hub/runtime.py` | افزودن `health_cache`، `suppressed_workers`، `worker_restart_state` |
| `frontend/app.js` | نگه‌داشتن کلید idempotency در `sessionStorage` در طول reload |
| `preview/dist` | بازسازی و byte-identical با `frontend/` |
| `scripts/prepare_gateway.py` | بازنویسی کامل؛ `--yes` و `--skip-browsers`؛ الزام `package-lock.json`؛ ثبت `vendor/PINNED_COMMIT.txt`؛ `npm ci` + نصب هر دو مرورگر |
| `scripts/doctor.py` | doctor جدید با `--json` و کد خروج ۰/۱ |
| `scripts/serve_preview.py` | سرور استاتیک لوکال با MIME درست، فقط `preview/dist` |
| `tests/test_hardening.py` | ۱۰ تست رگرسیون جدید |
| `tests/test_delivery.py` | skip کردن تست symlink روی میزبان بدون privilege |

## موارد تأییدنشده (نباید به‌عنوان واقعیت ارائه شوند)

- ورود و تولید واقعی با حساب ChatGPT Plus.
- رفتار Cloudflare/Turnstile.
- تولید ۵۰۰ تصویر در ۵ ساعت.
- PostgreSQL.
- چند replica / چند فرایند Uvicorn.
- `Best/Balanced/Draft` همچنان فقط راهنمای پرامپت است، نه پارامتر رسمی کیفیت.

## ارتقا از v0.5

۱. ارسال کار جدید را Pause کنید و منتظر پایان Jobهای فعال بمانید؛ سپس فرایند Uvicorn قدیمی را متوقف کنید.
۲. از `.env` و **کل `DATA_DIR`** (پیش‌فرض `data/`) بک‌آپ بگیرید. با WAL، فایل `hub.db` به‌تنهایی کافی نیست؛ کل پوشهٔ داده یا خروجی `sqlite3 .backup` لازم است.
۳. سورس جدید را جایگزین کنید، اما `.env` و داده‌ها را حفظ کنید. روی نصب موجود `bootstrap.py` را دوباره اجرا نکنید.
۴. `pip install -r requirements.txt` و سپس `python scripts/doctor.py`. مهاجرت SQL مهاجرت افزایشی است؛ WAL در نخستین اتصال اعمال می‌شود. Jobهای `running` باقی‌مانده از قطع ناگهانی، `unknown` می‌شوند.
۵. فقط **یک** فرایند اجرا کنید: `python -m uvicorn app:app --host 127.0.0.1 --port 8081 --workers 1`.
۶. یک Job کوچک آزمایشی بفرستید و وضعیت/خروجی را بررسی کنید. مسیرهای API و دادهٔ v0.1 تا v0.5 حفظ شده‌اند.

## نکتهٔ محیطی مهم

روی این ماشین **Adobe Connect پورت `127.0.0.1:8080` را اشغال می‌کند**؛ اجرای مستندِ قبلی با `--port 8080` خطای «address already in use» می‌دهد. مثال امن `--port 8081` است و `doctor.py` در صورت اشغال بودن پورت، یک پورت آزاد پیشنهاد می‌دهد.

برای گام‌به‌گام نصب [START_HERE_FA.md](START_HERE_FA.md)، برای اولین اجرای عمیق [docs/FIRST_RUN_FA.md](docs/FIRST_RUN_FA.md) و برای بهره‌برداری [docs/OPERATIONS_FA.md](docs/OPERATIONS_FA.md) را ببینید.


## فاز ۴ — بهره‌برداری (v0.7.0)

هدف: از «کار می‌کند» به «قابل اتکا و قابل اندازه‌گیری». UI عمداً دست نخورد مگر برای همین قابلیت‌ها.

| قابلیت | پیاده‌سازی | تست |
|---|---|---|
| retention + گارد دیسک | tick ساعتی scheduler؛ فقط preview/export/incoming/log؛ dispatch در دیسک کم متوقف می‌شود | ۳ تست: حذف فقط مشتقات، حفاظت لاگ worker زنده، توقف dispatch |
| آشتی `unknown` | `POST /api/jobs/{id}/resolve` یک‌بارمصرف + audit بدون note + UI دیالوگ | تست: ۴۰۳/۴۲۲/۴۰۹/۲۰۰، health counter، audit |
| بکاپ/ریستور | `scripts/backup.py` (SQLite backup API + manifest sha256 + verify/restore) | تست round-trip + تشخیص دستکاری |
| هشدار | `scripts/watch.py` (unreachable/disk/unknown/stall/queue-age + webhook) | تست evaluate برای ۵ شرط |
| اندازه‌گیری ظرفیت | `scripts/capacity_report.py` (read-only + probe دومرحله‌ای) | تست percentile/summarize |
| تنظیمات زنده | چهار تنظیم جدید در `control_settings` + Operations + `/api/settings` | تست اعتبارسنجی/ماندگاری |

**اعداد تست:** `pytest` → **۲۰۷ passed، ۱ skipped**؛ `node --test` → **۶ pass**؛ `doctor.py` و `build_icons.py --check` سبز؛ `preview/dist` byte-identical.

**هنوز تأییدنشده (باید با اکانت واقعی سنجیده شود):** نرخ واقعی ۱۰ اکانت و ۵۰۰ تصویر/۵ ساعت. ابزار اندازه‌گیری آماده است (`scripts/capacity_report.py`)، اما هیچ عدد واقعی provider تا اجرای آن روی سرور در این گزارش ثبت نمی‌شود.


## v0.8.0 — سطح تلاش تأییدشده (Thinking effort)

قابلیت: هر درخواست تصویر حالا `thinking_mode` را صریح می‌فرستد (پیش‌فرض `extended` = «High»)
و نتیجهٔ اعمال‌شده را per-job ثبت می‌کند.

| مورد | پیاده‌سازی | تست |
|---|---|---|
| ارسال صریح سطح | payload در `hub/scheduler.py` + ماژول `hub/effort.py` | تست E2E با Gateway ساختگی: هر سه Job مقدار `extended` فرستادند |
| تأیید/افت | خواندن `applied` از پاسخ Gateway، ذخیرهٔ ۵ فیلد در Job | سه سناریو: تأیید‌شده، افت به Medium، بدون echo |
| نمایش | badge در Jobs (`High ✓` / `High → Medium` / `mixed` / `?`) | تست UI contract |
| پایش | `effort_below_requested_24h` در `/api/health` + هشدار `watch.py` | تست هشدار |
| تنظیم زنده | `thinking_effort` enum در Operations + `THINKING_EFFORT` | تست 422 برای مقدار نامعتبر و ماندگاری |

**اعداد تست:** `pytest` → **۲۰۷ passed، ۱ skipped**؛ `node --test` → **۶ pass**.

**تأیید با اجرای واقعی (۶ نوامبر ۲۰۲۶):** یک Job واقعی روی اکانت متصل ( single small blue dot..., n=1) در **۸۱ ثانیه** completed شد و Gateway گزارش داد 	hinking_requested=high, 	hinking_applied=high, 	hinking_verified=1, بدون fallback؛ badge در Jobs «High ✓» بود و effort_below_requested_24h=0 ماند. Job آزمایشی بعد از ثبت شاهد پاک شد. شرط باقی‌مانده: اگر اکانت/پلن سطح High را از دست بدهد، هشدار ۲۴ ساعته (watch) و badge «High → ...» آن را نشان می‌دهد.


## v0.9.0 — تصاویر مرجع (Reference images)

| مورد | پیاده‌سازی | تست |
|---|---|---|
| آپلود امن | `hub/uploads.py` + `POST /api/uploads` و `/v1/uploads`؛ magic-byte، decode، pixel cap، animated-reject، sha256، mode 0600 | ۱۱ تست: فرمت‌ها، مسیر traversal، خرابی، محدودیت‌ها، CSRF/agent |
| اعمال محدودیت | per-file/total/count از تنظیمات زنده + سقف middleware فقط روی مسیر آپلود | 413/415/422 و TestClient سرریز |
| اتصال به Job | `upload_id` در idempotency fingerprint؛ ستون‌های reference_upload_id/count | تست dedup + 409 برای upload متفاوت |
| ارسال به Gateway | multipart `reference_images` فقط وقتی مرجع هست؛ مسیر بدون مرجع همان JSON قبلی | تست E2E: دو فایل در multipart، prompt/thinking_mode، job completed |
| چرخهٔ عمر | حذف با terminal، نگه‌داشتن برای unknown، sweep ساعتی با aging و pin بودن Job فعال | ۲ تست: unknown keep + sweep age/usage |
| UI | drag/drop، chips، اعتبارسنجی سمت مرورگر، upload قبل از queue | تست UI contract + اسکرین‌شات واقعی |
| امنیت/دیسک | آپلود فقط admin+CSRF یا Bearer؛ رد 507 در دیسک کم؛ بکاپ شامل نمی‌شود | تست limits + backup exclusion |

**اعداد تست:** `pytest` → **۲۰۷ passed، ۱ skipped**؛ `node --test` → **۶ pass**.

**اثبات زنده (۷ نوامبر ۲۰۲۶):** دو تصویر مرجع (۵٬۶۹۳ بایت) آپلود شد و یک Job واقعی در **۶۳ ثانیه**
`completed` شد؛ `reference_count=2`، `thinking=high/verified=1`، خروجی در گالری ثبت و سپس پاک شد.

**محدودیت صادقانه:** این قابلیت «هر فایلی» را نمی‌پذیرد؛ فقط تصویر (PNG/JPEG/WebP) چون
مسیر تصویرسازی OpenAI ورودی متنی/PDF را به‌عنوان مرجع نمی‌پزدازد. سقف‌ها از جمع سه محدودیت
رسمی/فنی می‌آید و در Settings قابل تنظیم است، ولی بالاتر از سقف Gateway امن نیست.


## v0.9.1 — بازبینی عمیق جریان آپلود

کل مسیر از مرورگر تا Gateway دوباره بازبینی شد؛ ۹ نقص واقعی پیدا و رفع شد:

1. آپلود کل درخواست را در RAM نگه می‌داشت → استریم روی دیسک + هش تدریجی.
2. درخواست chunked بدون Content-Length از سقف هدر عبور می‌کرد → `411`.
3. مجوز پوشهٔ آپلود 0755 بود → 0700/0600.
4. نام‌های تکراری در multipart → نام امن یکتا با index.
5. لغو/حذف Job پوشهٔ upload را آزاد نمی‌کرد → آزادسازی در cancel/delete/unknown-delete.
6. Purge اکانت upload های ارجاع‌شده را باقی می‌گذاشت → پاک‌سازی.
7. `.incoming-*` نیمه‌کاره تا ۲۴h می‌ماند → sweep بعد از ۱h.
8. `meta.json` دست‌کاری‌شده می‌توانست path traversal بدهد → اعتبارسنجی نام فایل.
9. UI فایل‌های هم‌مشخصات را تکراری می‌دید / فوکوس drop zone نامرئی بود → اصلاح.

**تست:** ۹ تست جدید → **۲۰۷ passed، ۱ skipped**؛ ۶ Node test. اثبات زندهٔ v0.9.0 (۲ مرجع، ۶۳ ثانیه، High verified) پس از این refactor دوباره با یک Job واقعی تکرار شد.


## v0.10.0 — بهینه‌سازی جریان تصاویر مرجع

بازبینی عملکرد ۹ نقص قبلی را بست، اما یک گلوگاه بزرگ باقی مانده بود: وقتی مرجع متصل است،
ChatGPT اجازهٔ `fill()` نمی‌دهد و Gateway پرامپت را کاراکتر‌به‌کاراکتر تایپ می‌کند.

| اندازه‌گیری (پرامپت ۳٬۱۲۶ کاراکتری + ۱ مرجع) | قبل | بعد |
|---|---|---|
| تایپ در worker (از لاگ خود Gateway) | ۹۵٬۵۳۶ ms | **۷۵۷ ms** |
| درخواست Gateway | ۱۴۴.۹ s | **۷۴.۰ s** |
| Job از submit تا پایان | ۱۴۹.۸ s | **۷۸.۹ s** |

تغییرات:
1. پچ idempotent و fail-open در `hub/workers.py`: مسیر تایپ را با `keyboard.insertText`
   جایگزین می‌کند؛ اگر متن ننشیند، verification خود Gateway به تایپ کاراکتری برمی‌گردد.
2. Thumbnailهای ۹۶px در UI برای مراجع، به‌جای decode کامل ۱۰ تصویر ۱۶MP (JS heap ~۱MiB).
3. تست‌ها: patch idempotent/fail-open + قرارداد UI thumbnail. مجموع → **۲۰۷ passed، ۱ skipped**.

**تست‌های واقعی همین دور:** batch n=2 با مرجع (۲ تصویر، refs=1، High verified)، پرامپت
۳٬۱۲۶ کاراکتری با مرجع (قبل/بعد پچ)، و بررسی مرورگر با ۱۰ مرجع ۴MiB (همه thumbnail ۹۶px).

**محدودیت:** اعداد کل تحت تأثیر زمان متغیر مدل‌اند؛ فقط زمان تایپ از لاگ worker دقیق است.


## v0.11.0 — بهینه‌سازی دور دوم

| مورد | نتیجهٔ اندازه‌گیری |
|---|---|
| انتظار رندر | پچ adaptive در اجرای واقعی به سقف می‌خورد (تصویر در DOM قابل‌تشخیص نیست) → حذف شد؛ `render_wait_sec` اضافه شد (پیش‌فرض ۸، بازه ۳–۶۰) |
| تست زنده با ۵ ثانیه | Job مرجعی `completed` در **۵۳.۹۹s**؛ لاگ: `Waiting 5s` ثم `Canvas extraction successful` |
| کوچک‌سازی مرجع (opt-in) | ۲×PNG ۴.۱MiB → ۲×WebP **۱.۰MiB** (۸.۲→۲.۱MiB)؛ upload meta تأیید شد |
| پیش‌فرض | تیک optimize خاموش است؛ خاموش = ارسال byte-for-byte |
| تست‌ها | `render_wait_sec` (۸ پیش‌فرض، ۴۲۲ برای ۲ و ۷۰، ۵ مجاز) + قرارداد UI کوچک‌سازی |

**پیاده‌نشده (با دلیل):** multer diskStorage (ریسک ساختاری)، کتابخانهٔ مراجع (نیاز به retain/UI)،
fill-then-attach (سود حاشیه‌ای و ریسک React).

**یافتهٔ مهم خارج از این بهینه‌سازی:** ۱۵ Job `unknown` از تلاش‌های قبلی با مرجع وجود دارد
(خطای «ChatGPT page did not load» که Gateway آن را HTTP 500 می‌دهد). این خطا **قبل از ارسال**
رخ داده اما scheduler فعلی هر ۵۰۰ Gateway را `unknown` می‌کند؛ پیشنهاد: تشخیص `error_kind`
pre-submit و ثبت `failed` به‌جای `unknown` (تا اپراتور بتواند آگاهانه retry کند).


## v0.12.0 — طبقه‌بندی خطا، ابزار آشتی، بررسی پچ و جداسازی تست

| کار | شاهد |
|---|---|
| طبقه‌بندی 5xx از body | `page_load_failed`/`invalid_request`/`policy_violation`/`image_generation_failed` → failed؛ `timeout`/`server_error`/بدون kind → unknown؛ ۱۱ تست param |
| نمایش blocker | تست `login_blocker` در پیام Job |
| rate-limit درست | `error_kind` از سطح بالا خوانده می‌شود؛ تست ۴۲۹ → rate_limited + cooldown |
| resolve آزادکنندهٔ مرجع | تست: upload پس از resolve حذف می‌شود |
| `resolve_unknown.py` | فیلتر متن/سن/ids؛ dry-run پیش‌فرض؛ ۴ تست (۳ pure + یک resolve release) |
| doctor | چک marker در workspaceها + تطبیق RENDER_WAIT_SEC؛ در اجرای واقعی PASS (۲ workspace) |
| جداسازی تست | `GATEWAY_PORT_BASE` + conftest؛ کل تست‌ها با worker زنده: **۲۰۷ passed، ۱ skipped** |
| تمرین بکاپ/ریستور | ۲۸ فایل، ۵۰.۹۹MB، integrity ok، ۴۰ Job، ۲۴ گالری |
| دوام صف | Job در صف + upload پس از ری‌استارت پنل باقی ماند |

**هنوز نامعلوم‌های قبلی:** ۱۵ Job از دور قبل (قبل از این طبقه‌بندی) با پیام عمومی قدیمی
باقی مانده‌اند؛ ابزار لیست/آشتی آماده است ولی اجرای آن نیاز به تأیید اپراتور دارد.


## v0.13.0 — بازآرایی ماژول‌ها، CI و جداسازی پچ‌ها (P1–P5)

| مورد | قبل | بعد |
|---|---|---|
| `hub/workers.py` | ۱۴۶۳ خط | **۷۸۴ خط** (پچ‌ها منتقل شدند؛ lifecycle ماند) |
| `hub/scheduler.py` | ۷۳۹ خط | **۴۱۶ خط** (execution و errorها جدا) |
| فایل جدید | — | `execution.py` ۲۸۳ · `gateway_errors.py` ۸۲ · `gateway_patches.py` ۷۲۷ (شامل رشته‌های JS) |
| fixture تکراری تست | ۸ نسخه | **۱** در `conftest.py` + `helpers.py` |
| mock gateway | ۳ نسخه | **۱** (`helpers.fake_gateway`) |
| login در اسکریپت‌ها | ۳ نسخه | **۱** (`scripts/_panel.py`) |
| نسخه | ۳ literal | **۱** (`hub/version.py` از `package.json`) |
| `frontend/app.js` | ۵۶۷ خط | **۳۳۳** + `modules/studio.js` ۲۴۰ |
| `style.css` | ۲۹۱۰ خط تک‌فایل | `styles/base.css` ۲۰۴۱ + `styles/features.css` ۸۶۹؛ entry سازگاری با `@import` |
| رندر | همهٔ viewها هر ۷.۵s | فقط view فعال + fingerprint برای accounts/jobs/settings/analytics/operations |
| CI | نداشت | `.github/workflows/ci.yml` (static + full best-effort) |

**اعتبارسنجی:** ۲۰۷ passed، ۱ skipped · node ۶/۶ · browser smoke همهٔ ۸ view بدون exception ·
doctor PASS برای ۲ workspace و render cap · preview byte-identical · seal از clone.

**باقی‌ماندهٔ صادقانه:** `workers.py` هنوز lifecycle را دارد (۷۸۴ خط)؛ `gateway_patches.py`
بزرگ است چون رشته‌های JS در آن‌اند؛ `app.js` هنوز bootstrap/گالری/کنترل‌ها را دارد؛
CI روی GitHub runner هنوز اجرا نشده (فقط YAML و دستورها محلی اعتبارسنجی شده‌اند).


## v0.13.0 — بازآرایی ماژول‌ها، CI و جداسازی پچ‌ها (P1–P5)

| مورد | قبل | بعد |
|---|---|---|
| `hub/workers.py` | ۱۴۶۳ خط | **۷۸۴ خط** (پچ‌ها منتقل شدند؛ lifecycle ماند) |
| `hub/scheduler.py` | ۷۳۹ خط | **۴۱۶ خط** (execution و errorها جدا) |
| فایل جدید | — | `execution.py` ۲۸۳ · `gateway_errors.py` ۸۲ · `gateway_patches.py` ۷۲۷ (شامل رشته‌های JS) |
| fixture تکراری تست | ۸ نسخه | **۱** در `conftest.py` + `helpers.py` |
| mock gateway | ۳ نسخه | **۱** (`helpers.fake_gateway`) |
| login در اسکریپت‌ها | ۳ نسخه | **۱** (`scripts/_panel.py`) |
| نسخه | ۳ literal | **۱** (`hub/version.py` از `package.json`) |
| `frontend/app.js` | ۵۶۷ خط | **۳۳۳** + `modules/studio.js` ۲۴۰ |
| `style.css` | ۲۹۱۰ خط تک‌فایل | `styles/base.css` ۲۰۴۱ + `styles/features.css` ۸۶۹؛ entry سازگاری با `@import` |
| رندر | همهٔ viewها هر ۷.۵s | فقط view فعال + fingerprint برای accounts/jobs/settings/analytics/operations |
| CI | نداشت | `.github/workflows/ci.yml` (static + full best-effort) |

**اعتبارسنجی:** ۲۰۷ passed، ۱ skipped · node ۶/۶ · browser smoke همهٔ ۸ view بدون exception ·
doctor PASS برای ۲ workspace و render cap · preview byte-identical · seal از clone.

**باقی‌ماندهٔ صادقانه:** `workers.py` هنوز lifecycle را دارد (۷۸۴ خط)؛ `gateway_patches.py`
بزرگ است چون رشته‌های JS در آن‌اند؛ `app.js` هنوز bootstrap/گالری/کنترل‌ها را دارد؛
CI روی GitHub runner هنوز اجرا نشده (فقط YAML و دستورها محلی اعتبارسنجی شده‌اند).

## v0.13.1 — رفع دو ایراد CI

- scripts/doctor.py در مسیر Linux از subprocess استفاده می‌کرد اما import نداشت؛ CI (اولین اجرای واقعی روی Ubuntu) آن را گرفت. import اضافه شد.
- jobهای CI خود pytest را نصب نمی‌کردند (requirements فقط runtime است)؛ اکنون هر دو job pytest را نصب می‌کنند.
- 
uff check محلی: All checks passed.


## v0.14.0 — شکستن lifecycle، انتقال JS پچ‌ها، ماژول‌های فرانت و type-check

| مورد | قبل | بعد |
|---|---|---|
| `hub/workers.py` | ۷۸۴ خط | **۳۱۲** (diagnostics/status + re-export) |
| `hub/worker_process.py` | — | **۵۶۷** (ports/env/launch/stop/orphan/reclaim) |
| `hub/gateway_patches.py` | ۴۲۶ خط | **~۳۳۰**؛ JS تزریقی در `hub/patches/*.js` (۳۱۵ خط قابل‌review) |
| `frontend/app.js` | ۳۳۳ خط | **~۱۴ خط** entrypoint |
| ماژول‌های جدید فرانت | — | bootstrap ۱۵۸ · generate ۹۴ · operations ۸۷ · jobs_toolbar ۳۳ · gallery ۱۲ |
| type checking | هیچ | **mypy strict** برای `gateway_errors.py`, `version.py`, `effort.py` (۰ خطا) |
| CI full suite | continue-on-error | **required** (بدون continue-on-error) |

**اعتبارسنجی:** ۲۰۷ passed، ۱ skipped · node ۶/۶ · ruff همه پاس · mypy strict ۳ فایل پاس ·
browser smoke همهٔ ۸ view بدون exception · preview byte-identical · seal از clone.

**ریسک باقی‌مانده:** `worker_process.py` ۵۶۷ خط و `accounts.js` ۵۸۵ خط هنوز بزرگ‌اند؛
type-check فقط ماژول‌های pure را پوشش می‌دهد (ctx داینامیک عمداً خارج است)؛ 
تست patch گیت‌وی روی CI به‌خاطر نبود `vendor/` skip می‌شود.


## v0.15.0 — شکستن نهایی worker/accounts/views و گسترش type-check

| مورد | قبل | بعد |
|---|---|---|
| lifecycle | `worker_process.py` ۵۶۷ | **۴۲۸** + `worker_setup.py` ۱۷۸ (copy/env/command/display) |
| `workers.py` | ۳۱۲ | **۳۲۳** (فقط diagnostics + re-export) |
| `accounts.js` | ۵۸۵ | **۳۵۶** + `account_login.js` ۱۷۸ · `resolve_dialog.js` ۵۰ · `account_shared.js` ۱۸ |
| `views.js` | ۴۴۳ | **۲۹۳** + `analytics_view.js` ۹۵ · `operations_view.js` ۵۴ · `latest_view.js` ۲۶ |
| mypy strict | ۳ فایل | **۵ فایل** (`gateway_errors`, `version`, `effort`, `gateway`, `limits`) |
| CI | full-suite required | بدون تغییر؛ همچنان required |

**یافتهٔ واقعی در همین دور:** تبدیل `return await self.app(...)` به `await ...; return` در
`limits.py` باعث یک `return` زودهنگام در مسیر JSON شد و ۹۹ تست را شکست (middleware هیچ
پاسخی نمی‌داد). اصلاح شد؛ این نشان می‌دهد تست‌ها واقعاً مسیر ASGI را پوشش می‌دهند.

**اعتبارسنجی:** ۲۰۷ passed، ۱ skipped · node ۶/۶ · ruff پاس · mypy strict ۵ فایل پاس ·
browser smoke ۸ view بدون exception · preview byte-identical · seal از clone.


## v0.16.0 — سنجش، Soak، پوشش، e2e و قفل وابستگی

| مورد | نتیجه |
|---|---|
| **Soak** | `scripts/soak.py` با ۷ تست؛ اجرای کوتاه ۲ سیکل روی پنل زنده موفق؛ `login_issue` فقط worker آنلاین غیر-connected |
| **سنجش** | `docs/MEASUREMENTS_FA.md` + baseline JSON محلی (۲ اکانت، ۱ worker، ~۱.۵GB RAM)؛ روش ۱۰ اکانت با `--out` و معیار پذیرش ثبت شد؛ **هنوز ۱۰ اکانت واقعی اندازه‌گیری نشده** |
| **پوشش** | **۸۲٪** (۳۴۳۶ statement) با `--cov-fail-under=79` در CI؛ ضعیف‌ترین‌ها: `worker_process` ۵۷٪، `login` ۴۶٪، `execution` ۵۹٪ |
| **Browser e2e** | `tests/browser_smoke.mjs` + job `browser` در CI: ۸ view، صفر exception، chip مرجع، اسکرین‌شات artifact؛ روی پنل تازه لوکال سبز |
| **قفل وابستگی** | `requirements.lock` / `requirements-dev.lock` با hash و universal markers (uv)؛ نصب در venv تازه تست شد؛ `pip-audit` **بدون CVE** |
| **رفع امنیتی** | Pillow 12.3 دارای ۱۳ CVE بود؛ به 13.0.0 ارتقا و lock بازسازی شد |
| **تست‌ها** | **۲۰۷ passed، ۱ skipped** (از ۱۶۳)؛ ۲۱ تست جدید برای soak/worker/login |

**CI جدید:** static (ruff/mypy/compile/JS/node/icons/seal/audit/subset) + full (coverage gate) +
browser (Chrome action + panel تازه). همه required.

**ریسک‌های باقی‌مانده:** ۱۰ اکانت و ۴۸h واقعی هنوز اجرا نشده؛ login/worker_process پایین‌ترین
پوشش را دارند؛ نصب lock روی Linux در CI باید برای اولین بار تأیید شود (این نسخه).

## v0.17.0 — ضدضربه‌سازی soak/e2e/coverage/types

| مورد | قبل | بعد |
|---|---|---|
| **Soak** | اسکریپت ساده | resume-safe CSV (هدر تکراری نمی‌شود)، هشدار عدم‌دسترسی، سرویس `deploy/ninja-soak.service`، ۸ تست؛ ۴۸h واقعی هنوز اجرا نشده |
| **Coverage** | ۸۲.۰۷٪ / ۱۸۹ تست | **۸۴.۳۴٪ / ۲۰۲ تست**؛ گیت CI **۸۳٪** (روی clone تست vendor skip می‌شود) |
| **Flaky** | یک بار flake در unknown | تست unknown به مسیر اجرای مستقیم و deterministic بازنویسی شد |
| **Browser e2e** | فقط empty state | `scripts/seed_demo.py` + fake gateway واقعی: اکانت connected، ۱ Job موفق، گالری ۱ تصویر، ۱ Job unknown و **resolve واقعی از UI**؛ در CI اجرا می‌شود |
| **Types** | ۵ فایل | **۶ فایل** (`worker_setup.py` با Protocol و strict)؛ execution/accounts هنوز untyped |
| **Dedup** | fake gateway در tests | یک builder مشترک `scripts/fake_gateway.py` برای tests و seed |

**اعتبارسنجی:** ۲۰۷ passed، ۱ skipped · coverage 84.54٪ · mypy strict ۶ فایل · browser seeded
روی پنل تازه (۸ view، resolve، gallery، zero exception) · ruff/node/compileall · Pillow 13 ·
`pip-audit` پاک · seal 189 فایل (پس از commit).

**هنوز انجام نشده (بدون تعارف):** اجرای ۴۸ ساعته، اندازه‌گیری ۱۰ اکانت واقعی، type کردن
execution/worker_process/accounts، و اطمینان از سبز بودن اولین اجرای CI با lock/browser seed.

## v0.18.0 — سخت‌سازی P0–P7: چهار موج ممیزی دشمنانه و رفع

چهار موج موازیِ پیاده‌سازی/ممیزی روی خط تولید تصویر اجرا شد؛ نقشهٔ کامل و وضعیت هر فاز در
[HARDENING_PHASES_FA.md](docs/HARDENING_PHASES_FA.md) است.

### موج ۱ — هویت و یکپارچگی حساب
- `identity_state` برابر `mismatch`/`workspace_changed` حالا **گیت dispatch** است (Job در صف می‌ماند؛
  شمارندهٔ `accounts_identity_blocked` در `/api/health`). `verified` فقط با ایمیل موردانتظار معلوم؛
  رفرش هویت پس از auto-login میان‌اجرا در پس‌زمینه.
- جلوگیری از حساب تکراری (نام/ایمیل‌لیبل/ایمیل auto-login → 409)؛ `project_url` فقط
  `https://chatgpt.com/g/g-p-.../project`؛ purge، `overlay_originals` را هم پاک می‌کند.
- پاک‌سازی `overlay_originals` توسط maintenance (فقط Jobهای terminal قدیمی)؛ doctor مقدار زندهٔ
  `max_running_accounts`/`min_free_memory_mb` را از DB می‌خواند.

### موج ۲ — ایمنی اصلاح، رقابت‌ها و TOTP
- Quality Loop: fallback به Image Edit فقط برای شکست قطعی/بایت‌تکراری/partial/URL تکراری/`no_new_image`/
  `conversation_not_found`؛ timeout/۵۰۰ نامعلوم/هش نامعلوم → حفظ تصویر + `refine_uncertain` (هرگز تولید دوم).
- پچ‌های gateway: `refine_no_stale` واقعاً در چت reuse مؤثر شد؛ `reference_output_scope` متن چندنودی/
  مارک‌داون/emoji را می‌فهمد؛ تشخیص «Image generation failed» فقط روی نوبت assistant؛ خطاهای typed
  (`image_generation_failed`/`generation_failed`/`no_new_image`) در metrics و ۴۲۲.
- `queue_full` با ۴۲۹ → requeue بدون cooldown؛ کیفیت درخواست‌شدهٔ بی‌هندل/چندتصویری مستقل صریحاً
  `skipped`؛ ترکیب independent+quality_rounds با ۴۲۲؛ خطای Overlay → `partial`/`failed` نه `completed`.
- DELETE صف‌شده داخل `queue_guard` با rowcount (اگر dispatch برد → ۴۰۹ و آپلود حفظ)؛ resolve شرطی با
  `resolved_at IS NULL` (یک برنده/یک audit)؛ باگ مرز پنجرهٔ analytics رفع شد.
- TOTP ذخیره‌شده با ذخیرهٔ رمز پاک نمی‌شود (خالی = حفظ؛ `clear_totp` برای حذف)؛ فایل خراب صریح خطا.

### موج ۳ — UX صف/هویت، TOTP iframe، طبقه‌بندی و امنیت
- `queue_reason`/`queue_reason_text` سروری برای Jobهای صف‌شده + نمایش در Jobs؛ حساب identity-blocked در
  کارت/جزئیات مشخص؛ دکمهٔ تأیید هویت فقط با ایمیل تشخیص‌داده‌شده؛ خطاهای 409/422 خوانا و داخل فرم؛
  `refreshData` با `allSettled`؛ ۴۰۱ دیالوگ‌ها را می‌بندد.
- `totp-all-frames-v2`: ۶ فیلد سگمنتی داخل iframe + submit فریم مالک؛ `browser_launch_failed` قطعی؛
  راهنمای فارسی `login_blocker` (`session_blocker_hint`).
- فرزندان Chrome env تمیز می‌گیرند (بدون `API_KEY`/`CHATGPT_*`/`APP_SECRET`/`ADMIN_PASSWORD`/`AGENT_API_KEY`/
  `DATABASE_URL`)؛ لاگ URL فریم بدون query؛ ACL مالک‌محور ویندوز (`icacls`) برای `auto-login.json`؛
  throttle ورود ادمین با `Retry-After` و prune.

### موج ۴ — پایداری و عملیات
- `_settle_job` با تلاش محدود و fallback حداقلی؛ `_reap_stale_running` (Job `running` خارج از `active_jobs`
  بعد از ۱۲۰s → `unknown`، هرگز retry)؛ `collectHubGallery` با scroll و تطبیق تصویر اول؛ ready-image
  محافظه‌کار (بدون preview/A-B/Stop)؛ Overlay+Quality → `skipped`؛ `backup.py --exclude-credentials` +
  هشدار اسرار + مجوز آرشیو؛ هشدار `identity_blocked` در `watch.py`.

### شواهد تست و اجرا
- `python -m pytest -q` → **۴۱۵ passed، ۲ skipped** (skip دوم = تست مجوز POSIX روی ویندوز؛ اجرا با TEMP روی D:
  چون C: پر است).
- `node --test tests/frontend.test.mjs` → **۹ pass**؛ `node --check` همهٔ ماژول‌ها و پچ‌ها؛ ruff پاک؛
  `python scripts/doctor.py` → ۲۳ pass / ۲ warn / ۰ fail (warn: RAM میزبان و workerهای متوقف با پچ قدیمی).
- روی کپی vendor تازه: `apply_worker_patches` هر ۲۷ فایل JS را با `node --check` پاس کرد؛ markerها کامل‌اند.
- تست زندهٔ قبلی auto-login (ایمیل → Continue with password → رمز → TOTP → session) و انقضای نشست
  (جابه‌جایی `session.json` → بازیابی خودکار → `connected` → Job موفق) روی اکانت DeenRosamond ثبت شده است.

### محدودیت‌های صادقانه (تأییدنشده)
- **Soak ۲۴–۴۸ ساعته و ۱۰ اکانت واقعی اجرا نشده**؛ ابزار آماده است.
- تست‌های زندهٔ provider پس از موج‌های ۳/۴ تکرار نشده‌اند؛ بخشی از رفتارها (TOTP سگمنتی، collectHubGallery،
  ready-image) با DOM/داده‌های ساختگی تست شده‌اند نه UI واقعی ChatGPT.
- نمرهٔ Quality Loop برای `n>1` یک نمرهٔ batch است (per-image نیست).
- پچ‌های gateway مبتنی بر DOM غیررسمی‌اند (fail-open)؛ تغییر UI توسط OpenAI می‌تواند آن‌ها را بی‌اثر کند.
- TLS/احراز هویت پنل برای دسترسی عمومی خارج از محدوده است (فقط loopback/SSH tunnel).

## v0.18.1 — رفع باگ httpx.Timeout که مسیرهای ویرایش/Overlay/هش را بی‌صدا می‌شکست

آزمون زندهٔ پس از انتشار روی اکانت DeenRosamond یک باگ واقعی را آشکار کرد: `httpx.Timeout(read=…, connect=…)`
بدون مقدار پیش‌فرض یا هر چهار فیلد، در httpx 0.28 هنگام ساخت `ValueError` می‌دهد. چون این خطا داخل
`try/except`های «best-effort» گرفته می‌شد، خروجی «None» بی‌صدا بود:

- `hub/execution.py::_download_image_bytes` → هر Job با Overlay متن با «image download failed» شکست می‌خورد
  (هرچند صادقانه `failed` می‌شد، نه `completed` خاموش).
- `hub/execution.py::_image_digest` → همیشه None؛ در نتیجه پذیرش اصلاح Quality Loop همیشه «unverifiable»
  می‌شد و fallback به Image Edit هم عملاً هرگز تصویر اصلی را دانلود نمی‌کرد.
- `hub/gateway.py::request_edit` → همان `ValueError` هنگام ساخت کلاینت؛ مسیر ویرایش واقعی بی‌صدا None می‌داد.

**رفع:** هر سه به `httpx.Timeout(<default>, connect=…, write=…, pool=…)` تغییر کردند؛ تست رگرسیون
`tests/test_timeout_regression.py` با HTTP server محلی (بدون mock) هر سه مسیر را واقعاً صدا می‌زند:
دانلود بایت تصویر، هش sha256، POST واقعی `/v1/images/edits` و `_edit_refinement` کامل.

**شواهد زنده پس از رفع (v0.18.1، اکانت DeenRosamond، پنل 8081، تنها پنل فعال):**

| آزمون | نتیجه |
|---|---|
| Job معمولی `7f6d1269…` (۱ تصویر، بدون Overlay/Quality) | `completed` در ۵۲ ثانیه، `image_count=1` |
| Job ترکیبی Overlay + Quality `7029d142…` | `completed` در ۴۳ ثانیه؛ `quality_verdict=skipped` با `quality_meta` صریح؛ `overlay_originals/<job>/original-1.bin` (۱٬۵۱۸٬۴۶۳ بایت، sha `7e81436e…`) با تصویر نهایی ذخیره‌شده (۸۵۶٬۵۰۶ بایت، sha `d29f1550…`) متفاوت است → متن روی تصویر واقعاً رندر شد |
| auto-login پس از restart worker (نشست `unverified` → `connected`) | خودکار در <۳۰ ثانیه، بدون دخالت |
| Job اولیه روی worker خراب‌شده (نشست out) | پس از ۷۲۰s خواندن به `unknown` رفت («Response lost after request submission…») — بدون auto-retry؛ سپس restart worker سالم شد |

**درس عملی:** هر مسیر «best-effort» که خطای برنامه‌نویسی (نه خطای شبکه) را می‌بلعد باید تست بدون mock داشته باشد؛
`_download_image_bytes`, `_image_digest`, `request_edit` قبلاً فقط با mock تست شده بودند.

**تست‌ها:** `python -m pytest -q` → **۴۳۳ passed، ۲ skipped** (TEMP روی D:)؛ ruff/node/preview/seal پس از کامیت.

## v0.18.2 — تأیید زندهٔ Quality Loop: بررسی کار می‌کند، اصلاح same-chat با پاسخ متنی مدل گیر می‌کرد؛ fast-fail ایمن به Edit

پس از رفع باگ `httpx.Timeout` (v0.18.1)، دو Job زندهٔ Quality Loop (روی اکانت متصل، `quality_rounds=1`) اجرا شد:

| Job | بررسی | اصلاح same-chat | نتیجه |
|---|---|---|---|
| `ec33f753…` | نمرهٔ ۵، `fix` (رویین تستیِ جامانده در override) | درخواست بازتولید با `conversation_url` همان چت؛ مدل به‌جای تصویر متن فرستاد → گیت‌وی ۳۰۴s صبر کرد و ۵۰۴ داد | `completed` با تصویر اصلی؛ `refine_uncertain=true`، `refined=false`، `attempts=0` — **بدون تولید دوم** |
| `845ae1d2…` | نمرهٔ ۷، `fix` (رویین پیش‌فرض؛ نقد درست متن فارسی و عدد ۱۰) | همان اتفاق: «Please upload the previously generated banner so I can correct the Persian text» → ۵۰۴ پس از ۲۴۰s | `completed` با تصویر اصلی؛ `refine_uncertain=true` — **بدون تولید دوم** |

یافته‌ها:
1. **بازبینی Quality Loop زنده سالم است** (همان چت، خروجی JSON سخت‌گیرانه، نقد متن/عدد).
2. **پاسخ متنی مدل به درخواست اصلاح در چت reuse یک «هیچ تصویر جدیدی تولید نشد» قطعی است، نه timeout نامعلوم.** رفتار fail-safe موجود (حفظ تصویر اصلی + `refine_uncertain`) درست بود اما fallback واقعی Image Edit را می‌بست و ۲۴۰–۳۰۴ ثانیه هدر می‌داد.
3. **پچ جدید `ninja:refine-text-reply-fastfail`** (در `_patch_refine_text_reply_fastfail`): فقط در چت دارای تصویر قبلی (`previousImageIds/previousLargeImages` ناتهی)، اگر آخرین نوبت assistant **جدیداً** درخواست آپلود تصویر کند («please upload the previously generated banner…» / «I can't see the image…» / «I need the original image to…»)، `imageOutcomePredicate` مقدار `text_reply` برمی‌گرداند و مسیر آن را به ۴۲۲ `no_new_image` (خطای قطعی از قبل شناخته‌شدهٔ Hub) نقشه می‌کند. نتیجه: `_apply_quality_gate` بی‌درنگ fallback واقعی Edit را مجاز می‌داند.
4. **بدون تأثیر روی تولید معمولی:** در چت تازه (`previousImageIds` خالی) یا درخواست قدیمی (در tail قبلی موجود) هرگز فعال نمی‌شود; صرفاً reuse با تصویر موجود. idempotent/upgrade-aware (روی کپی worker موجود اعمال و `node --check` شد)؛ fail-open با anchor drift.
5. **محدودیت تست:** تست‌های واحد/Node با DOM ساختگی این predicate و نقشهٔ خطا را پوشش می‌دهند. تأیید زندهٔ نهاییِ «اصلاح واقعی از مسیر Edit» **در این گزارش نیست** چون از این لحظه (به دستور کاربر) استفاده از اکانت‌های فعلی که پلن‌شان Free است متوقف شده تا اکانت مجاز مشخص شود. پیش‌نیازهای مسیر Edit (دانلود تصویر، POST `/v1/images/edits`، `_edit_refinement`) در `tests/test_timeout_regression.py` با HTTP server محلی و بدون mock تأیید شده‌اند.
6. **درخت/تست:** `python -m pytest -q` → **۴۳۷ passed، ۲ skipped**؛ `node --test` ۹/۹؛ ruff/node --check پاک؛ `doctor` طبق انتظار برای workerهای متوقف هشدار marker می‌دهد و روی workerهای تازه‌شروع‌شده همهٔ markerها (از جمله `refine_text_reply`) اعمال می‌شود.

> وضعیت اپراتوری: در پاسخ به هشدار کاربر دربارهٔ اکانت‌های «فری‌شده»، همهٔ workerها Stopped، `dispatch_enabled=0` برای هر ۴ حساب و `dispatch_paused=true` سراسری شد؛ هیچ Job زنده‌ای تا مشخص‌شدن اکانت‌های مجاز اجرا نمی‌شود.

## v0.19.0 — فقط اکانت غیرفری؛ حذف خودکار فری‌ها، اعلان مالک، انتخاب ورک‌اسپیس شخصی و لاگین مقاوم

### چه چیزی ساخته شد

- **گیت پلن در dispatch:** فقط اکانتی که پلن **paid تأییدشده** دارد (Plus/Pro/Business/Team/Enterprise و
  `is_free` نبودن) می‌تواند Job بگیرد. `plan_status` در API اکانت‌ها، `accounts_paid`/`no_paid_accounts` در
  `/api/health` و دلایل صف `plan_free`/`plan_unverified` اضافه شد. اکانت‌های Free/Guest و آن‌هایی که پلن‌شان
  تأیید نشده هرگز dispatch/wake نمی‌شوند.
- **حذف خودکار اکانت‌های فری:** `hub/plan_policy.py` هر ~۱۵ ثانیه sweep می‌کند؛ اکانتی که snapshot پلن آن
  **Free تأییدشده** است (نیازمند اثبات signed-in: `signed_in` یا `session_expires`؛ خوانش logged-out هرگز
  باعث حذف نمی‌شود) حذف می‌شود: Jobهای queued آن `canceled`، worker متوقف، `auto-login.json` و پوشهٔ worker
  پاک، ردیف اکانت حذف؛ **تاریخچهٔ Jobها و تصاویر گالری حفظ می‌شود** و در جدول Jobs «Deleted account» نمایش
  داده می‌شود. اگر Jobی روی آن در حال اجرا باشد حذف تا پایان آن به تعویق می‌افتد. حذف دستی «Delete forever»
  رفتار قبلی (حذف کامل تاریخچه) را دارد.
- **اعلان مالک:** جدول `owner_notices` + API ادمین (`GET /api/notices`, `POST /api/notices/{id}/ack`,
  `POST /api/notices/ack-all`) + بنر `#ownerNotice` در همهٔ ویوها (`frontend/modules/notices_ui.js`).
  هنگام حذف خودکار، notice `free_accounts_removed` («اکانت‌های فری حذف شدند: …») و وقتی هیچ اکانت paid
  نماند notice `no_paid_accounts` («هیچ اکانت قابل‌استفاده‌ای نداریم …») ساخته می‌شود؛ با تأیید یک اکانت
  paid، notice دوم خودکار acknowledge می‌شود. `notices_unread` در `/api/health`.
- **پلن فقط از خوانش signed-in:** `parse_entitlement` اگر `session.user`/e-mail واقعی نباشد `signed_in=false`
  می‌دهد و `plan_snapshot` دیگر خوانش مهمان (logged-out guest) را ذخیره نمی‌کند. صفحهٔ Settings پلن
  workspace فعلی را نشان می‌دهد؛ regex قدیمی به‌خاطر خط توضیحی («Plan / The plan for your current workspace /
  Plus») پلن را نمی‌خواند و fallback ایمیل هم به‌خاطر نبود capture group استثنا می‌داد — هر دو رفع شدند
  (`plans.parse_settings`).
- **انتخاب ورک‌اسپیس شخصی (`ninja:workspace-choose`):** اکانت‌های چندورک‌اسپیسی بعد از TOTP روی
  `auth.openai.com/workspace` («Choose a workspace») می‌ایستند؛ auto-login قبلاً با blocker ناشناس در
  chat-ready شکست می‌خورد. پچ جدید ورودی Personal/عادی را (چندزبانه؛ با fallback فقط وقتی یک گزینهٔ
  غیر-business واضح باشد) کلیک می‌کند و هرگز business را حدس نمی‌زند؛ در نبود گزینهٔ شخصی blocker
  `workspace_choice_required` (در `LOGIN_BLOCKERS` + metrics + راهنمای فارسی) گزارش می‌شود.
- **بازیابی لاگین وقتی `/auth/login` خالی می‌ماند (`ninja:login-modal-fallback`):** صفحهٔ مستقیم
  `/auth/login` گاهی فقط پوستهٔ خالی برمی‌گرداند؛ auto-login حالا از صفحهٔ اصلی → دکمهٔ «Log in» → مودال
  ایمیل (selector با placeholder/aria-label) و دکمهٔ دقیق «Continue» استفاده می‌کند.
- **تصاویر در چت عادی، نه Work:** همان مسیر قبلی «forced Chat» در UI adapter هنگام تولید گزارش شد؛
  اکانت جدید `project_url` ندارد و ورک‌اسپیس `personal` است.
- **پیکربندی تست:** `[tool.pytest.ini_options] testpaths=["tests"]` تا pytest هرگز داخل `data/` (پروفایل‌های
  قفل‌شدهٔ Chrome) را جمع‌آوری نکند.
- **تم Darkroom (کار هم‌زمان UX):** فونت‌های Public Sans/Big Shoulders/IBM Plex Mono، `darkroom.css` و
  بازطراحی index/preview نیز در همین درخت بود و همراه این انتشار commit شد.

### شواهد زنده (2026-12-17، اکانت جدید Thomas Plus، پنل 8081)

- اکانت Plus جدید («Thomas Plus») با auto-login (رمز + TOTP) اضافه شد؛ auto-login خودکار:
  ایمیل → «Continue with password» → رمز → TOTP → **Workspace chooser** → گزینهٔ «H Personal account HCY»
  انتخاب شد → chat ready → Session saved.
- پلن: entitlement شخصی guest بود اما Settings نشان داد `Plan | The plan for your current workspace | Plus`
  و `workspaceId=personal` → پس از رفع regex: `plan=plus`، `plan_status=paid`، `identity_state=verified`،
  `identity_workspace=personal`، `identity_email` مطابق ایمیل ثبت‌شدهٔ اکانت (ایمیل واقعی در گزارش‌های عمومی درج نمی‌شود).
- Job زنده `fa5e3772-b26d-40cd-9e30-e44b876e019e` (چت عادی، بدون پروژه): `completed` در ۵۹ ثانیه؛ تصویر
  ۱۲۵۴×۱۲۵۴ PNG (۸۱۶٬۵۷۶ بایت) ذخیره و مشاهده شد (مثلث سبز روی سفید)؛ `thinking_requested=high`،
  `thinking_applied=high`، `thinking_verified=1`؛ در لاگ: `Chat/Work switcher: forced Chat (workActive=false…)`.
- حذف خودکار: Main و DeenRosamond (Free تأییدشده) توسط sweep حذف شدند؛ تاریخچه و تصاویرشان حفظ شد
  (`completed` 348 و …)؛ «یییی» و «Ninja Hop - Secondary» (Free قدیمی بدون اثبات signed-in / پلن نامشخص)
  دستی حذف شدند. پس از تأیید Thomas، `accounts_paid=1`، `no_paid_accounts=false` و notice
  `no_paid_accounts` خودکار acknowledge شد؛ فقط notice «free_accounts_removed» برای مالک باز ماند.
- base URL و Jobها روی چت عادی `/c/<uuid>` بودند (conversation_id ثبت شد).

### تست‌ها

- `python -m pytest -q` → **۴۵۹ passed، ۲ skipped** (پس از رفع vendor ناقص؛ ۳ تست gateway که به‌خاطر
  `browser.js` پچ‌شده در بازسازی موقت vendor خطا می‌دادند دوباره سبز شدند). جزئیات در کامیت.
- `node --test tests/frontend.test.mjs` → **۲۶ passed** (شامل تست جدید بنر اعلان مالک).
- `ruff`، `node --check`، `preview/build.py` و parity پاک؛ `doctor` طبق انتظار برای workerهای متوقف هشدار
  marker می‌دهد.
- **مرتبط با محدودیت‌ها:** `unknown`های قدیمی (۱۰۲) هنوز حل‌نشده‌اند؛ DMS/…؛ soak ۲۴–۴۸ ساعته همچنان
  انجام نشده؛ C: میزبان در طول کار پر شد و با پاک‌سازی کش‌های موقت (Temp/npm/SoftwareDistribution) به
  ~۱٫۶GB آزاد رسید.

## v0.20.0 — سه فاز سخت‌گیرانه: زیرساخت/اعتماد، ایمنی و تأیید زنده، ممیزی و انتشار

### فاز ۱ — زیرساخت و زنجیرهٔ اعتماد
- **فضای دیسک:** `C:` از **۰٫۴۲GB آزاد** به **~۲۰٫۵GB** رسید: انتقال `.cache/huggingface` (۸٫۳۶GB) و
  `.cache/codex-runtimes` (۱٫۴۳GB) به `D:\AAA\caches` با junction (داده دست‌نخورده و در دسترس)، پاک‌سازی
  کش‌های Chrome در ۳۳ پروفایل (~۹٫۲GB)، Temp/Windows Update/CrashDumps/WER/logs. (Chrome کاربر با
  مرور دوباره کش می‌سازد؛ پایش دوره‌ای لازم است؛ در طول اجرای تست‌ها افت موقت دیده شد و دوباره به ~۲۰GB رسید.)
- **اعتبار vendor:** نسخهٔ vendor با **upstream tag `v2.16.11` (commit `40dca726992f3d2d91cef175620e4c4c52f3a63f`)**
  مقایسه شد: `package.json`/`package-lock.json` و همهٔ ۲۷ فایل `src` بایت‌به‌بایت یکسان‌اند **به‌جز یک هات‌فیکس
  محلی در `src/chatgpt.js`** (`inUserTurn` تصاویر آپلودی/مرجع را خروجی تولیدشده حساب نمی‌کند؛ diff در
  `vendor/LOCAL_PATCH_chatgpt_inUserTurn.diff`). `vendor/PINNED_COMMIT.txt` نوشته شد؛ `doctor` اکنون
  `[PASS] gateway revision` دارد (۲۴ pass، فقط هشدار RAM محیطی).
- `node_modules` با `npm ci --ignore-scripts` از lock روی `D:` نصب شد (کش/تمپ روی `D:`).

### فاز ۲ — ایمنی و تأیید زنده
- **حادثهٔ واقعی و رفع آن (بحرانی):** در `2026-12-17T20:46:10Z` حساب Plus («Thomas Plus») به‌اشتباه
  توسط sweep حذف شد. علت: entitlement شخصی این حساب `guest/Free` برمی‌گرداند در حالی که Settings پلن
  workspace را `Plus` نشان می‌دهد؛ وقتی probe صفحهٔ Settings در همان لحظه ناموفق/ناقص بود، `plan_snapshot`
  فقط snapshot «Free» را ذخیره کرد و sweep آن را Free تأییدشده گرفت. یک حلقهٔ idle-reap/restart هم
  (supervisor حساب‌های `idle_stopped` را دوباره استارت می‌کرد) باعث probeهای مکرر می‌شد.
  **رفع قطعی:** (۱) `free_confirmed` فقط با **Settings-confirmed** (`settings_confirmed`) + تازه (<۲۴h) +
  signed-in؛ entitlement-only هرگز حذف نمی‌کند؛ (۲) `plan_snapshot` صفحهٔ Settings را ۲ بار retry می‌کند و اگر
  entitlement Free گفت ولی Settings خوانده نشد، `None` برمی‌گرداند (snapshot قبلی دست‌نخورده)؛
  (۳) `_supervise_workers` حساب‌های `idle_stopped` را ری‌استارت نمی‌کند. تست رگرسیون: `test_plan_policy`
  (Settings-confirmed fresh/free/stale/retry) و `test_idle_supervision`. **حساب با همان id و تاریخچه
  بازیابی شد** (Job `fa5e3772` همچنان متصل)، auto-login دوباره اجرا شد و plan/identity/workspace
  (plus/verified/personal) تأیید شد؛ noticeهای گمراه‌کننده acknowledge شدند.
- **TTL پلن (۲۴ ساعت):** snapshot قدیمی‌تر از ۲۴h برای dispatch نامعتبر است (`plan_stale`،
  `accounts_plan_stale` در health، `plan_stale` در API اکانت)؛ Free کهنه هرگز باعث حذف نمی‌شود.
- **چرخهٔ انقضای نشست (زنده):** `auth/session.json` کنار گذاشته و worker ری‌استارت شد؛ Auto-login کامل و
  خودکار: ایمیل → Continue with password → رمز → TOTP → **Workspace chooser → Personal account** →
  chat ready → Session saved؛ در **۷۲ ثانیه** `connected` و plan=paid؛ بدون دخالت اپراتور. (fallback مودال
  وقتی `/auth/login` خالی باشد هنوز فقط unit/JS تست شده و در این چرخه لازم نشد.)
- **Quality Loop زنده:** دو Job با آستانهٔ ۱۰ ← بازبینی ۱۰/۱۰ (`pass`، ۷۱–۷۲s) بدون اصلاح؛ سپس با rubric
  تزریقی موقت (بعداً reset به پیش‌فرض) verdict=`fix` → بازتولید same-chat در ۹۳s موفق → بازبینی دوم ۶۴s →
  `attempts=1`، `refine_method=same_chat`، `refined=false` (نمرهٔ تزریقی ثابت بود؛ تصویر اصلی حفظ شد).
  یعنی مسیر «بازبینی + اصلاح same-chat + بازبینی مجدد» زنده کار می‌کند؛ مسیر fast-fail متن→Edit در این تست
  trigger نشد و همچنان فقط unit/Node تست‌شده است.
- **`scripts/selftest.py`:** چک read-only آمادگی زنده (پلن paid+تازه، session متصل برای worker آنلاین،
  نبود identity block، حساب قابل‌استفاده، noticeها، gallery). اجرای زنده: **۱۴ PASS، ۱ WARN (۱۰۲ unknown)،
  ۰ FAIL**. تست: ۱۰ تست.

### فاز ۳ — ممیزی، مرورگر و انتشار
- **Browser smoke + axe روی پنل زنده:** هر ۸ ویو رندر شدند، layout در `1440×900` و `390×844` سالم،
  **axe: ۰ تخلف** در ۸ ویو + overlayها، ۸۷۵ عنصر بررسی‌شده با ۰ overlap، ۰ exception؛ اسکرین‌شات ذخیره شد.
  (پریست تستی ساخته‌شده توسط smoke در DB باقی نماند.)
- **`scripts/audit_integrity.py` (read-only):** روی دادهٔ زنده **۱۰ PASS، ۲ WARN، ۰ FAIL**:
  ۵۶۳ Job تاریخی متعلق به اکانت‌های حذف‌شده (طبق سیاست حفظ تاریخچه؛ «Deleted account»)، ۱۰۲ unknown
  حل‌نشده (قدیمی‌ترین ۳۸ روز)؛ همهٔ فایل‌های گالری موجود، بدون job_images یتیم، بدون فایل گالری بی‌ارجاع،
  overlay/uploads تمیز، پورت/نام اکانت‌ها یکتا. تست: ۸ تست.
- **تست/پوشش/انتشار:** `pytest -q --cov=hub --cov-fail-under=83` → **۴۸۲ passed، ۲ skipped**،
  coverage **۸۶٫۷۸٪** (گیت ۸۳٪)؛ Node **۲۶/۲۶**؛ ruff پاک؛ `doctor` ۲۴ pass / ۱ warn؛ seal جدید؛
  نسخه `0.20.0`، commit و push به `main`.

### بازنمره‌دهی (همان وزن‌ها، سخت‌گیرانه)
نمرهٔ کلی **۷٫۹/۱۰** (قبلی: ۷٫۲). جزئیات: زیرساخت/عملیات ۵٫۵→۸٫۰؛ قابلیت اطمینان ۷٫۵→۸٫۰؛
سیاست پلن ۸٫۰→۸٫۵؛ لاگین خودکار ۶٫۵→۷٫۵؛ تست/CI ۸٫۰→۸٫۵؛ UX ۷٫۵→۸٫۰؛ خروجی/Quality ۷٫۰→۷٫۵؛
امنیت ۷٫۰→۷٫۲؛ ظرفیت/مقیاس ۴٫۵→۵٫۰ (همچنان ۱ اکانت فعال، بدون soak ۲۴–۴۸h). نمرهٔ «SLA تولید ۱۰ اکانتی»
هنوز ~۶٫۰ است.

### باقی‌ماندهٔ صادقانه
- soak ۲۴–۴۸ ساعته اجرا نشد؛ فقط چند Job زنده و یک چرخهٔ انقضا.
- ۱۰۲ Job `unknown` قدیمی حل‌نشده؛ ۵۶۳ Job تاریخچهٔ اکانت‌های حذف‌شده با `account_id` معلق (طبق طراحی،
  ولی FK غیرفعال است).
- فقط یک اکانت Plus؛ افزونگی/مقیاس ۱۰ اکانتی آزموده نشد؛ RAM میزبان باریک است (~۱٫۴–۲٫۱GB آزاد).
- مسیر fast-fail «پاسخ متنی → Edit» و fallback مودال لاگین هنوز در تست زنده trigger نشده‌اند.
- `C:` توسط Chrome کاربر دوباره پر می‌شود؛ نیاز به پایش/تمیزکاری دوره‌ای.
- `pip-audit`/CI گیت‌هاب در این دور اجرا/مشاهده نشد.

## v0.21.0 — تثبیت CI (pin دروازه + seed پلن paid)، بک‌لاگ ۱۰۲ unknown، صفحه‌بندی ابزار و شروع soak

### یافته‌ها (2026-12-18)
- remote `main` با کار هم‌زمان UX جلو رفته بود (`07aa7fb` سپس `f34983d`)؛ local fast-forward شد.
- `vendor/` محلی خالی بود و پنل `gateway_installed=false`؛ vendor **pristine** از tag `v2.16.11`
  (commit `40dca726992f3d2d91cef175620e4c4c52f3a63f`) با `npm ci` (۱۲۴ پکیج) بازنصب شد؛
  `doctor` → `[PASS] gateway revision` و تنها هشدار RAM میزبان؛ ۲۸/۲۸ پچ روی درخت پاک اعمال می‌شوند
  و ۱۷/۱۷ patch tests سبزند. ویرایش محلی قبلی `chatgpt.js` (از v0.20) دیگر در vendor نیست و رفتار
  مالکیت خروجی از `ninja:reference-output-scope` می‌آید.
- **هر دو run از CI نسخهٔ v0.20.0 قرمز بود:**
  * `full-suite`: `prepare_gateway.py` شاخهٔ `main` بالا (2.18.0، `a15c8cc`) را clone می‌کرد؛ چهار
    anchor پچ (`refine_no_stale`، `reference_output_scope`، `single_image_turn`، `ready_image`) در
    2.17/2.18 تغییر کرده بودند → **۱۴ تست fail**.
  * `browser`: `seed_demo.py` اکانت با پلن `unknown` می‌ساخت و fake gateway به `/login/plan` و
    `/login/settings` پاسخ generic `{"ok":true}` می‌داد؛ گیت واقعی «فقط paid» هیچ Jobی dispatch نمی‌کرد
    → seed در ۹۰ ثانیه timeout می‌خورد.

### فاز A — زنجیرهٔ تأمین دروازه (pin + نصب قابل‌تکرار)
- `scripts/prepare_gateway.py`: `PINNED_TAG = "v2.16.11"`، `PINNED_COMMIT = "40dca726992f3d2d91cef175620e4c4c52f3a63f"`؛
  clone با `--branch v2.16.11 --depth 1` و **تأیید sha** (عدم تطابق → پاک‌سازی و abort)؛ tarball
  fallback دقیقاً از commit؛ `--revision`/`GATEWAY_REVISION` برای ارتقای آگاهانه؛ `_exe()` برای
  resolve کردن `npm`/`npx` روی ویندوز (رفع `FileNotFoundError`).
- تست‌ها: `tests/test_gateway_pin.py` (۵ تست: ثابت‌ها، tarball pin، نصب tag + تأیید commit، override،
  mismatch abort).
- نتیجه: `vendor/PINNED_COMMIT.txt = 40dca726…`؛ doctor فقط هشدار RAM؛ patch tests ۱۷/۱۷.

### فاز B — seed مرورگر CI با پلن paid واقعی
- `scripts/fake_gateway.py`: پاسخ `/login/plan` (entitlement `chatgptplusplan` + session user) و
  `/login/settings` (صفحهٔ Settings با Plan/Plus و workspaceId=personal).
- `scripts/seed_demo.py`: اکانت با `email_label=demo@example.test`؛ پس از online/connected،
  `GET /api/accounts/{id}/plan` صدا زده می‌شود و `plan_status == "paid"` assert می‌شود؛ سپس Jobها.
- تأیید زندهٔ محلی: پنل تازهٔ موقت (DATA_DIR جدا، پورت 8097، fake vendor) + `seed_demo.py` →
  `plan: plus/paid`، `ok_job: completed (1 image)`، `unknown_job: unknown`، exit 0.
- تست‌ها: `tests/test_ci_seed.py` (۳ تست: پاسخ probeها، مسیر unknown→probe→paid→Job کامل،
  شمارنده‌های health).

### فاز C — بک‌لاگ unknown، صفحه‌بندی ابزار، soak و انتشار
- **باگ ابزار:** `resolve_unknown.py` فقط `panel.jobs(limit=200)` می‌گرفت؛ از ۱۰۲ unknown حل‌نشده فقط
  ۳۶ مورد (۲۰۰ ردیف جدید) دیده می‌شد و ۶۶ مورد قدیمی‌تر پشت صفحه پنهان بود.
  رفع: `/api/jobs` حالا `limit` (۱..۲۰۰)، `offset` و فیلتر `status` اعتبارسنجی‌شده دارد؛
  `resolve_unknown.py` همهٔ صفحه‌های `status=unknown` را می‌پیماید (dedupe)؛ `selftest.py` برای
  هشدار اقدام اپراتور `unresolved_unknown` را می‌شمارد (نه کل `unknown` تاریخی).
  تست‌ها: `tests/test_unknown_backlog.py` (۵ تست).
- **پاک‌سازی بک‌لاگ:** ۱۰۲ Job `unknown` (همگی متعلق به دو اکانت Free حذف‌شده؛ ۶۹+۳۳) با
  `resolve_unknown.py --resolution abandoned --note "Historical job of a removed Free account; outcome
  not verifiable (audited backlog cleanup 2026-12-18)" --yes` یک‌بار و audit‌شده reconcile شدند
  (۳۶ + ۶۶). هیچ‌چیز upstream دوباره ارسال نشد؛ تصاویر گالری حفظ شد؛ طبق invariant وضعیت `unknown`
  بازنویسی نشد. الان `unresolved_unknown=0` و `unknown=102` تاریخی است.
- **soak ۲۴ ساعته (در حال اجرا):** `scripts/soak.py --hours 24 --interval 300 --submit --yes --jobs 3
  --out data/soak/soak.csv --summary data/soak/summary.json` به‌صورت detached (PID 48588).
  سه Job probe (`f6ea173f`، `85a3e54e`، `f0535257`) همگی `completed` با ۱ تصویر؛ CSV در
  `data/soak/soak.csv` هر ۵ دقیقه یک ردیف می‌گیرد. **در زمان گزارش کامل نشده** (۲۴h لازم است).
- **وضعیت زنده:** پنل با کد جدید و vendor pin‌شده بالا؛ worker پس از restart در ۱۵ ثانیه `connected`؛
  `gateway_installed=true`؛ `plan=paid`؛ `unresolved_unknown=0`.
  * `selftest.py`: **۱۵ PASS، ۰ WARN، ۰ FAIL**.
  * `audit_integrity.py`: **۱۱ PASS، ۱ WARN (فقط ۵۶۳ Job تاریخچهٔ اکانت‌های حذف‌شده)، ۰ FAIL**.
- **تست/پوشش/انتشار:** `495 passed, 2 skipped`، coverage **86.94٪** (گیت ۸۳٪)؛ ۱۳ تست جدید
  (۵ pin + ۳ CI seed + ۵ بک‌لاگ/صفحه‌بندی) از ۴۸۲ → ۴۹۵؛ ruff پاک؛ seal جدید؛ نسخه `0.21.0`؛
  commit و push به `main`.

### نکات صادقانه
- **CI این commit: سبز شد** — هر سه job (`static`، `full-suite` با coverage gate، `browser` با seed پلن paid) روی `1becc65` موفق شدند (run `50183969145`).
- soak ۲۴h کامل نشده؛ فقط سه probe واقعی (هر سه موفق) تا این لحظه اجرا شده و مانیتور در حال نوشتن CSV است.
- در اجرای اول full-suite بعد از تغییرات، یک تست (`test_in_memory_sqlite_is_usable`) به‌صورت گذرا زیر
  بار fail شد؛ به‌تنهایی pass است و اجرای کامل نهایی (همین اعداد) سبز شد — به‌عنوان نوسان منابع میزبان
  ثبت می‌شود.
- RAM میزبان همچنان هشدار محیطی doctor است؛ فقط یک اکانت Plus فعال است (مقیاس ۱۰ اکانتی آزموده نشده).
- تاریخچهٔ ۵۶۳ Job اکانت‌های حذف‌شده طبق سیاست حفظ می‌شود (WARN عمدی audit).

### بازنمره‌دهی صادقانه پس از v0.21.0 (همان وزن‌ها)
نمرهٔ کلی: **۸٫۱ / ۱۰** (قبلی ۷٫۹؛ از ۷٫۲ در آغاز روز). تغییرات: تست/CI ۸٫۵→۹٫۰ (CI سبز برای اولین‌بار پس از v0.19؛ ۴۹۵ تست/۸۶٫۹۴٪؛ seed مرورگر با گیت واقعی پلن)،
زیرساخت/عملیات ۸٫۰→۸٫۵ (vendor pristine pin‌شده + تأیید commit در نصب؛ doctor فقط RAM؛ soak آغاز شد)،
قابلیت اطمینان ۸٫۰→۸٫۲ (صفحه‌بندی unknown + بک‌لاگ ۰ + CI green)، سیاست پلن ۸٫۵→۸٫۷ (مسیر probe پلن در CI تست شد)،
لاگین خودکار ۷٫۵→۷٫۷، ظرفیت/مقیاس ۵٫۰→۵٫۳ (۳ probe موفق + soak در حال اجرا؛ هنوز ۱ اکانت)، خروجی ۷٫۵→۷٫۶،
امنیت ۷٫۲ (بی‌تغییر)، UX ۸٫۰ (بی‌تغییر)، مستندات ۹٫۰. نمرهٔ «SLA تولید ۱۰ اکانتی» هنوز ~۶٫۱ است (تک‌اکانت، RAM میزبان، soak ناتمام).

## v0.21.1 — صداقت soak: رصد gap خواب میزبان، میان‌دورهٔ ۲۴h و UX فاز ۵ (کار هم‌زمان)

### UX فاز ۵ (commit `536b3f4` — session هم‌زمان)
- RTL واقعی فارسی (`html[dir="rtl"]`، آینه‌کردن sidebar/کارت‌ها/جدول‌ها)، More sheet موبایل با شش
  آیتم + CTA شناور Studio، دیالوگ‌های Darkroom و سوآپ‌های مستندات/تصاویر؛ تست‌های جدید
  (`test_ux_backend` + `test_wave3_frontend` + Node) → **۴۹۷ passed، ۲ skipped**، Node ۲۷/۲۷؛
  CI روی `536b3f4` سبز (run `50234494249`). پنل پس از restart کد HEAD (از جمله `login_page.py`/
  `live_page.py`) را بارگذاری کرد. (این گزارش فقط ثبت می‌کند؛ تغییرات UX کار session دیگری است.)

### میان‌دورهٔ soak ۲۴h (وضعیت تا `2026-12-18T07:31:25Z`؛ هنوز در حال اجرا)
- شروع `2026-12-17T23:15:40Z`؛ پایان برنامه‌ریزی‌شده `2026-12-18T23:15:40Z`.
- **۳۹ چرخه، ۰ unreachable، ۰ login_issue، ۰ disk_low، `max_unknown=0`، `max_effort_below=5`؛**
  سه probe Job (`f6ea173f`، `85a3e54e`، `f0535257`) همگی `completed` با ۱ تصویر (بودجهٔ ۳ تمام شد).
- ۸ چرخه worker آنلاین/متصل، ۳۱ چرخه idle طبق on-demand.
- **gap خواب میزبان: ۳۱۰٫۴ دقیقه (۵h۱۰m)** از `00:21:01Z` تا `05:31:23Z`؛ پنجرهٔ دیواری ۸٫۲۶h،
  پوشش مؤثر **۳٫۰۹h (۳۷٫۳۹٪)**، cycle coverage **۳۹٪** (۳۹ از ۱۰۰ چرخهٔ مورد انتظار).
- **رفع شکاف observability:** `soak.py` حالا gap زنده را با `gap_s=` در `note` و هشدار stderr ثبت
  می‌کند و `--analyze CSV --interval 300` (بدون پنل/رمز) `window_hours`، `gaps`، `gap_minutes`،
  `effective_hours`، `effective_coverage_percent`، `submitted_probes` و… را گزارش می‌دهد
  (`analyze_rows`/`read_rows` خالص + `--gap-factor`). ۵ تست جدید در `tests/test_soak.py`.
- دستور تحلیل: `python scripts/soak.py --analyze data/soak/soak.csv --interval 300`.
- **نتیجهٔ صادقانه:** پنجرهٔ ۲۴ ساعته با خواب میزبان پیوسته نیست؛ برای ادعای ۲۴h پوشش مؤثر ملاک
  است یا باید سوسپند میزبان در طول soak غیرفعال شود. تحلیل نهایی پس از `23:15:40Z` ثبت می‌شود.

### تست/انتشار
- `502 passed, 2 skipped`، coverage **86.91٪** (گیت ۸۳٪)؛ Node ۲۷/۲۷؛ ruff پاک؛ doctor ۲۴ pass/۱ warn
  (RAM)؛ seal تازه؛ نسخه `0.21.1`؛ commit/push.
- **CI روی `de14480`: سبز** — هر سه job (`static`، `full-suite`، `browser`) موفق (run `50251046273`)؛ CI روی `536b3f4` هم سبز بود (run `50234494249`).
- بازنمره‌دهی: **۸٫۱ / ۱۰** (بی‌تغییر؛ صداقت/پوشش soak بهتر شد ولی soak ۲۴h کامل نشده و تک‌اکانت و
  RAM میزبان باقی است؛ نمرهٔ SLA ۱۰ اکانتی هنوز ~۶٫۱).

## v0.21.2 — رفع deadlock پلن کهنه: بیدارکردن خودکار برای re-verify و audit دوره‌ای

### شکاف پیدا‌شده (طراحی TTL ۲۴h)
- با TTL ۲۴h، اکانت idle/stopped پس از ۲۴ ساعت `plan_status=unknown` می‌گرفت؛ `_wake_for_queue`
  فقط اکانت fresh paid را بیدار می‌کرد، پس Job صف‌شدهٔ همان اکانت **هرگز** probe پلن نمی‌خورد و
  dispatch نمی‌شد (deadlock تا Start دستی). همچنین اکانت stopped که به Free تنزل می‌کرد بدون
  بیدارشدن خودکار هرگز re-probe و حذف نمی‌شد.

### رفع
- `_wake_for_queue`: snapshot کهنه (paid یا free) بیدار می‌شود (پروفایل `plan_stale`)، اما fresh
  Free و هرگز-تأییدنشده‌ها مثل قبل بیدار نمی‌شوند؛ Stop اپراتور همچنان احترام دارد.
- `_audit_stale_plans` (در حلقه: supervise → wake → reap → **audit stale plans** → refresh health →
  refresh plans → policy → maintenance → dispatch): اکانت‌های non-archived با snapshot کهنه که
  worker زنده ندارند و operator-stopped نیستند را حداکثر یک‌بار در ۶ ساعت
  (`PLAN_AUDIT_RETRY_SECONDS`) بیدار می‌کند؛ worker در حال اجرا خودش با `_refresh_plans` تازه می‌شود.
  dispatch تا رسیدن خوانش تازه بسته می‌ماند؛ پس از اتصال worker، `_apply_session_states` probe
  را زمان‌بندی می‌کند (paid → dispatch آزاد؛ Free تأییدشده → حذف خودکار).
- اگر probe شکست بخورد snapshot کهنه می‌ماند (blocked) و audit ۶ ساعت بعد دوباره تلاش می‌کند؛
  برای Job صف‌شده، wake backoff خودش (۲۰s→۳۰۰s) تلاش را کنترل می‌کند.

### تست/انتشار
- `tests/test_plan_audit.py` (۵ تست): بیدارشدن فقط stale (نه fresh Free/unknown/stopped/archived)،
  cooldown ۶h و skip worker زنده، احترام به Stop، بازیابی dispatch پس از probe تازه، حذف Free پس
  از probe تازه؛ تست stale در `test_plan_policy.py` به‌روز شد.
- `507 passed, 2 skipped`، coverage **86.93٪** (گیت ۸۳٪)؛ Node ۲۷/۲۷؛ ruff پاک؛ seal تازه؛
  نسخه `0.21.2`؛ commit/push.
- CI: **CI روی `6acdb63`: سبز** — هر سه job (`static`، `full-suite`، `browser`) موفق (run `50254380972`).
- پنل زنده پس از restart روی `0.21.2` (تنها اکانت Plus، plan تازه <۲۴h؛ audit فعلاً no-op)؛
  `selftest` (۱۵ PASS/۰ WARN/۰ FAIL) و `audit_integrity` (۱۱ PASS/۱ WARN/۰ FAIL) دوباره تأیید شدند.
  soak ۲۴h همچنان در حال اجراست (`data/soak/soak.csv`؛ پایان `2026-12-18T23:15:40Z`): تا
  `08:11:37Z` **۴۷ چرخه، ۴۷ reachable، ۰ unreachable، ۱ gap خواب میزبان (۳۱۰٫۴m)**؛ یک ردیف
  `login_issue=True` در `08:06:32Z` فقط پنجرهٔ warm-up پس از restart پنل بود (worker آنلاین، session
  هنوز unverified) و ردیف بعدی `08:11:37Z` (نسخه `0.21.2`) دوباره `connected=1/1` بود.
- بازنمره‌دهی: **۸٫۱/۱۰** (سیاست پلن/قابلیت اطمینان اندکی بهتر: deadlock و فرار از حذف خودکار رفع
  شد؛ اما soak ۲۴h هنوز کامل نیست، تک‌اکانت و RAM میزبان و fallbackهای unit-only باقی‌اند؛ نمرهٔ SLA
  ۱۰ اکانتی ~۶٫۱).

## v0.21.3 — رمزنگاری اعتبارنامهٔ auto-login در حالت سکون با Windows DPAPI

### شکاف امنیتی باقی‌مانده (P6)
- `data/accounts/<id>/auto-login.json` (ایمیل/رمز/TOTP برای auto-login دروازه) فقط با مجوز
  ۰۶۰۰/ACL محافظت می‌شد و محتوا **متن ساده** بود؛ کپی پوشهٔ داده یا بکاپ روی ماشین/کاربر دیگر
  اعتبارنامه را لو می‌داد.

### رفع (v0.21.3)
- ماژول `hub/secure_store.py` (stdlib): روی ویندوز اعتبارنامه با **DPAPI در محدودهٔ کاربر جاری**
  مهر می‌شود: `{"v": 1, "dpapi": "<base64>"}`؛ بدون پروفایل همان کاربر قابل خواندن نیست. روی
  غیرویندوز (لینوکس) DPAPI موجود نیست → همان JSON متن سادهٔ ۰۶۰۰ (محدودیت مستند).
- `accounts.set_auto_login` اتمیک پاکت را می‌نویسد (tmp/نهایی با همان ACL/۰۶۰۰)؛
  `accounts.read_auto_login` فایل‌های plaintext قدیمی را می‌خواند و در اولین خواندن به پاکت مهاجرت
  می‌دهد؛ `worker_setup._read_auto_login` هم از همان decoder استفاده می‌کند (دو decoder جدا نداریم).
  API همچنان فقط `configured`/`has_totp` (و email برای ادمین) برمی‌گرداند؛ `worker_env` فقط
  `CHATGPT_EMAIL/PASSWORD/TOTP_SECRET` را به worker می‌دهد و APP_SECRET/DB/AGENT_API_KEY را نه.
- **تست‌ها:** `tests/test_secure_store.py` (۸ تست: پاکت/نبود plaintext، legacy و پاکت خراب، fallback
  بدون DPAPI، API + `worker_env` + یکتایی ایمیل روی پاکت، مهاجرت خودکار، فایل خراب، fallback لینوکس
  ۰۶۰۰، DPAPI واقعی ویندوز)؛ helperهای `test_auto_login_totp.py` و `test_wave3_security.py` به
  `read_auto_login` به‌روز شدند.
- **تأیید زنده:** فایل زندهٔ `auto-login.json` با `GET /api/accounts/{id}/auto-login` از plaintext به پاکت DPAPI مهاجرت کرد (`v=1`، `dpapi=true`، `password` plaintext دیگر در فایل نیست، ۰ افشای email/password/TOTP). سپس `session.json` حذف و worker ری‌استارت شد: لاگ `Session check returned "out" — triggering auto-login` → `Entering TOTP code`/`Submitted TOTP` (رمزگشایی موفق فایل مهرشده) → `Workspace chooser — selecting personal workspace` → `Login flow finished — chat interface rendered` → `Session saved` → حساب `connected/paid/identity=verified`؛ پس از تأیید، backupهای plaintext حذف شدند؛ `selftest` ۱۵ PASS/۰ WARN/۰ FAIL و `audit_integrity` ۱۱ PASS/۱ WARN/۰ FAIL.
- **تست/انتشار:** `515 passed, 2 skipped (ویندوز؛ CI لینوکس 516 passed، 1 skipped چون تست DPAPI فقط ویندوزی skip می‌شود)`؛ coverage **87.00٪** (گیت ۸۳٪)؛ Node ۲۷/۲۷؛ ruff پاک؛ seal تازه؛
  نسخه `0.21.3`؛ commit/push.
- CI: **CI روی `33c4124`:** `full-suite` (لینوکس: **516 passed, 1 skipped**، coverage **86.38٪**) و `browser` سبز بودند ولی `static` در mypy (`no-any-return` در `worker_setup`) شکست خورد؛ با `cast` در commit `d46ef04` رفع شد و **CI روی `d46ef04` هر سه job سبز** شد (run `50258712829`).
- **بازنمره‌دهی:** **۸٫۱/۱۰** (امنیت ۷٫۲→۷٫۷: رمز/TOTP در حالت سکون روی ویندوز مهر شد و مسیر
  مهاجرت/تست دارد؛ اما لینوکس همچنان plaintext ۰۶۰۰، پنل بدون 2FA، و soak ۲۴h هنوز کامل نیست).
- **باقی‌مانده:** soak تا `2026-12-18T23:15:40Z`؛ لینوکس DPAPI ندارد (مستند)؛ RAM میزبان؛ تک‌اکانت؛
  fallback مودال لاگین و fast-fail→Edit فقط unit/JS.

## v0.21.4 — رفع cache نشست پس از idle reap، تأیید زندهٔ بازیابی پلن کهنه و سقف مصرف تصویر provider

### باگ واقعی که در تأیید زنده پیدا شد
- در v0.21.2، `_audit_stale_plans`/`_wake_for_queue` اکانت idle را بیدار می‌کردند، اما
  `_track_session_states` وضعیت `connected` worker متوقف را در `ctx.session_states` نگه می‌داشت؛
  worker بیدارشده `connected → connected` می‌شد و `_apply_session_states` هیچ transition نمی‌دید →
  **probe پلن/هویت زمان‌بندی نمی‌شد** و اکانت تا `_refresh_plans` ۶ساعته `plan_stale` می‌ماند
  (همان deadlock، یک لایه پایین‌تر). فقط در همان پروسهٔ پنل بعد از idle reap رخ می‌داد.
- **رفع:** `_track_session_states` پیش از early-return همهٔ idهای غیر-running را از
  `ctx.session_states` حذف می‌کند تا بیدارشدن بعدی `None → connected` باشد و refresh پلن/هویت
  زمان‌بندی شود. تست جدید `test_wake_after_stop_reprobes_plan_and_identity` (تست‌های
  `test_plan_audit.py` → ۶ تست).

### تأیید زندهٔ بازیابی پلن کهنه (audit، بدون Job)
- `idle_worker_shutdown_minutes=1` → worker در **۲٫۱s** idle-reaped شد؛ هر دو timestamp
  (`checked_at` و `settings_checked_at`) ۴۸h پیر شد → API: `plan_status=unknown`,
  `plan_stale=True`؛ health: `accounts_paid=0`, `accounts_plan_stale=1`, `no_paid_accounts=True`.
- scheduler (audit) worker را بیدار کرد: `t=4s online/unverified` → `t=11s connected` →
  **`t=15s plan=paid, stale=False, identity=verified`**؛ لاگ `GET /login/plan`، `GET /login/settings`
  و `[startup] session ready — state=in`؛ `no_paid_accounts` خودکار acknowledge شد.
  تست در `t=64s` worker را دوباره idle-reaped دید (idle=1 هنوز فعال بود)؛ کنترل به ۲۰ برگشت،
  اسنپ‌شات تازه حفظ شد و worker با Start برگشت؛ نهایی: `online/connected/paid/verified`،
  `selftest` **۱۵ PASS/۰ WARN/۰ FAIL**، `audit` **۱۱ PASS/۱ WARN/۰ FAIL**.

### رویداد واقعی: سقف مصرف تصویر provider
- Job آزمایشی زنده (`aa74a9f3`) با پاسخ متنی ChatGPT «There's not enough usage available on your
  plan to create images right now…» مواجه شد؛ gateway منتظر تصویر ماند و پس از ۲۴۰s آن را
  `unknown` (timeout) کرد. از آنجا که log نشان می‌داد تصویری تولید نشده، Job با resolver
  یک‌بارمصرف به **`not_delivered`** حل شد (بدون ارسال مجدد؛ `unknown=103` تاریخی،
  `unresolved_unknown=0`).
- این **محدودیت سهمیهٔ provider** است نه باگ کد؛ تا ریست‌شدن سهمیه، Job زندهٔ جدید ارسال نشود.
  soak ۳ probe خود را قبلاً با موفقیت انجام داده و فقط پایش می‌کند. ارتقای آینده: تشخیص متن
  usage-limit در gateway predicate به‌جای انتظار ۲۴۰s و `unknown`.

### soak (در حال اجرا) و تست/انتشار
- soak تا `2026-12-18T09:07Z`: **۵۸ چرخه، ۵۸ reachable، ۰ unreachable**، ۲ `login_issue` گذرا
  (warm-up پس از restart پنل در 08:06 و 08:51)، ۱ gap خواب میزبان **۳۱۰٫۴m**،
  `effective_hours=4.68` (~۴۷٫۵٪ پوشش)؛ پایان `23:15:40Z`.
- `516 passed, 2 skipped` (ویندوز؛ CI لینوکس `517 passed, 1 skipped`)، coverage **87.04٪** (گیت ۸۳٪)؛
  Node ۲۷/۲۷؛ ruff/mypy پاک؛ seal تازه؛ نسخه `0.21.4`؛ commit/push.
- CI: **CI روی `992c560`: سبز** — هر سه job (`static`، `full-suite` با لینوکس **517 passed, 1 skipped** و coverage **86.39٪**، `browser`) موفق (run `50263601075`).
- بازنمره‌دهی: **۸٫۱/۱۰** (قابلیت اطمینان/سیاست پلن اندکی بهتر: مسیر stale audit زنده تأیید شد و
  باگ cache نشست رفع شد؛ اما سقف مصرف تصویر provider اکنون ارسال Job زنده را موقتاً مسدود کرده،
  soak ۲۴h کامل نشده و تک‌اکانت/RAM میزبان باقی است).

## v0.21.5 — fast-fail متن سقف مصرف/usage limit و بازگردانی refusal در predicate

### شکاف‌هایی که پیدا و رفع شدند
- **۲۴۰s → unknown برای سقف مصرف:** وقتی ChatGPT به‌جای تصویر متن «There's not enough usage
  available on your plan to create images right now, but more will be…» را برگرداند، predicate
  فقط «reached your image creation limit» را می‌شناخت؛ Job `aa74a9f3` و `0f4d1643` پس از ۲۴۰s با
  `unknown` تمام شدند (و دستی `not_delivered` resolve شدند). این outcome قطعیِ محدودیت provider است.
- **رگرسیون refusal:** پچ refine قدیمی (v0.18.2) هنگام جای‌گذاری، خط
  `if (tailChanged && refusalPatterns.some(pattern => isNew(pattern))) return 'refused';` را از
  `imageOutcomePredicate` حذف کرده بود؛ refusalهای متنی (غیر از بنر «we're so sorry») هم به
  timeout و `unknown` می‌رفتند.

### رفع (v0.21.5)
- asset `hub/patches/refine_text_reply_fastfail.js`:
  - `usageLimitPatterns` («not enough usage available»، «image generation limit/creation limit»،
    «limit for creating images»، …) در صورت **متن جدید** در نوبت assistant → `'limit'` (همان
    outcome موجود)؛ gateway `rate_limit`/429 → Hub Job **`rate_limited`** + `cooldown_until` و
    هیچ auto-retry.
  - بازگرداندن خط `refusalPatterns → 'refused'` (نشانگر `ninja:refine-text-reply-preserve-refusal`).
- `_patch_refine_text_reply_fastfail` **upgrade-aware** شد: worker موجود با بلوک قدیمی در
  Start بعدی به‌صورت درجا با asset جدید جایگزین می‌شود (idempotent؛ current = no-op)؛ بدون این،
  `ensure_worker_copy` بلوک قدیمی را دست‌نخورده نگه می‌داشت.
- تست‌ها: `tests/test_usage_limit_fastfail.py` (۴ تست: نشانگرها/حفظ refusal/idempotence؛ رفتار
  predicate برای usage/refusal/policy/text_reply/متن قدیمی؛ ارتقای درجای worker قدیمی؛ نگاشت
  429/rate_limit).

### تأیید زنده
- پس از restart پنل، worker copy نشانگر `ninja:usage-limit-text-fastfail` (۱) و خط refusal (۱) و
  refine marker (۱) داشت.
- Job `a66f797b` در حالی که سهمیهٔ تصویر provider هنوز تمام بود: `queued → running →
  rate_limited` در **۲۷٫۲ ثانیه** (gateway 429 در ۲۲٫۹s؛ قبلاً ۲۴۰s → `unknown`).
  پیام: `Provider rate-limited this account; paused until 2026-12-18T10:01:45Z. No automatic
  retry.`؛ حساب cooldown ۳۰ دقیقه‌ای گرفت (`10:01:45Z`)؛ `rate_limited` health: ۴→۵؛ `unknown` روی
  ۱۰۴ تاریخی ثابت؛ `unresolved_unknown=0`؛ `selftest` ۱۵ PASS/۰ WARN/۰ FAIL؛ `audit` ۱۱ PASS/۱ WARN/۰ FAIL.
- محدودیت صادقانه: این fast-fail سقف provider را برنمی‌دارد؛ تا ریست‌شدن سهمیه، هر تلاش پس از
  cooldown ۳۰ دقیقه‌ای دوباره سریع `rate_limited` می‌شود (که رفتار درست است). Job زندهٔ جدید نفرستید.

### تست/انتشار
- **تست‌ها:** `tests/test_usage_limit_fastfail.py` (۴ تست)؛ CI روی commit تمیز لینوکس: **۵۲۱ passed، ۱ skipped**،
  coverage **86.42٪** (اجرای کامل محلی در working tree مشترک همراه با WIP session هم‌زمان: ۵۲۹ passed/۲ skipped
  شامل ۹ تست `test_workspaces` آن session، coverage ۸۴٫۹۵٪ — آن تغییرات جزو این commit نیستند).
- CI: **CI روی `746e10a`:** `static` و `full-suite` (لینوکس: **521 passed, 1 skipped**، coverage **86.42٪**) در اجرای اول سبز بودند؛ `browser` در اجرای اول با timeout ورود («login did not reach the app») شکست خورد و در rerun (attempt 2) کامل سبز شد — flake زیر بار runner، نه رگرسیون کد؛ هر سه job اکنون سبزند (run `50268709264`).
- soak همچنان تا `23:15:40Z` ادامه دارد (۳ probe قبلی موفق؛ پس از آن پایش فقط).
- بازنمره‌دهی: **۸٫۱/۱۰** (طبقه‌بندی شکست/قابلیت اطمینان بهتر: سقف provider دیگر `unknown`
  نمی‌سازد و refusal رگرسیون‌شده برگشت و زنده تأیید شد؛ اما سهمیهٔ تصویر provider هنوز ارسال Job
  زنده را بسته، soak ۲۴h کامل نشده و تک‌اکانت/RAM میزبان و fallbackهای unit-only باقی‌اند).

## v0.21.6 — نمایان‌کردن cooldown provider در health و selftest

### شکاف
- پس از fast-fail سقف مصرف (v0.21.5)، هر دو اکانت paid در cooldown بودند (`10:01:45Z` و `13:15:00Z`)
  اما `health` فقط `accounts_paid=2` نشان می‌داد و `selftest` هم WARNی نداشت؛ اپراتور ممکن بود پنل را
  «آماده» ببیند در حالی که تا پایان cooldown هیچ dispatchی ممکن نبود.

### رفع (v0.21.6)
- `/api/health`: شمارندهٔ `accounts_cooldown` (اکانت‌های non-archived با `cooldown_until` در آینده؛
  فقط عدد، بدون timestamp/نام/path).
- `scripts/selftest.py`: WARN برای هر اکانت در cooldown (`account:<name>:cooldown: provider cooldown
  until ...`) و WARN `provider_cooldown` وقتی همهٔ اکانت‌های قابل‌استفاده در cooldown هستند؛ FAIL
  نیست (محدودیت موقت provider؛ پلن/هویت دست‌نخورده؛ هیچ auto-retry/حذف خودکاری رخ نمی‌دهد).
- تست‌ها: `tests/test_selftest.py` (+۲: WARN یک/همه اکانت‌ها و PASS برای cooldown منقضی؛ شمارندهٔ
  health فقط non-archived future و بدون افشای timestamp/نام).

### تأیید زنده (پس از restart پنل)
- health: `accounts=2`, `accounts_paid=2`, **`accounts_cooldown=2`**, `accounts_plan_stale=0`,
  `unresolved_unknown=0`؛ اکانت‌ها: Thomas Plus (personal/Plus، cooldown تا `10:01:45Z`) و
  Thomas Plus · Business workspace (Business، cooldown تا `13:15:00Z` — از قابلیت multi-workspace
  session هم‌زمان که هنوز commit نشده است).
- `selftest`: **۱۷ PASS / ۳ WARN / ۰ FAIL** (۲ WARN اکانتی + «all 2 usable account(s) are in provider
  cooldown; dispatch waits until cooldown expiry (no automatic retry)»). اجرای اول بلافاصله پس از
  restart یک FAIL گذرای `session=unverified` داشت و بعد از warm-up پاک شد.
- `audit_integrity`: ۱۱ PASS/۱ WARN/۰ FAIL؛ `doctor`: ۲۴ pass/۱ warn (RAM ~۲٫۷GB آزاد).
- soak (PID 48588) تا `23:15:40Z` ادامه دارد؛ ردیف `09:52:13Z`: `accounts=2`, `workers=2`,
  `connected=2/2`, `unreachable=0`, `unknown=0`؛ سهمیهٔ تصویر provider همچنان محدود است.

### تست/انتشار
- تست‌های هدفمند: `tests/test_selftest.py` ۱۲/۱۲؛ ruff پاک؛ mypy strict پاک.
- CI روی commit تمیز لینوکس: **۵۲۳ passed، ۱ skipped**، coverage **86.36٪** (اجرای کامل محلی در
  working tree مشترک با WIP session هم‌زمان انجام نشد؛ CI ملاک است). Node ۲۷/۲۷؛ نسخه `0.21.6`؛ seal؛
  commit/push.
- CI: **CI روی `add4177`: سبز** — هر سه job (`static`، `full-suite` لینوکس **523 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50271025461`).
- بازنمره‌دهی: **۸٫۱/۱۰** (قابلیت مشاهده/اعتماد عملیاتی بهتر شد: cooldown دیگر پنهان نمی‌ماند؛ اما
  سهمیهٔ provider ارسال Job زنده را بسته، soak کامل نشده و WIP هم‌زمان/تک‌اکانت‌های وابسته باقی‌اند).

## v0.21.7 — هشدار بیرونی cooldown در watch و تأیید زندهٔ بازیابی پس از سقف مصرف

### هشدار بیرونی cooldown
- `scripts/watch.py` حالا `provider_cooldown` می‌دهد فقط وقتی **همهٔ** اکانت‌های paid cooling باشند
  (`accounts_cooldown >= accounts_paid > 0`): «All N paid account(s) are in provider cooldown;
  dispatch waits until cooldown expiry (no automatic retry).» cooldown جزئی (۱ از ۲) یا پنل قدیمی
  بدون شمارنده هشدار نمی‌دهد و با سایر هشدارها (unresolved unknown/identity/disk/queue stall)
  جمع می‌شود. تست: `tests/test_wave4_ops.py` (+۱ تست).

### تأیید زندهٔ بازیابی پس از cooldown (10:06Z)
- پس از انقضای cooldown اکانت personal در `10:01:45Z`، یک Job زندهٔ دستی روی «Thomas Plus»
  ارسال شد: `queued → running → completed` در **۳۳٫۳ ثانیه** (`/v1/images/generations` ۲۸٫۰۵s؛
  `[image-latency] path=ready_card detect_ms=18764 extract_ms=2434`)؛ `image_count=1`؛ تصویر PNG
  با **۶۱۷٬۵۰۸ بایت** از `/api/images/74a4da6b…` (HTTP 200)؛ `thinking_requested/applied=high`,
  `thinking_verified=1`؛ `error=None`.
- `completed` ۳۵۵→۳۵۶؛ `unknown` روی **۱۰۴ تاریخی** ثابت؛ `unresolved_unknown=0`؛ `rate_limited=6`
  (بدون `unknown` جدید). cooldown حین ارسال رعایت شد و هیچ auto-retry رخ نداد؛ پس از انقضا ارسال
  دستی موفق شد → سقف مصرف provider دوباره باز شده است.
- **وضعیت فعلی:** `accounts_cooldown=1` (اکانت business از WIP هم‌زمان تا `13:15:00Z`)؛ اکانت
  business همچنان `session=unverified` (WIP؛ selftest ۱۶ PASS/۲ WARN/۱ FAIL)؛ اکانت personal
  `connected/paid`. soak تا `23:15:40Z` فقط پایش می‌کند (۳ probe قبلی موفق؛ بودجه مصرف شده).

### تست/انتشار
- تست‌های هدفمند: `tests/test_wave4_ops.py` + `test_effort`/`test_phase4`/`test_selftest`: **۳۷ passed،
  ۱ skipped**؛ ruff پاک. CI روی commit تمیز لینوکس: **۵۲۴ passed، ۱ skipped**، coverage
  **86.36٪**. نسخه `0.21.7`؛ seal؛ commit/push.
- CI: **CI روی `ae3233c`: سبز** — هر سه job (`static`، `full-suite` لینوکس **524 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50273102345`).
- بازنمره‌دهی: **۸٫۲/۱۰** (بازیابی پس از cooldown زنده تأیید شد، هشدار بیرونی cooldown اضافه شد و
  مسیر rate-limit دیگر `unknown` نمی‌سازد؛ اما soak ۲۴h کامل نشده، اکانت businessِ WIP هنوز
  session unverified است، سهمیهٔ provider بیرونی است و RAM/fallbackهای unit-only باقی‌اند).

## v0.22.0 — اکانت چند ورک‌اسپیس: بررسی هر دو ورک‌اسپیس، افزودن فقط پولی‌ها (Plus + Business) و re-login اکانت

### درخواست و یافته‌ها
کاربر خواست از این به بعد هنگام افزودن اکانتی که چند ورک‌اسپیس دارد، سشن/پلن **همهٔ ورک‌اسپیس‌ها**
بررسی شود؛ اگر یکی Plus و یکی Business بود هر دو اضافه و برای عکس‌سازی استفاده شوند؛ اگر ورک‌اسپیس عادی
Free بود استفاده نشود؛ در کل فقط **حالت‌های پولی**. همچنین همین اکانت مجدد لاگین شود تا هر دو ورک‌اسپیسش
روی سرور در دسترس باشند.

شواهد زنده (2026-12-18): chooser دو ورک‌اسپیس داشت:
- «Không gian làm việc của GDC» (`workspace_id=ae73f19f-cea6-4860-89b8-5cd3a7469143`) — Settings → Account
  برای آن `Plan … Business` نشان داد (پولی).
- «H Personal account HCY» (`workspace_id=7dc061e0-1121-44c6-80c5-ff75c1d3dd48`) — Settings `Plan … Plus`
  (پولی).
- `/backend-api/accounts/check` در هر دو حالت `default: guest/Free` برمی‌گرداند؛ پس پلن هر ورک‌اسپیس از
  Settings خودِ آن ورک‌اسپیس خوانده شد (تغییر موقت کوکی `_account`).

### پیاده‌سازی
- **DB/API:** ستون‌های `workspace_id` / `workspace_name` / `workspace_kind` روی `accounts` (migration
  افزایشی)؛ `safe_account` آن‌ها را برمی‌گرداند؛ `AccountBody.workspace_id` اختیاری؛
  `worker_env` متغیر `CHATGPT_WORKSPACE` را می‌دهد.
- **پچ auto-login (`ninja:workspace-choose` + `ninja:workspace-scan`):**
  - ورودی‌های chooser (`button[name="workspace_id"]` با UUID و نام) در `gateway/auth/workspaces.json`
    ثبت می‌شوند. انتخاب target: `""`/`personal` → ورک‌اسپیس شخصی/عادی؛ UUID → همان ورک‌اسپیس دقیق؛
    target ناموجود → `workspace_choice_required` (هرگز حدس business/Free).
  - پس از chat-ready و پیش از saveSession: برای هر ورک‌اسپیس `_account` موقتاً عوض می‌شود،
    Settings → Account خوانده می‌شود و در پایان کوکی ورک‌اسپیس انتخاب‌شده برمی‌گردد. پچ upgrade-aware
    است و workerهای دارای پچ قدیمی را هنگام Start به‌روز می‌کند.
- **`hub/workspaces.py`:** `classify_entry` هر ورک‌اسپیس را با `plans.parse_settings` می‌سنجد و فقط
  `PAID_PLANS` را می‌پذیرد. `sync_workspace_accounts` (از `accounts.save_detected_plan` و پیش از حذف
  خودکار Free در `plan_policy`) برای هر ورک‌اسپیس پرداختی بدون حساب موجود (همان ایمیل + ورک‌اسپیس) یک
  حساب جدید با target/نام/نوع، پورت و worker مستقل، autostart هم‌سان و **کلون اعتبارنامه‌های
  DPAPI-sealed** می‌سازد؛ audit `account.workspace_added` بدون secret. idempotent و fail-open. Free/unknown
  هرگز اضافه نمی‌شود؛ اگر personal Free باشد ردیف خودش حذف و Business پولی باقی می‌ماند.
- **یکتایی:** ایمیل/email_label/auto-login به ازای ورک‌اسپیس یکتاست (`workspace_key`: `""` ≡ `personal`)
  تا دو ورک‌اسپیس یک لاگین بتوانند همان ایمیل را داشته باشند؛ نام حساب‌ها همچنان یکتاست.
- **تست‌ها:** `tests/test_workspaces.py` (۹ تست) + ۸ تست موجود chooser؛ کل suite `532 passed, 2 skipped`،
  coverage `86.80%` (ویندوز؛ اجرای محلی) / `86.09%` (CI لینوکس) (گیت ۸۳٪)؛ Node ۲۷/۲۷؛ ruff/compile پاک.

### اجرای زنده روی همین سرور (2026-12-18)
- سشن قبلی Personal کنار گذاشته شد و worker با کد جدید auto-login کرد: chooser ثبت شد، personal انتخاب
  شد، scan پلن Business (GDC) و Plus (HCY) را خواند؛ `save_detected_plan` پلن `plus/paid` را ذخیره و sync
  حساب دوم را ساخت.
- حساب دوم `Thomas Plus · Không gian làm việc của GDC` با target `ae73f19f-…` به‌طور خودکار لاگین کرد:
  chooser این‌بار GDC Business را انتخاب کرد، scan تکرار شد، پلن `business/paid` ذخیره شد و سشن
  `_account=ae73f19f-…` ذخیره شد.
- **وضعیت نهایی:**
  - `Thomas Plus`: `workspace_id=personal`, `workspace_kind=personal`, پلن `Plus/paid`, سشن
    `_account=personal`, online/connected, identity verified.
  - `Thomas Plus · Không gian làm việc của GDC`: `workspace_id=ae73f19f-…`, `workspace_kind=business`,
    پلن `Business/paid`, سشن `_account=ae73f19f-…`, online/connected, identity verified.
  - `health`: `accounts=2`, `accounts_paid=2`, `accounts_free_plan=0`, `accounts_plan_stale=0`,
    `unresolved_unknown=0`, `running_workers=2`.
  - `selftest` در لحظهٔ افزودن هر دو **17 PASS / 0 WARN / 0 FAIL** بود؛ پس از تست مصرف Business و Stop→Start،
    اکنون **17 PASS / 2 WARN / 0 FAIL** (هشدارها فقط cooldown provider Business تا 13:15Z)؛
    `audit_integrity`: **11 PASS / 1 WARN / 0 FAIL** (فقط ۵۶۳ Job تاریخچهٔ اکانت‌های حذف‌شدهٔ قبلی).
- **عکس‌سازی:** تلاش برای یک Job واقعی روی ورک‌اسپیس Business (`5ec081eb…`) در ۱۶ ثانیه با fast-fail
  provider به `rate_limited` رسید: پیام ChatGPT «There's not enough usage available on your plan to
  create images right now, but more will be available after 4:45 PM» (سهمیهٔ تصویر Business)؛ Personal
  هم پیام مشابه با «after 1:02 PM» داشت. یعنی **سشن/پلن/دسترسی هر دو ورک‌اسپیس سالم است**، اما سهمیهٔ
  تصویر فعلی هر دو ورک‌اسپیس سمت ChatGPT تمام شده بود. پس از بازنشانی سهمیهٔ Personal در 10:01:45Z،
  Job زندهٔ `74a4da6b` روی Plus با ۱ تصویر `completed` شد (10:06:17Z) — تولید تصویر روی حساب Plus دوباره کار می‌کند.
  Business تا `2026-12-18T13:15:00Z` (4:45 PM به وقت مرورگر) در cooldown provider است. Hub هیچ retry خودکاری
  انجام نداد و cooldown/plan gate را اعمال کرد. پس از تست limit و چند ری‌استارت پنل، Business یک‌بار session
  `unverified` نشان داد؛ Stop→Start سشن را `online + connected` کرد. `selftest` فعلی: **17 passed, 2 warnings,
  0 failures** (هشدارها فقط cooldown Business).

### باقی‌ماندهٔ صادقانه
- سهمیهٔ تصویر provider تا 1:02 PM (Personal) / 4:45 PM (Business) به وقت مرورگر؛ باید پس از آن دوباره
  تست شود.
- اسکن ورک‌اسپیس فقط در auto-login تازه انجام می‌شود (سشن ذخیره‌شدهٔ قدیمی بدون `workspaces.json` تا
  لاگین بعدی گسترش نمی‌یابد)؛ ورود دستی remote login اسکن را اجرا نمی‌کند.
- live فقط روی یک لاگین با دو ورک‌اسپیس تست شد؛ حساب با personal-only/فقط business/بیش از دو ورک‌اسپیس
  فقط با تست‌های واحد پوشش داده شد.
- نمره: **۸٫۱ → ۸٫۲ / ۱۰** (سیاست پلن/چند‌ورک‌اسپیس ۸٫۷→۸٫۹؛ ظرفیت ۵٫۳→۵٫۶ چون هر دو ورک‌اسپیس پولی
  اضافه شدند هرچند سهمیهٔ فعلی provider محدود است؛ بقیه بدون تغییر؛ SLA ۱۰ اکانتی هنوز ~۶٫۱).
- CI این commit: `run `50275842818` — **success**؛ CI Linux: 533 passed، 1 skipped، coverage 86.09٪ (Python 3.11)؛ local Windows: 532 passed، 2 skipped، coverage 86.80٪`

## v0.22.1 — طبقه‌بندی قطعی `tier_limit` و `empty_turn` و رفع `unknown` بی‌مورد

### یافته (audit همهٔ error_kindهای gateway)
- پس از مقایسهٔ کامل kindهای gateway (`src/*.js`) با `CERTAIN_GATEWAY_FAILURE_KINDS` در Hub، دو
  outcome شناخته‌شدهٔ provider جا افتاده بود و به `unknown` (نیاز به resolve دستی) تبدیل می‌شد:
  - **`tier_limit` (HTTP 503):** gateway پس از fallback داخلی tierهای جایگزین، سهمیهٔ یک tier
    (مثلاً Pro) را تمام می‌بیند و 503 می‌دهد؛ سرویس سالم است و هیچ تصویری تولید نشده.
  - **`empty_turn` (HTTP 502):** ChatGPT نوبت را فقط با reasoning تمام کرده (پاسخ خالی)؛ gateway
    یک‌بار در چت جدید retry کرده و سپس 502 داده؛ تصویری وجود ندارد.
- در هر دو مورد `unknown` بی‌مورد ساخته می‌شد (نیاز به resolve دستی و آلوده‌کردن شمارنده‌های
  `unresolved_unknown`)، در حالی که ماهیت قطعیِ «تحویل‌نشده» دارند.

### رفع (v0.22.1)
- `hub/gateway_errors.py`: افزودن `tier_limit` و `empty_turn` به `CERTAIN_GATEWAY_FAILURE_KINDS`
  → Job **`failed` شناخته‌شده** با پیام «Nothing was delivered … safe to re-submit»؛ **بدون
  auto-retry و بدون cooldown** (برای `tier_limit` cooldown سراسری حساب اشتباه است چون سرویس سالم
  است و فقط یک tier سهمیه‌اش تمام شده؛ اپراتور می‌تواند با `thinking_effort` پایین‌تر دوباره ارسال
  کند). `rate_limit`/429 همچنان `rate_limited` + `cooldown_until` است.
- fallback پیام برای gatewayهای قدیمی (بدون `error_kind`): «ended the turn without an answer» →
  `empty_turn`؛ «pro tier limit» → `tier_limit`؛ 502 ناشناس همچنان `unknown` می‌ماند (هیچ حدسی
  زده نمی‌شود).
- تست‌ها: `tests/test_failure_classification.py` (+۳ تست: 503 tier_limit و 502 empty_turn →
  `failed` + پیام + بدون cooldown؛ fallback پیام قدیمی؛ 502 ناشناس → `unknown`).
  `test_failure_classification` + `test_usage_limit_fastfail`: **۲۱ passed**؛ ruff پاک.

### تست/انتشار
- CI روی commit تمیز لینوکس: **۵۳۶ passed، ۱ skipped**، coverage **86.09٪**؛ Node ۲۷/۲۷؛
  نسخه `0.22.1`؛ seal؛ commit/push.
- CI: **CI روی `dd32e8f`: سبز** — هر سه job (`static`، `full-suite` لینوکس **536 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50278582353`، 10:45:04Z).
- بازنمره‌دهی: **۸٫۲/۱۰** (طبقه‌بندی شکست کامل‌تر شد: دو مسیر provider دیگر `unknown` نمی‌سازند و
  cooldown اشتباه نمی‌گیرند؛ اما soak ۲۴h کامل نشده، Business تا `13:15Z` در cooldown است و
  fallbackهای زندهٔ modal/fast-fail→Edit همچنان trigger نشده‌اند).

## v0.22.2 — ساخت اتمیک حساب‌های ورک‌اسپیس: بدون ردیف یتیم هنگام خطای ذخیرهٔ اعتبارنامه

### شکاف (در کد چند‌ورک‌اسپیسهٔ v0.22.0)
- `hub/workspaces.py::sync_workspace_accounts` ردیف حساب sibling را **قبل** از ساخت پوشه و نوشتن
  اعتبارنامهٔ auto-login در DB insert می‌کرد. اگر `store_auto_login` (دیسک پر/مجوز/خطای DPAPI)
  شکست می‌خورد:
  - یک ردیف حساب بدون credential باقی می‌ماند که هرگز auto-login نمی‌شود؛ و چون
    `existing_workspaces` آن workspace را «موجود» می‌بیند، اسکن/ورود بعدی دیگر آن را تعمیر نمی‌کرد؛
  - خطا کل حلقه را قطع می‌کرد و ورک‌اسپیس‌های پولی بعدی همان ورود هم ساخته نمی‌شدند.
- (این حالت در تست‌های v0.22.0 پوشش نداشت.)

### رفع (v0.22.2)
- ترتیب امن: ابتدا پوشهٔ حساب + اعتبارنامهٔ DPAPI نوشته می‌شود، سپس ردیف DB insert می‌شود. هر خطا
  در سطح همان ورک‌اسپیس گرفته می‌شود، پوشهٔ نیمه‌ساخته best-effort حذف می‌شود و حلقه برای
  ورک‌اسپیس‌های بعدی ادامه می‌دهد (`continue`). audit و `start_worker_async` فقط بعد از ثبت موفق
  ردیف اجرا می‌شوند. هیچ ردیف یتیم/بدون credential نمی‌ماند و retry پس از رفع خطا sibling را می‌سازد.
- تست: `tests/test_workspaces.py` (+۱ تست `test_sync_leaves_no_orphan_row_when_credential_store_fails`:
  monkeypatch خطای `store_auto_login` → هیچ ردیف/پوشه‌ای ساخته نمی‌شود، retry موفق sibling را می‌سازد
  و credential آن خوانده می‌شود). کل فایل: **۱۰ passed**؛ coverage ماژول ۷۶٪→۷۷٪؛ ruff/mypy پاک.

### تست/انتشار
- CI روی commit تمیز لینوکس: **۵۳۷ passed، ۱ skipped**، coverage **86.09٪**. نسخه `0.22.2`؛ seal؛
  commit/push.
- CI: **CI روی `4137f09`: سبز** — هر سه job (`static`، `full-suite` لینوکس **537 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50280015281`، 10:53:37Z).
- بازنمره‌دهی: **۸٫۲/۱۰** (پایداری سیاست چند‌ورک‌اسپیسه/ساخت حساب بهتر شد و حالت نیمه‌ساخته حذف شد؛
  اما soak ۲۴h کامل نشده و Business تا `13:15Z` در cooldown است).

## v0.22.3 — ثبت شواهد زندهٔ بیدارشدن worker idle و پوشش کامل محلی

### تست زندهٔ idle → wake (2026-12-18 10:57–11:04Z)
- هر دو worker با idle reaper متوقف بودند (`running_workers=0, idle_workers=2`, `session=unknown`).
  Job `71bafdf6` در `10:58:04Z` صف شد و در `10:58:06Z` (≈۲ ثانیه) به `running` رفت → **بیدارکردن و
  dispatch روی worker idle سالم است**.
- اما نخستین تولید بلافاصله پس از راه‌اندازی سرد مرورگر پس از ۲۴۰s با «no progress signal» تایم‌اوت
  شد → `unknown`. لاگ worker: مرورگر تازه بالا آمد، `[startup] session ready — state=in`، پرامپت
  ارسال شد، اما صفحه فقط متن پرامپت را نشان می‌داد و تصویری شناسایی نشد. چون لاگ تصویری نشان نمی‌داد،
  Job با resolver یک‌بارمصرف به `not_delivered` حل شد (بدون ارسال مجدد؛ `unresolved_unknown` صفر ماند).
- Job بعدی `9e622686` روی همان worker گرم در **۴۲٫۳s** `completed` شد (۱ تصویر، `thinking high
  verified=1`)؛ `completed` ۳۵۹→**۳۶۰**؛ `unknown=105` (۱۰۴ تاریخی + ۱ resolveشده)؛ `rate_limited=6`.
- **تحلیل صادقانه:** بیدارشدن idle درست کار می‌کند؛ تأخیر/گیرکردن تولید در نخستین درخواست پس از
  راه‌اندازی سرد مرورگر تغییرپذیری provider است، نه باگ dispatch. Hub طبق سیاست نه auto-retry کرد و نه
  `unknown` را خودکار resolve؛ اپراتور پس از بررسی لاگ (بدون تصویر) `not_delivered` ثبت کرد و ارسال
  مجدد دستی روی worker گرم موفق شد. تغییر کورکورانهٔ timeout توصیه نمی‌شود؛ در صورت تکرار، warm-up یا
  پذیرش resolve دستی گزینه‌های امن‌اند.

### تست کامل محلی (درخت تمیز v0.22.2)
- `python -m pytest -q` روی ویندوز: **۵۳۶ passed، ۲ skipped** در ۸m۲۳s، coverage **۸۶٫۶۷٪** (گیت ۸۳٪)؛
  CI لینوکس روی `4137f09`: **۵۳۷ passed، ۱ skipped**، coverage **۸۶٫۰۹٪**. README اکنون هر دو را
  ثبت کرده است.

### وضعیت زنده (11:12Z)
- `accounts=2`, `accounts_paid=2`, `accounts_cooldown=1` (Business تا `13:15Z`)؛ Personal
  `online/connected/paid`، Business `stopped` (idle)؛ `selftest`: **۱۶ PASS/۳ WARN/۰ FAIL**؛
  `audit`: ۱۱ PASS/۱ WARN/۰ FAIL؛ soak تا `11:07Z`: ۸۲ چرخه، ۸۲ reachable، ۰ unreachable،
  ۴ login_issue گذرا، ۱ gap خواب میزبان ۳۱۰٫۴m، `effective_hours=6.7` (پوشش ۵۶٫۴۲٪).
- این نسخه فقط مستندات/ثبت شواهد است (بدون تغییر کد)؛ CI پس از push اجرا می‌شود.
- CI روی `24de64e`: **سبز** — `static`، `full-suite` (لینوکس **537 passed, 1 skipped**، coverage **86.14٪**) و `browser` موفق (run `50283687705`، 11:16:21Z).

## v0.22.4 — تأیید زندهٔ کامل مسیر Quality Loop: بازبینی → اصلاح same-chat → بازبینی

### چرا این تست
- در تست‌های زندهٔ قبلی (v0.20.0 و دورهای اخیر) بازبینی Quality Loop همیشه `pass` (۱۰/۱۰) بود و
  مسیر اصلاح زنده فقط با rubric تزریقی trigger شده بود. این بار با بالا بردن موقت `quality_threshold`
  از ۸ به ۱۰ (سپس بازگردانی به ۸) و یک پرامپت فارسی/عددی چالشی، مسیر طبیعی «بازبینی → اصلاح → بازبینی»
  در یک Job واقعی اجرا شد.

### نتیجهٔ زنده (Job `8a283464`، `completed` در ۳۶۶٫۳s)
| مرحله | نتیجه |
|---|---|
| بازبینی ۱ (req `2cf865c8`, ۷۷٫۳s) | `overall=7`, `text=7`, `numbers=7`, `verdict=fix`؛ ایرادها: جداکنندهٔ هزارگان `,` لاتین به‌جای `٬` و درصد `%` به‌جای `٪` |
| اصلاح same-chat (req `b2a666d4`, ۱۱۶٫۶s) | تصویر جدید در همان چت `6b2516b2…` تولید شد (`ready_card` detect ۵۱٫۴s) |
| بازبینی ۲ (req `b41af9a4`, ۶۹٫۷s) | `overall=7`, `text=7`, `numbers=7`, `spelling=10`, `layout=10`, `verdict=fix`؛ فقط درصد لاتین باقی مانده («جداکنندهٔ هزارگان اصلاح شد») |
| پذیرش اصلاح | `improved()` با overall برابر و تعداد ایراد کمتر (۲→۱) اصلاح را پذیرفت: `refined=true`, `refine_method=same_chat`, `attempts=1`, `score=7`, `verdict=fix` |
| خروجی | تصویر نهایی PNG **۱٬۰۸۵٬۱۹۹ بایت** (`/api/images/8a283464…` HTTP 200، sha256 `ae5d753c…`)؛ `thinking high verified=1`؛ `error=None`؛ `completed=361`؛ `unknown=105` (۱۰۴ تاریخی + ۱ resolveشده)؛ `unresolved_unknown=0` |

### نکته‌ها
- Job با `quality_verdict=fix` همچنان `completed` است؛ Quality Loop مشورتی است، تصویر اصلاح‌شده را
  نگه می‌دارد و هیچ auto-retry/fail نمی‌کند.
- threshold موقت ۱۰ فقط برای trigger تست بود و بلافاصله به ۸ برگشت (`quality_gate=0` بدون تغییر).
- `improved()` در امتیاز برابر، «کاهش تعداد ایرادها» را بهبود می‌داند؛ این رفتار در این Job واقعاً مفید
  بود (ایراد درصد اصلاح نشد ولی هزارگان اصلاح شد و تصویر اصلاح‌شده پذیرفته شد).
- این نسخه فقط ثبت شواهد/مستندات است (بدون تغییر کد)؛ CI پس از push اجرا می‌شود.
- CI روی `d946719`: **سبز** — `static`، `full-suite` (لینوکس **537 passed, 1 skipped**، coverage **86.09٪**) و `browser` موفق (run `50285544696`، 11:28:54Z).

## v0.22.5 — رفع باگ متن نامرئی Overlay روی پس‌زمینهٔ روشن (جوهر تطبیقی)

### باگ واقعی که با تست زنده پیدا شد
- Job `4df70721` (پوستر سفید، `text_overlay=true`، `quality_rounds=1`، پرامپت با دو متن فارسی
  «خبر فوری ۱۵» و «۰۲۱-۱۲۳۴۵۶۷۸») در ۱۱:31–11:32Z در **۵۸٫۳s** `completed` شد؛ `quality_verdict=skipped`
  با `quality_meta` صریح (مسیر Overlay+Quality به‌صورت زنده تأیید شد) و `overlay_originals/<job>/original-1.bin`
  هم نوشته شد (۷۳۴٬۷۱۶ بایت).
- اما بررسی پیکسلی نشان داد تصویر نهایی (۳۰۹٬۰۴۶ بایت) با تصویر خام تقریباً یکسان است: **اختلاف حداکثر
  ۲ از ۲۵۵ در هر کانال و صفر پیکسل تغییر قابل‌مشاهده**. علت: `render()` همیشه با جوهر ثابت سفید
  `(255,255,255)` می‌نوشت و روی پوستر سفید، متن **نامرئی** بود. یعنی «overlay اجرا شده بود» ولی
  خروجیِ تضمین‌شده خوانا نبود — باگ واقعی در P3 (صحت خروجی) که تست‌های قبلی (پس‌زمینهٔ تیره) نمی‌گرفتند.
- تست‌های قبلی فقط روی تصویر تیره `(12,24,48)` رندر را چک می‌کردند و `out != raw` را می‌سنجیدند؛ روی
  تصویر سفید، خروجی نیز با raw فرق بایت داشت ولی هیچ پیکسل مرئی تغییر نکرده بود.

### رفع (v0.22.5)
- `hub/text_overlay.py::render`: برای هر متن، میانگین روشنایی (luminance) تصویر اصلی داخل کادر همان
  باند محاسبه می‌شود؛ اگر ≥ ۱۲۸ باشد جوهر تیره `(17,17,17)` و در غیر این صورت سفید `(255,255,255)`
  استفاده می‌شود. برای باند خالی/خطا fallback به میانگین کل تصویر. رندر همچنان deterministic است.
- تست‌ها: `tests/test_text_overlay_contrast.py` (۴ تست: پس‌زمینهٔ روشن → متن تیرهٔ قابل‌مشاهده با
  >۵۰۰ پیکسل تغییر؛ پس‌زمینهٔ تیره → متن سفید؛ پوستر دو‌بخشی تیره/روشن → انتخاب per-band؛ determinism).
  کل تست‌های مرتبط (text_overlay + quality_gate + execution + ux): **۷۲ passed**؛ ruff/mypy پاک.

### تأیید روی تصویر واقعی همان Job
- رندر مجدد `original-1.bin` واقعی (۷۳۴٬۷۱۶ بایت) با کد جدید و همان دو متن: diff پیکسلی از max **۲**
  به max **۲۳۸** و **۶۳٬۸۳۶** پیکسل تغییر قابل‌مشاهده رسید؛ extrema روشنایی تصویر ترکیبی `(17, 255)`
  -> متن تیره روی پوستر سفید خوانا شد. خروجی ۳۵۶٬۴۸۹ بایت PNG.

### باقی‌مانده / صادقانه
- پنل زنده در این دور restart نشد چون session دیگر WIP فعال و حجیمی روی
  `hub/gateway_patches.py` / `hub/patches/workspace_choose.js` / `hub/workspaces.py` /
  `tests/test_workspaces.py` دارد (~۵۳۰ خط)؛ برای اینکه کد نیمه‌تمام آن‌ها در پنل زنده بارگذاری نشود،
  restart به بعد از تثبیت WIP موکول شد. بنابراین تأیید زندهٔ Job جدید Overlay روی پوستر سفید پس از
  restart باقی‌مانده است؛ اما رندر روی تصویر خام واقعی همان Job اثبات شد.
- Job `4df70721` همچنان `completed` با تصویر نامرئی است (از قبل ثبت شده)؛ دیگر تصویر جدیدی با
  overlay نامرئی ساخته نشده. `overlay_originals` آن برای بازتولید/ممیزی باقی است.

### تست/انتشار
- CI روی commit تمیز لینوکس: **۵۴۱ passed، ۱ skipped**، coverage **86.06٪**؛ Node ۲۷/۲۷؛ نسخه
  `0.22.5`؛ seal؛ commit/push.
- CI: **CI روی `0d0ae69`: سبز** — هر سه job (`static`، `full-suite` لینوکس **541 passed, 1 skipped** با coverage **86.06٪**، `browser`) موفق (run `50287551524`، 11:40:59Z).
- بازنمره‌دهی: **۸٫۳/۱۰** (P3/output با رفع باگ واقعی متن نامرئی و تست‌های contrast تقویت شد؛ اما
  تأیید زندهٔ overlay پس از restart و soak ۲۴h و تست Business پس از cooldown همچنان باقی است).

## v0.22.6 — اثبات مسیر کامل Overlay روی تصویر واقعی و رویداد سهمیهٔ provider

### اثبات مسیر کامل Hub روی تصویر خام واقعی Job `4df70721`
- `original-1.bin` واقعی (۷۳۴٬۷۱۶ بایت) روی HTTP محلی سرو شد و `execution._apply_text_overlay`
  مستقیماً با همان دو متن فارسی («خبر فوری ۱۵» و «۰۲۱-۱۲۳۴۵۶۷۸») فراخوانی شد:
  - `errors=[]`؛ `url` حذف و `b64_json` جایگزین؛ audit در `overlay_originals/<job>/original-1.bin`
    نوشته شد؛ خروجی PNG **۳۵۶٬۴۸۹ بایت**.
  - diff پیکسلی با تصویر خام: max **۲۳۸** و **۶۳٬۸۳۶** پیکسل با تغییر قابل‌مشاهده؛ extrema روشنایی
    `(17, 255)` → متن تیره روی پوستر روشن خواناست (قبلاً max ۲ و ۰ پیکسل).
- یعنی مسیر کامل Hub (دانلود → رندر → audit → b64) با کد تطبیقی v0.22.5 روی تصویر واقعی درست است؛
  فقط Job زندهٔ جدید پس از restart/بازشدن سهمیهٔ provider باقی مانده است.

### رویداد سهمیهٔ provider (12:00Z)
- تلاش برای Job زندهٔ Overlay روی «Thomas Plus» (`2b0f239f`) در **۲۲٫۴ ثانیه** با `rate_limited`
  پایان یافت. پاسخ ChatGPT: «There's not enough usage available on your plan to create images right
  now, but more will be available after 4:45 PM». gateway cooldown را **۷۵ دقیقه** تا `13:15:00Z`
  پارس کرد (۴:۴۵ بعدازظهر Tehran = 13:15Z) و Hub حساب را تا همان زمان cooldown کرد.
- اکنون هر دو اکانت (Personal و Business) تا `13:15Z` در cooldown هستند (`accounts_cooldown=2`)؛
  `rate_limited` ۶→۷؛ `unknown` روی ۱۰۵ ثابت (هیچ `unknown` جدید)؛ `unresolved_unknown=0`.
- رفتار مطلوب: fast-fail → `rate_limited` + cooldown + بدون auto-retry؛ provider سهمیهٔ تصویر هر دو
  ورک‌اسپیس را تا 4:45PM محدود کرده است.

### وضعیت زنده (12:00Z) و soak
- پنل `0.23.0` (WIP commit‌نشدهٔ session دیگر روی `gateway_patches`/`workspace_choose`/`workspaces`/
  `test_workspaces`/`package.json` بارگذاری شده؛ من به آن دست نزدم و commit نکردم)؛ هر دو اکانت
  `online/connected/paid`؛ `accounts_cooldown=2`؛ `selftest` ۱۶ PASS/۳ WARN/۰ FAIL؛ `audit` ۱۱/۱/۰.
- soak (PID 48588) تا `11:58Z`: ۹۲ چرخه، ۹۲ reachable، ۰ unreachable، ۵ `login_issue` گذرا
  (restart پنل)، ۱ gap خواب میزبان ۳۱۰٫۴m، `effective_hours=7.54` (پوشش ۵۹٫۳٪).
- این نسخه فقط ثبت شواهد/مستندات است (بدون تغییر کد)؛ CI پس از push اجرا می‌شود.

## v0.22.7 — خوانایی Overlay روی تصاویر شلوغ: نمونه‌گیری از مستطیل متن + حاشیهٔ خودکار

### شکاف باقی‌مانده از v0.22.5
- در v0.22.5 انتخاب جوهر تطبیقی از میانگین روشنایی **کل کادر باند** بود؛ اگر در پس‌زمینهٔ روشن
  یک سوژهٔ تیره وسط متن می‌افتاد (یا پس‌زمینه شلوغ/راه‌راه بود)، جوهر تیره روی سوژه نامرئی می‌شد یا
  لبه‌های متن روی جزئیات گم می‌شدند.

### رفع (v0.22.7)
- `hub/text_overlay.py::_text_ink(image, rect)`:
  - روشنایی و انحراف معیار را از **مستطیل دقیق متن** (جای واقعی glyphها پس از layout) می‌خواند؛
    آستانهٔ جوهر ۱۳۶ (`(17+255)/2`): تیره روی روشن، سفید روی تیره.
  - اگر stddev روشنایی مستطیل ≥ ۳۵ (پس‌زمینهٔ شلوغ/تکسچر) باشد، متن با `stroke_width=2` و
    `stroke_fill` رنگ مخالف کشیده می‌شود؛ باندهای تخت بدون حاشیه می‌مانند (ساختار بصری تغییر نمی‌کند).
  - خطا در آماره هرگز overlay را fail نمی‌کند (fallback امن)؛ خروجی deterministic است.
- تست‌ها: `tests/test_text_overlay_busy.py` (۳ تست: سوژهٔ تیره در وسط پوستر روشن → متن خوانا در همان
  ناحیه و بیرون آن دست‌نخورده؛ پس‌زمینهٔ راه‌راه → حاشیه و تغییر قابل‌مشاهده + determinism؛ قرارداد
  `_text_ink`). overlay+quality_gate: **۴۳ passed**؛ overlay+contrast+quality: ۴۳؛ ruff/mypy پاک.
- **تأیید روی تصویر واقعی Job `4df70721`:** مسیر کامل `_apply_text_overlay` روی `original-1.bin`
  واقعی (۷۳۴٬۷۱۶ بایت) با کد جدید: `errors=[]`؛ PNG **۳۵۷٬۴۸۳ بایت**؛ diff max **۲۳۸** و
  **۶۳٬۸۲۵** پیکسل تغییر قابل‌مشاهده؛ extrema `(17,255)`.

### باقی‌مانده / صادقانه
- هر دو اکانت (Personal و Business) تا `13:15Z` در cooldown provider هستند؛ Job زندهٔ Overlay سفید
  روی پنل (`0.23.0` از WIP session دیگر) پس از `13:15Z` اجرا و پیکسل‌های متن تیره تأیید می‌شود.
- WIP session دیگر (session snapshot ورک‌اسپیس‌ها: `gateway_patches.py`، `workspace_choose.js`،
  `workspaces.py`، `test_workspaces.py`، `package.json=0.23.0`) هنوز commit‌نشده است؛ من فقط فایل‌های
  خودم را commit کردم و نسخهٔ `package.json` در commit من `0.22.7` است (blob تمیز، working tree WIP
  دست‌نخورده) و seal را از worktree تمیز ساختم.

### تست/انتشار
- CI روی commit تمیز لینوکس: **۵۴۴ passed، ۱ skipped**، coverage **86.05٪**؛ Node ۲۷/۲۷؛ نسخه
  `0.22.7`؛ seal؛ commit/push.
- CI: **CI روی `62b4e17`: سبز** — هر سه job (`static`، `full-suite` لینوکس **544 passed, 1 skipped** با coverage **86.05٪**، `browser`) موفق (run `50293565465`، 12:19:35Z).
- بازنمره‌دهی: **۸٫۳/۱۰** (P3/output با خوانایی روی تصاویر شلوغ و سوژهٔ تیره کامل‌تر شد و روی تصویر
  واقعی اثبات شد؛ اما تأیید Job زندهٔ Overlay پس از cooldown، تست Business، و soak ۲۴h باقی است).
## v0.23.0 — بهینه‌سازی لاگین/ساخت سشن: یک لاگین، سوییچ به Business و Personal، فقط سشن‌های پولی

### درخواست
- «لاگین و ساخت سشنش را بهینه کن؛ یک‌بار لاگین کند و یک‌بار به Business و یک‌بار هم به Personal سوییچ
  کند و حتماً باید غیر Free باشد.»
- سؤال دوم: «آیا از اکانت‌های Free هم می‌توانیم پول در بیاوریم و عکس بسازیم؟» — پاسخ در بخش «نظر دربارهٔ
  اکانت‌های Free» پایین‌تر.

### پیاده‌سازی
- **پچ `hub/patches/workspace_choose.js`:**
  - `ninja:workspace-scan` حالا یک صفحهٔ موقت را بین ورک‌اسپیس‌ها بازاستفاده می‌کند و به‌جای sleep
    ثابت ۴٫۵s، با polling تا ۱۵s منتظر متن `Plan …` در Settings می‌ماند.
  - سوییچ ورک‌اسپیس در اسکن همیشه با **UUID دقیق دکمهٔ chooser** انجام می‌شود (`_account=<UUID>`).
    این یک باگ واقعی بود که در تست زنده دیده شد: استفاده از alias `_account=personal` هنگام سوییچ
    از Business باعث شد Settings برای Personal هم Business نمایش دهد و پلن منبع `business` ذخیره شود.
    با UUID واقعی (`7dc061e0-…`) Personal دوباره `Plus` خوانده شد.
  - تنها اگر پلن Settings همان workspace پولی باشد (`PAID_PLANS`) `context.storageState({path})` در
    `gateway/auth/workspaces/<key>.json` (key: `personal` یا UUID؛ 0600) ذخیره می‌شود. برای Free/unknown
    هیچ snapshot نوشته نمی‌شود، snapshot قبلی همان workspace حذف و در پایان فایل‌های غیرپولی/قدیمی هم
    prune می‌شوند. کوکی ورک‌اسپیس انتخاب‌شده بازیابی و سپس `saveSession()` سشن منبع ذخیره می‌شود.
  - مارکر `ninja:workspace-session-snapshot-v2` اجباری شد تا workerهای موجود upgrade شوند؛
    `_patch_workspace_choose` تمام بلوک‌های قدیمی chooser/scan (شامل scan تکراریِ باقی‌مانده از
    upgrade قدیمی در worker زنده) را حذف و asset جدید را یک‌بار درج می‌کند.
- **`hub/workspaces.py`:**
  - `workspace_session_path` / `_read_paid_snapshot`: فقط snapshot یک ورک‌اسپیس `paid` با کوکی
    `_account` منطبق پذیرفته می‌شود (Personal: UUID chooser یا `personal`؛ Business: UUID دقیق).
  - `_prune_session_snapshots`: snapshotهای Free/unknown/قدیمی حذف می‌شوند.
  - `_install_session_snapshot`: نصب اتمیک snapshot روی `gateway/auth/session.json` sibling.
    در ساخت sibling جدید پیش از insert ردیف نصب می‌شود؛ sibling قدیمی و متوقف که `session.json` ندارد
    هم ترمیم می‌شود؛ اگر worker در حال اجرا باشد overwrite نمی‌شود. نبود/خرابی snapshot همان
    auto-login هدفمند قبلی را نگه می‌دارد.
  - `account.workspace_added` فقط فیلد `session_snapshot: true/false` را اضافه می‌کند.
- **تست‌ها:** `tests/test_workspaces.py` (۱۲ تست) — snapshot فقط paid، prune Free/stale، رد کوکی
  اشتباه، ترمیم sibling متوقف بدون session، عدم بازنویسی worker فعال، پذیرش UUID/alias برای Personal،
  و upgrade حذف scan تکراری؛ JS scan test `pages==1` و فقط دو snapshot پولی را assert می‌کند.
  کل suite محلی: **545 passed, 2 skipped**، coverage `86.84%`.

### تأیید زنده (2026-12-18)
- هر دو worker متوقف و `session.json` هر دو حذف شد (auto-login اکانت Business برای تست fallback دست‌نخورده
  ماند). سپس فقط منبع Personal Start شد:
  - **یک** `[auto-login] Starting headless login...` (count=1) → TOTP → chooser Personal →
    `Workspace plan probed: business … Business [paid session saved]` و
    `Workspace plan probed: personal … Plus [paid session saved]` →
    `Workspace scan complete in 18407 ms; paid workspace sessions: 2` → `Session saved`.
  - snapshotها: `workspaces/ae73f19f-…json` با `_account=ae73f19f-…` و `workspaces/personal.json` با
    `_account=7dc061e0-…`؛ سشن منبع `_account=personal`.
  - منبع در `+72.6s` `connected`؛ snapshot در `+82.5s` نصب؛ با Start دستی Business، worker آن با
    **هیچ auto-login** (`written 0 auto-login starts`) در `+17.4s` `connected` شد و log
    `[startup] session ready — state=in` را نشان داد. کل زمان از شروع منبع تا اتصال هر دو **۱۱۰٫۰s**
    (در v0.22 لاگین کامل جدا برای sibling حدود ۸۸s دیگر لازم بود).
  - وضعیت نهایی: `health`: `version=0.23.0`, `accounts=2`, `accounts_paid=2`,
    `accounts_free_plan=0`, `accounts_plan_stale=0`, `running_workers=2`;
    `Thomas Plus`: پلن `plus/paid`, `online/connected`, identity verified, workspace `personal`;
    `Thomas Plus · Không gian làm việc của GDC`: پلن `business/paid`, `online/connected`,
    identity verified, workspace `ae73f19f-…`.
  - در لحظهٔ ثبت provider هر دو حساب را تا `2026-12-18T13:15:00Z` روی cooldown داشته
    (`accounts_cooldown=2`)؛ `selftest`: **17 PASS / 3 WARN / 0 FAIL** (همهٔ WARNها فقط cooldown provider؛ وضعیت سشن/لاگین سالم است). این نسخه
    عکس‌سازی جدیدی انجام نداده است.
- **CI این commit:** `run `50296785360` — **success**؛ CI Linux: 546 passed، 1 skipped، coverage 86.05٪؛ local Windows: 545 passed، 2 skipped، coverage 86.84٪`

### نظر دربارهٔ اکانت‌های Free برای «پول درآوردن / عکس ساختن»
- **نه؛ به نظر من روی Free نباید کسب‌وکار/خط تولید بنا کرد.** سه دلیل:
  1. **سهمیه و پایداری:** Free/Guest سهمیهٔ بسیار محدود و ناپایدار دارد (و در یافته‌های زندهٔ همین
     سامانه، workspace شخصی/Free در برابر workspace پولی Business/Plus جدا بررسی می‌شود)؛ برای فروش
     تصویر یا حجم قابل‌اتکا کافی نیست و هر لحظه rate-limit/cooldown می‌گیرد.
  2. **ریسک سیاست‌ها/بن:** اتوماسیون رابط وب ChatGPT غیررسمی است و Free با محدودیت‌های سخت‌گیرانه‌تر
     و ریسک تعلیق حساب همراه است؛ درآمدی که به حساب‌های Free متکی باشد شکننده و در معرض از دست‌رفتن
     یک‌شبه است.
  3. **سیاست خود شما و همین Hub:** قبلاً تأکید کردید «با اکانت Free کار نکن اصلاً»؛ Hub هم فقط
     `PAID_PLANS` را dispatch می‌کند و Free را خودکار حذف می‌کند. تغییر این سیاست توصیه نمی‌شود.
- **مسیر منطقی درآمد:** فروش خروجی به مشتری با اکانت‌های **پولی** (Plus/Business/Pro) و مدیریت
  سهمیه/cooldown؛ Free حداکثر برای تست دستی/یادگیری، نه موتور کسب‌وکار. (اگر ChatGPT برای Free چند
  تصویر آزمایشی هم بدهد، نه تضمینی است و نه مبنای قیمت‌گذاری/تعهد به مشتری.)

## v0.23.1 — تأیید زندهٔ Overlay تطبیقی و نخستین تولید موفق روی ورک‌اسپیس Business

### تأیید زندهٔ Overlay پس از انقضای cooldown (13:15Z)
- Job `75480a1b` (`text_overlay=true`, `quality_rounds=1`، «Thomas Plus») در **۵۵٫۴s** `completed` شد:
  - `quality_verdict=skipped` با `quality_meta` صریح؛ `thinking_requested/applied=high`,
    `thinking_verified=1`؛ `error=None`؛ PNG نهایی **۴۷۷٬۹۲۹ بایت**.
  - خام (`original-1.bin`) **۸۷۵٬۳۸۳ بایت** → نهایی ۴۷۷٬۹۲۹؛ **diff_max=۲۳۷**، **۶۳٬۸۳۶ پیکسل**
    تغییر قابل‌مشاهده؛ extrema روشنایی `(0, 255)`.
  - مدل به‌جای پوستر سفید، پوستر **تیره** ساخت؛ کد تطبیقی درست جوهر **سفید** را انتخاب کرد و متن
    فارسی روی تصویر خوانا/شارپ است (بازبینی تصویری انجام شد). بنابراین انتخاب خودکار جوهر روی یک Job
    زنده واقعی تأیید شد؛ حالت پوستر **سفید** با جوهر تیره نیز روی `original-1.bin` واقعی Job
    `4df70721` (diff ۲۳۸ / ۶۳٬۸۲۵ پیکسل، extrema `(17,255)`) و تست‌های contrast/busy اثبات شده است.

### نخستین تولید موفق روی ورک‌اسپیس Business
- Job `febc3757` روی حساب Business (`b78b3f43…`, workspace `ae73f19f-…`, Business/paid) که worker آن
  idle بود در **۴۸٫۳s** `completed` شد: ۱ تصویر PNG **۶۰۹٬۵۹۸ بایت** (HTTP 200)، `thinking high
  verified=1`, `error=None`.
- لاگ worker: `[startup] session ready — state=in` و بدون auto-login کامل → سشن snapshot که در
  لاگین واحد v0.23.0 ساخته و روی sibling متوقف نصب شده بود درست استفاده شد؛ `ready_card` detect
  ۱۴٫۶s + extract ۲٫۳s. این نخستین تولید واقعی روی ورک‌اسپیس Business پس از رفع cooldown است.
- جمع‌ها: `completed` ۳۶۲→**۳۶۴**؛ `unknown=105` ثابت؛ `unresolved_unknown=0`؛ `rate_limited=7`؛
  `accounts_cooldown=0`؛ هر دو اکانت `online/connected/paid`.

### تست محلی، watch و soak
- اجرای کامل محلی روی درخت تمیز v0.23.0: **۵۴۵ passed، ۲ skipped** در ۱۰m۵۸s، coverage **۸۶٫۸۶٪**
  (گیت ۸۳٪)؛ CI لینوکس: **۵۴۶ passed، ۱ skipped**، coverage **۸۶٫۰۵٪**.
- `watch.py --once` در حالت cooldown هر دو اکانت، هشدار `provider_cooldown` را تولید کرد
  («All 2 paid account(s) are in provider cooldown; dispatch waits…») — تأیید زندهٔ v0.21.7.
- این نسخه فقط ثبت شواهد/مستندات است (بدون تغییر کد)؛ CI پس از push اجرا می‌شود.

## v0.23.2 — تأیید زندهٔ نهایی Overlay روی پوستر سفید (جوهر تیره) و جمع‌بندی P3

### Job زندهٔ `7a927daf` (پوستر سفید خالص)
- پرامپت با تأکید «Solid pure white background (#FFFFFF) … blank except empty center» + دو متن فارسی،
  `text_overlay=true`, `quality_rounds=0`, روی «Thomas Plus».
- `completed` در **۴۷٫۸ ثانیه** (13:26:41Z→13:27:28Z): ۱ تصویر، `thinking_requested/applied=high`,
  `thinking_verified=1`, `error=None`.
- **تحلیل پیکسلی تصویر واقعی:** خام `original-1.bin` ۵۳۰٬۳۳۸ بایت با میانگین روشنایی **۲۵۳٫۹** و
  **۱۰۰٪ پیکسل روشن (>۲۰۰)** → پس‌زمینه واقعاً سفید؛ تصویر نهایی ۲۵۱٬۲۲۱ بایت؛ **diff_max=۲۳۸**،
  **۶۳٬۸۳۶ پیکسل** تغییر قابل‌مشاهده؛ extrema `(17, 255)`؛ ۳٫۸٪ پیکسل تیره (<۸۰) و ۹۵٫۹٪ روشن (>۲۴۰).
  بازبینی تصویری: متن «خبر فوری ۱۵» و «۰۲۱-۱۲۳۴۵۶۷۸» با جوهر تیره روی سفید، خوانا و شارپ.
- این نخستین Job زنده‌ای است که **مسیر جوهر تیره روی پس‌زمینهٔ سفید** را در تولید واقعی trigger کرد؛
  Job `75480a1b` مسیر جوهر سفید روی پوستر تیره را تأیید کرده بود. تست‌های contrast/busy هم هر دو
  حالت و تصاویر شلوغ/سوژهٔ تیره را قطعی پوشش می‌دهند.

### جمع‌بندی کامل شواهد P3 (Output Correctness)
| مسیر | شاهد زنده | شاهد تست |
|---|---|---|
| Overlay تیره → جوهر سفید | `75480a1b` (۴۷۷٬۹۲۹ بایت، diff ۲۳۷، متن سفید خوانا) | `test_text_overlay_contrast.py` |
| Overlay سفید → جوهر تیره | `7a927daf` (۲۵۱٬۲۲۱ بایت، diff ۲۳۸، ۳٫۸٪ پیکسل تیره) | `test_text_overlay_contrast.py` |
| Overlay روی تصویر شلوغ/سوژهٔ تیره | مسیر کامل روی `original-1.bin` واقعی `4df70721` (diff ۲۳۸ / ۶۳٬۸۲۵ px) | `test_text_overlay_busy.py` |
| Quality Loop pass | `a74f5947`, `a3c3a0c1` (۱۰/۱۰) | `test_quality_gate.py` |
| Quality Loop fix → same-chat → review | `8a283464` (attempts=1, refined=true, same_chat) | `test_execution_quality.py` |
| Overlay + Quality skip | `4df70721`, `75480a1b` (`quality_verdict=skipped`) | `test_quality_gate.py` |

### وضعیت زنده و انتشار
- `completed=365`؛ `unknown=105` (تاریخی/resolveشده)؛ `rate_limited=7`؛ `accounts_cooldown=0`؛
  `unresolved_unknown=0`؛ هر دو اکانت `online/connected/paid`.
- این نسخه فقط ثبت شواهد/مستندات است (بدون تغییر کد)؛ CI پس از push اجرا می‌شود.

## v0.23.3 — جلوگیری از خواب میزبان در soak طولانی (`scripts/keep_awake.py`)

### مشکل واقعی
- میزبان ویندوزی روی AC با timeout یک‌ساعتهٔ idle می‌خوابد؛ پروسهٔ busy soak آن را «فعالیت کاربر»
  حساب نمی‌کند. در همین soak ۲۴h یک gap **۳۱۰ دقیقه‌ای** (00:21Z→05:31Z، `gap_s=` در CSV) ثبت شد و
  `effective_hours` را پایین آورد. `powercfg /requests` هم بدون admin قابل بررسی نیست.

### ابزار جدید (v0.23.3)
- `scripts/keep_awake.py`: بدون admin و بدون تغییر power scheme،
  `SetThreadExecutionState(ES_SYSTEM_REQUIRED|ES_CONTINUOUS)` (`0x80000001`) را برای `--hours` نگه
  می‌دارد و در خروج/Ctrl+C فقط `ES_CONTINUOUS` را برمی‌گرداند (AWAYMODE درخواست نمی‌شود).
  - `--tick` هر ۶۰s یک خط `awake remaining_min=…` در `--log` می‌نویسد؛ `--dry-run` فقط flags را
    چاپ می‌کند. روی لینوکس/مک فقط راهنمای `systemd-inhibit`/`caffeinate` را چاپ می‌کند و نمی‌خوابد.
  - `soak.py --analyze` همچنان تنها منبع حقیقت gap/effective coverage است.
- **تست‌ها:** `tests/test_keep_awake.py` (۶ تست: flags؛ نگه‌داشتن/آزادکردن درخواست + heartbeat؛
  پاک‌کردن درخواست هنگام KeyboardInterrupt؛ راهنمای غیرویندوز بدون sleep؛ dry-run؛ رد hours غیرمثبت).
  در حین تست یک باگ واقعی پیدا و رفع شد: `run()` به‌جای `sleep` تزریقی از `time.sleep` سراسری استفاده
  می‌کرد و تست ۳۰ دقیقه معطل شد. اجرا: **۶ passed**؛ ruff پاک.
- **استفادهٔ عملی در این soak:** پس از 13:37Z با `--hours 10.5 --tick 60
  --log data/soak/keep_awake.log` راه‌اندازی شد (PID 7316) تا ~00:08Z یعنی پس از پایان soak در
  `23:15:40Z`؛ در صورت نیاز با بستن پروسه/`taskkill /PID 7316 /F` متوقف می‌شود.

### وضعیت زنده (13:40Z)
- `accounts=2`, `accounts_paid=2`, هر دو `online/connected/paid`, `accounts_cooldown=0`,
  `unresolved_unknown=0`, `completed=365`, `unknown=105` (تاریخی/resolveشده), `rate_limited=7`.
- `selftest`: **۱۸ PASS / ۰ WARN / ۰ FAIL**؛ `audit`: ۱۱ PASS/۱ WARN/۰ FAIL.
- دیسک: `C:` ~۲٫۷GB آزاد (فشرده)، `D:` ~۲۸٫۵GB؛ RAM آزاد ~۱GB.
- soak (PID 48588): تا 13:34Z **۱۱۰ چرخه، ۱۱۰ reachable، ۰ unreachable**، ۷ `login_issue` گذرا،
  `effective_hours=9.05` (پوشش ۶۳٫۶۳٪ از ۱۴٫۲۲h پنجره)؛ ۳ probe قبلی موفق.

### انتشار
- این نسخه ابزار جدید + تست دارد؛ CI روی commit تمیز لینوکس: **۵۵۲ passed، ۱ skipped**، coverage
  **86.14٪**؛ Node ۲۷/۲۷؛ نسخه `0.23.3`؛ seal؛ commit/push.
- CI: **CI روی `cb88866`: سبز** — هر سه job (`static`، `full-suite` لینوکس **552 passed, 1 skipped** با coverage **86.14٪**، `browser`) موفق (run `50306987022`، 13:41:41Z).
- بازنمره‌دهی: **۸٫۴/۱۰** (قابلیت اطمینان soak/observability بهتر شد: ابزار پیشگیری از خواب میزبان با
  تست و استفادهٔ عملی؛ اما soak ۲۴h هنوز ~۹٫۵ ساعت باقی دارد و gap قبلی جبران‌ناپذیر است؛ مسیرهای
  fast-fail متن→Edit و modal همچنان فقط unit/Node تست شده‌اند).

## v0.23.4 — هشدار doctor برای فضای کم درایو سیستم (`C:`) و ثبت تست کامل محلی

### شکاف واقعی
- درایو سیستم (`C:`) در این میزبان فقط ~۲٫۵GB آزاد داشت (در حالی که `D:` دیتا ~۲۹GB آزاد بود) و
  `doctor` هیچ هشداری برای `C:` نمی‌داد؛ حادثهٔ ۲۰۲۶-۱۲-۱۷ (vendor/outage) با پر شدن `C:` شروع شده بود و
  pip/npm/vendor/Chrome temp همچنان روی درایو سیستم می‌نویسند.

### رفع (v0.23.4)
- `scripts/doctor.py`: `system_drive_warning(free_mb, warn_mb=4096)` (تابع خالص) + `check_system_drive()`
  که فضای آزاد درایو سیستم (`%SystemDrive%` ویندوز، `/` جای دیگر) را می‌خواند و زیر ۴۰۹۶MB **WARN**
  می‌دهد (هرگز FAIL؛ خطای خواندن درایو هم WARN). در `main()` بعد از `check_ports()` ثبت شد.
- **تأیید زنده:** اجرای `python scripts/doctor.py` اکنون
  `[WARN] system drive: C:\ 2533 MB free … (< 4096 MB)` را نشان می‌دهد → **۲۵ pass / ۲ warn / ۰ fail**
  (RAM budget + system drive).
- **تست‌ها:** `tests/test_doctor_system_drive.py` (۴ تست: آستانه‌ها/ورودی بد؛ WARN و OK با monkeypatch
  `disk_usage`؛ درایو ناخوانا → WARN؛ ثبت‌شدن چک در `main()`). ۴ passed؛ ruff پاک.
- **اجرای کامل محلی روی درخت تمیز v0.23.3:** **۵۵۱ passed، ۲ skipped** در ۹m۴۹s، coverage **۸۶٫۷۵٪**
  (گیت ۸۳٪)؛ CI لینوکس: ۵۵۲ passed/۱ skipped، coverage ۸۶٫۱۴٪.
- `keep_awake` (PID 7316) و `soak` (PID 48588) زنده‌اند؛ هشدار C: نیز ثبت شد.

### تست/انتشار
- CI روی commit تمیز لینوکس: **۵۵۶ passed، ۱ skipped**، coverage **86.12٪**؛ Node ۲۷/۲۷؛ نسخه
  `0.23.4`؛ seal؛ commit/push.
- CI: **CI روی `5b62b2c`: سبز** — هر سه job (`static`، `full-suite` لینوکس **556 passed, 1 skipped** با coverage **86.12٪**، `browser`) موفق (run `50310107334`، 13:59:58Z).
- بازنمره‌دهی: **۸٫۴/۱۰** (پایداری عملیاتی/observability: هشدار فضای درایو سیستم که مستقیماً ریشهٔ
  حادثهٔ قبلی بود؛ اما soak ۲۴h هنوز ~۹ ساعت باقی دارد و C: همچنان فشرده است).

## v0.23.5 — هشدار `watch.py` برای فضای کم درایو سیستم (opt-in) + تأیید بهبود C:

### تکمیل هشدار درایو سیستم
- `doctor.py` (v0.23.4) فقط دستی اجرا می‌شود؛ اکنون `scripts/watch.py` هم می‌تواند در پایش خودکار
  (timer/webhook) فضای درایو سیستم محلی را رصد کند:
  - `--system-drive-min-mb` (پیش‌فرض `0` = خاموش). با مقدار مثبت (مثلاً ۴۰۹۶)، اگر فضای آزاد درایو
    سیستم از آن کمتر باشد هشدار `system_drive_low` می‌دهد: «<label> has only N MB free (< M MB);
    pip/npm/Chrome temp files can fail when it fills. The Hub's data volume may still be fine.»
  - فضای درایو از `shutil.disk_usage` روی خود میزبان خوانده می‌شود (`system_drive_free_mb()`,
    `system_drive_label()`؛ فقط‌خواندنی و بدون خطا)، پس سالم‌بودن `disk_free_mb` پنل (حجم دیتا) مانع
    دیده‌شدن پرشدن `C:` نمی‌شود. `health=None` همچنان فقط `unreachable` برمی‌گرداند.
- تست‌ها: `tests/test_wave4_ops.py` (+۲ تست: opt-in gate/آستانه/مقدار نامعلوم/unreachable و helper
  دیسک؛ `C:`=2500MB → `system_drive_low`؛ 5943MB → هیچ). کل تست‌های watchی: ۵ pass؛ ruff پاک.

### تأیید زنده و وضعیت
- `watch.py --once --system-drive-min-mb 4096`: با `C:` ~۵٫۹GB آزاد آلارم درایو نداد (فقط
  `effort_downgrade` تاریخی ۵ Job)؛ شبیه‌سازی `evaluate` برای 2500MB → `system_drive_low`؛ helper
  روی میزبان `C:\` و ۵۶۱۷MB.
- `C:` از ۲٫۵GB به ~۶GB رسیده (آزادسازی سیستم)؛ `doctor` اکنون **۲۵ pass / ۱ warn (RAM) / ۰ fail**
  و `[PASS] system drive: C:\ 5943 MB free` است.
- `keep_awake` (PID 7316) تا ~`00:08Z` و `soak` (PID 48588) تا `23:15:40Z` زنده‌اند؛ soak تا
  `14:04Z`: ۱۱۸ خط CSV، ۰ unreachable.

### تست/انتشار
- نتیجهٔ CI مستقل برای ۰٫۲۳٫۵ در این گزارش ثبت نشده است.
- بازنمره‌دهی: **۸٫۴/۱۰** (هشدار خودکار فضای درایو سیستم در watch تکمیل شد؛ `C:` موقتاً بهتر شد
  ولی هنوز بالقوه فشرده‌پذیر است؛ soak ۲۴h ~۹ ساعت باقی دارد).

## v0.23.6 — بازیابی پورت و پیگیری درخواست تصویر

- هنگام راه‌اندازی پردازشگر متوقف، هاب در صورت اشغال پایدار پورت، پورت آزاد دیگری انتخاب می‌کند. جابه‌جایی به بررسی وضعیت کارهای فعال و مقدار قبلی پورت وابسته است. پردازشگر حساب دیگری نباید متوقف شود.
- تکرار درخواست با همان حساب، کلید، مرجع و پارامترها تا وقتی رکورد کار وجود دارد همان رسید را برمی‌گرداند. این بررسی پس از پاک شدن مرجع موقت هم کار می‌کند. درخواست متفاوت با همان کلید خطای ۴۰۹ و درخواست جدید با مرجع منقضی خطای ۴۲۲ می‌گیرد.
- این نسخه تغییر هشدار اختیاری فضای درایو سیستم از ۰٫۲۳٫۵ را نیز دارد. آزمون‌های بازیابی پورت در `tests/test_worker_port_recovery.py` و آزمون تکرار درخواست پس از حذف مرجع در `tests/test_uploads.py` قرار دارند.
- در آزمون زندهٔ پیش از انتشار روی میزبان اختصاصی، برای دو درخواست مستقل با تکرار هر کدام، دو خروجی و دو فراخوانی ساخت ثبت شد. این مشاهده محدود به همان اجراست. اگر نتیجهٔ upstream نامعلوم است، درخواست تازه را خودکار ارسال نکنید.

## تغییرات هاب ۰٫۲۴

در ۰٫۲۴ حذف خودکار حساب بر اساس پلن متوقف شد. نتیجهٔ آزمون مصنوعی ویندوز روی ۳۲ حساب، ۵۶۰ ارسال مجاز و ۸۰ مورد مسدود بود. از ۱۰۰ درخواست مصنوعی با چهار اجرای هم‌زمان، ۹۹ فایل با بایت یکسان برگشت و تنها پاسخ عمداً قطع‌شده نامعلوم ماند. این اعداد ظرفیت مرورگر واقعی یا تضمین ارائه‌دهنده نیستند.

## راهنمای دومرحله‌ای Qwen روی VPS

ورود مستقل با Qwen-Login.cmd از انتخاب درخواست جدا شد. برای یک کار انتخابی Qwen، راهنمای محلی، رفرنس کنترل‌شده و کادر تحویل پرامپت از مرحلهٔ تحلیل به مرحلهٔ تصویر آماده می‌شود. هیچ نام مدلی از روی خروجی حدس زده نمی‌شود و تولید واقعی با حساب هنوز بررسی نشده است.

## ورود Qwen در پنل خصوصی

دکمهٔ ورود در Accounts و Web providers پروفایل موجود Qwen روی VPS را باز می‌کند. مسیر جدید فقط در نصب خصوصی مجهز به نمایشگر و سوکت systemd فعال است. آزمون سرور تا اتصال RFB، رد اتصال دوم، رد استفادهٔ دوباره و خروج انجام شد. احراز هویت در Qwen و تولید تصویر به این آزمون تعلق ندارند.

## رمز پنل

بررسی رمز با scrypt و نمک مستقل اضافه شد. ورود با مقدار ذخیره‌شدهٔ هش پذیرفته نمی‌شود. کنترل طول رمز خام در پیکربندی و محدودیت تلاش‌های ورود حفظ شده‌اند. فرم ورود اعتبارسنجی را به سرور واگذار می‌کند.

## پنجرهٔ محلی Qwen و بازگشت به کار

در Accounts و Studio می‌توان وب‌سایت Qwen را روی دستگاه فعلی باز کرد. لینک بازگشت را هاب برای هر تصویر در انتظار می‌سازد. این لینک فقط کارت همان تصویر را پس از ورود مدیر پیدا می‌کند. تولید و وارد کردن فایل دستی است. ورود محلی وضعیت احراز هویت مرورگر سرور را تغییر نمی‌دهد.

آزمون آفلاین tests/qwen_local.cjs در Chrome لینوکس با عرض‌های ۳۹۰ و ۱۴۴۰ پیکسل، جداسازی پاپ‌آپ، بازگشت پس از ورود مدیر، قطع دسترسی به کلیپ‌بورد، مسدودشدن پنجره، لینک نامعتبر و درخواست ناموجود را پوشش می‌دهد. این آزمون صحت کپچای سرویس را ارزیابی نمی‌کند.

## ورود مستقیم Qwen در همان تب

دکمهٔ اصلی در Accounts و Studio نمایشگر پروفایل خصوصی VPS را در همان تب باز می‌کند. مسیر دستی در مرورگر محلی جداست. هر دو و فهرست سرویس‌ها به https://chat.qwen.ai/ اشاره می‌کنند. مسیر /#qwen بدون اجرای خودکار، کارت حساب را باز می‌کند. اتصال نمایشگر، تأیید هویت Qwen نیست. کاربر باید ورود و کپچا را در وب‌سایت تکمیل کند.

تست tests/qwen_local.cjs در Chrome با شبکهٔ بسته از نمایشگر شبیه‌سازی‌شده استفاده می‌کند. مسدود بودن پاپ‌آپ، کلیک تکراری، بلیت نامعتبر، بازگشت به پنل و تنظیم اندازهٔ نمایشگر بررسی می‌شود.

## نمایش حساب Qwen در پنل

مرورگر ورود و بررسی وضعیت از پروفایل اختصاصی VPS و قفل واحد استفاده می‌کنند. خروج از نمایشگر پنل یک بررسی غیرهم‌زمان شروع می‌کند. شمارنده‌های رابط و کارت وب به آخرین تأیید متکی‌اند. پلن از نشان داخل منوی حساب خوانده می‌شود. ثبت پروفایل وب به معنی امکان تولید یا پذیرش درخواست‌های صف خودکار ChatGPT نیست. آزمون‌های مرورگر از داده‌های آزمایشی استفاده می‌کنند.
