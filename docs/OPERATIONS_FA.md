# بهره‌برداری، ظرفیت و حالت‌های خرابی — Ninja Image Hub v0.6

## اولویت، مصرف حافظه و تحویل وب در ۰٫۳۰٫۰

- بدنهٔ درخواست ساخت و مسیریاب چندسروری فیلد اختیاری priority از نوع عدد صحیح ۰ تا ۳ دارند. ۰ کار زنده، ۱ خبر فوری، ۲ زمان‌بندی و ۳ پس‌زمینه است. پیش‌فرض و رکوردهای قدیمی ۲ هستند. برای بازپخش با کلید قبلی همان اولویت را نگه دارید.
- زمان مجازی ورود برابر زمان ورود به‌علاوهٔ ۶۰ ثانیه ضرب‌در اختلاف اولویت و ۲ است. این ترتیب، زمان‌بندی برای آینده نیست. درون هر حساب موقعیت دقیق و بین حساب‌ها دقیقهٔ مجازی با نوبت چرخشی ملاک است. کار در حال اجرا قطع نمی‌شود. سقف حساب، توقف دستی و محدودیت ارائه‌دهنده مقدم‌اند.
- هنگام شروع سرد، تا ۲۰ ثانیه برای بخش مشاهده‌نشدهٔ حافظهٔ مرورگر قبلی در راه‌اندازی خودکار ظرفیت منظور می‌شود. درخت پردازش مرورگر برای ۵ ثانیه به ازای همان نمونهٔ پردازش کش می‌شود. RSS جمع پردازش‌ها است و ممکن است صفحات مشترک را چند بار حساب کند.
- GET /api/queue-performance برای مدیر، آخرین ۵۰۰ درخواست را بررسی می‌کند. صدک‌ها فقط از کارهای کامل و زمان‌های معتبر محاسبه می‌شوند. شمارندهٔ صف مستقل از این پنجره است. بدون نمونه، زمان null است.
- در Studio بخش Web providers را باز کنید. هر درخواست وب یک تصویر و حداکثر یک رفرنس دارد. برای فارسی و انگلیسی کلیدهای مستقل استفاده کنید. در همان مرورگر سایت را باز کنید، ورود و سهمیه را بررسی کنید، متن و رفرنس را خودتان بفرستید و اصل فایل را به هاب برگردانید. از این مسیر سشن یا سهمیه‌ای خوانده نمی‌شود. مقدار نامعلوم معادل سهمیهٔ نامحدود نیست.
- برای کلاینت مورد اعتماد، POST /v1/provider-tasks با provider از میان gemini، qwen، bing، leonardo و chatgpt، فیلدهای language برابر fa یا en، prompt، idempotency_key و در صورت نیاز aspect_ratio و upload_id ثبت می‌شود. کلید در کل هاب باید یکتا باشد. GET /v1/provider-tasks/{id} وضعیت را می‌دهد. GET /v1/provider-tasks/{id}/image فقط پس از accepted فایل را تحویل می‌دهد. هاب تک‌مدیر است. کلید مشترک ایجنت مجوز اعتماد به همان هاب است و مجزاسازی مشتریان نیست.
- وضعیت waiting یعنی منتظر اپراتور. review یعنی فایل وارد شده و نیاز به بازبینی دارد. کنترل‌کننده باید صحت زبان، متن، موضوع، مجوز استفاده و انطباق با رفرنس را تأیید کند. تأیید فایل به معنی احراز سازندهٔ خارجی نیست. فایل یکسان یا رفرنس به جای خروجی پذیرفته نمی‌شود. حد ضلع کوچک ۵۱۲ پیکسل و تلورانس نسبت ۳٫۵ درصد است.
- ۸۰ درخواست باز، فضای جداگانهٔ ۵۱۲ مگابایتی با متغیر HUB_HANDOFF_LIMIT_MB و حداقل فضای آزاد باقیماندهٔ ۱۲۸ مگابایت در نظر گرفته شده است. دایرکتوری‌های uploads و provider-deliveries باید روی یک پارتیشن با پشتیبانی از hard link باشند. پس از دانلود، Retire متن و ارجاع‌های فایل را پاک می‌کند و رسید جلوگیری از تکرار را نگه می‌دارد. پاک‌سازی فایل اولیهٔ آپلود مستقل است.
- پیش از ارتقا صف و مرورگرها را تخلیه کنید. مهاجرت جدول و ستون‌ها افزایشی است. در بازگشت به نسخهٔ قبلی، دادهٔ صف وب را نگه دارید و کار معلق را دوباره ثبت نکنید.

## بهره‌برداری ۰٫۲۵٫۰

در یک پوشه خصوصی یک nodes.json شبیه نمونه زیر بسازید. توکن را تنها در محیط همان فرایند قرار دهید. هر گره هاب باید مستقل، دارای کد این نسخه، حساب مجاز مجزا و TLS معتبر یا اتصال محلی باشد. نشانی را پس از ثبت کار تغییر ندهید. یک دفتر مسیریابی پایدار برای همه فراخوان‌ها به‌کار ببرید و آن را پشتیبان بگیرید.

```json
[{"name":"east","url":"https://east.example","token_env":"HUB_EAST"},{"name":"west","url":"https://west.example","token_env":"HUB_WEST"}]
```

```sh
python scripts/fleet_dispatch.py --nodes nodes.json --ledger ledger.db
python scripts/fleet_dispatch.py --nodes nodes.json --ledger ledger.db --key example-0001 < request.json
python scripts/fleet_dispatch.py --nodes nodes.json --ledger ledger.db --key example-0001 --download out.png
python scripts/fleet_soak.py --data /path/to/data --out /private/new-run --hours 24
```

request.json فقط شامل prompt و در صورت نیاز aspect_ratio و quality_preference برای یک عکس است. تکرار همان کلید و همان ورودی فقط پیگیری می‌کند. در صورت ابهام و نبود رسید، رزرو آزاد نمی‌شود. فعال‌سازی Free علاوه بر مجوز معتبر روزانه به --allow-free نیاز دارد. سقف محلی به معنی سهمیه باقی‌مانده سرویس‌دهنده نیست.

RSS مجموع درخت worker هر ۱۲ ثانیه نمونه‌برداری می‌شود و ممکن است صفحات مشترک را چندبار بشمارد. پیک پس از راه‌اندازی دوباره از نو محاسبه می‌شود. بیکار بودن زیر فشار یا انتظار حساب دیگر به ۳۰ ثانیه و برای درخت‌های بالای ۵۱۲ و ۱۰۲۴ مگابایت به ترتیب به حداکثر ۱۲۰ و ۶۰ ثانیه محدود می‌شود. خاموش کردن خودکار غیرفعال یا کار فعال مستثناست.

پایش با SQLite محلی و systemd یا --pid کار می‌کند. در progress.json و samples.jsonl وضعیت، خطاهای مشاهده‌شده، فاصله نمونه‌ها، حافظه و هزینه به ازای فایل ثبت می‌شود. --period-cost باید هزینه معلوم کل گروه باشد. بدون آن هزینه نامعلوم است. آزمون غیرفعال عمداً خطا تزریق نمی‌کند. برای محاسبه پوشش از coverage در scripts.fleet_soak با فاصله واقعی نمونه‌برداری استفاده کنید.

این سند برای اپراتوری است که نصب را انجام داده و می‌خواهد بداند ظرفیت واقعی نرم‌افزار چقدر است، خرابی‌ها را چگونه تشخیص دهد و چه کارهایی ممنوع است. هیچ عددی در این سند SLA ارائه‌دهنده یا تضمین تولید ChatGPT Plus نیست.

## ۱. ریاضیات ظرفیت (سقف نرم‌افزار، نه سهمیهٔ ارائه‌دهنده)

### حافظه

- هر worker مرورگر Chrome در عمل حدود **۰٫۴ تا ۰٫۷ گیگابایت RAM** مصرف می‌کند (بسته به تب‌ها و صفحهٔ ChatGPT).
- تنظیم پیش‌فرض `max_running_accounts=2` است؛ یعنی تقریباً **۰٫۸ تا ۱٫۴ گیگابایت** فقط برای مرورگرها، به‌علاوهٔ سربار پنل Python.
- `max_running_accounts` تا ۱۶ قابل تنظیم است، ولی RAM میزبان را قبل از افزایش اندازه بگیرید. سقف نرم‌افزاری به معنی توان سخت‌افزار نیست.
- `global_max_inflight` پیش‌فرض ۴ و تا ۱۶ است؛ این سقف *درخواست* است، نه تعداد Chrome و نه نرخ پذیرش upstream.

### پهنای باند و زمان‌بندی

- `MIN_JOB_GAP_SEC=60` در محیط worker تنظیم می‌شود؛ یعنی هر تب بین Jobها حداقل ۶۰ ثانیه فاصله دارد. `MIN_TURN_STAGGER_SEC=10` فاصلهٔ شروع نوبت‌ها در تب‌های مختلف است.
- `gateway_max_tabs=3` سقف تب هر worker و `parallel_limit` هر حساب (پیش‌فرض ۲، مؤثر `min(parallel_limit, gateway_max_tabs)`) سقف Job هم‌زمان همان حساب است.
- مثال سقف زمان‌بندی با فرض پذیرش همهٔ درخواست‌ها و `n=1`:

| ترکیب | تب مؤثر | سقف درخواست در ساعت |
|---|---:|---:|
| ۱ حساب، ۱ تب | 1 | ۶۰ |
| ۱ حساب، ۲ Job موازی | 2 | ۱۲۰ |
| ۲ حساب، هرکدام ۲ Job | 4 | ۲۴۰ |
| ۲ حساب، هرکدام ۳ تب | 6 | ۳۶۰ |

- اگر هر درخواست `n` تصویر برگرداند، تعداد تصویر می‌تواند تا `n` برابر شود؛ اما خروجی ناقص، رد شدن، cooldown و تأخیر غیرخطی باعث می‌شود این عدد **سقف تئوریک** باشد. هدف «۵۰۰ تصویر در ۵ ساعت» با این تنظیمات از نظر سقف نرم‌افزاری ممکن به نظر می‌رسد، ولی **تأیید نشده** است و به سهمیهٔ واقعی حساب بستگی دارد.

### دیسک

- در ویندوز، پروفایل موقت و کش Chrome هر worker در پوشهٔ `browser-tmp` همان حساب روی درایو داده ساخته می‌شود. این همان درایوی است که Hub فضای خالی‌اش را پیش از dispatch بررسی می‌کند. `start_windows.bat` فایل‌های موقت پردازهٔ Hub را هم روی درایو پروژه قرار می‌دهد.

- هر PNG اصلی حدود **۲ تا ۵ مگابایت** است. مثال: ۱۰۰ تصویر ≈ ۰٫۲ تا ۰٫۵ گیگابایت؛ ۵۰۰ تصویر ≈ ۱ تا ۲٫۵ گیگابایت؛ ۱۰۰۰ تصویر ≈ ۲ تا ۵ گیگابایت.
- به این مقدار، پیش‌نمایش‌های WebP، فایل‌های موقت export، لاگ workerها و رشد `hub.db` را اضافه کنید. فضای آزاد را با doctor و دوره‌ای بررسی کنید.
- تصویر بزرگ‌تر از ۶۴ MiB یا بالاتر از ۹۰ میلیون پیکسل پذیرفته نمی‌شود؛ پیش‌نمایش برای بالای ۲۴ مگاپیکسل ساخته نمی‌شود ولی اصل قابل دانلود است.

## ۲. حالت‌های خرابی

برای درخواست چندتصویری بات با پرچم `independent_images`، Hub شمار خروجی را به Gateway می‌دهد و یک نوبت در ChatGPT باز می‌کند. Gateway خروجی‌های همان گالری را تا سقف تعداد درخواست برمی‌گرداند. نتیجهٔ کمتر از تعداد درخواست به حالت ناقص می‌رود و خودکار تکرار نمی‌شود. `generation_percent` در زمان ساخت فقط وقتی منتشر می‌شود که درصد در کارت فعال همان درخواست دیده شود. فایل‌های تأییدشده جداگانه در `images` می‌آیند.

| حالت | چه اتفاقی می‌افتد | کار اپراتور |
|---|---|---|
| `unknown` | ارسال upstream انجام شده اما نتیجه (timeout، پاسخ ناخوانا، خطای 5xx) نامعلوم است | **بازتولید نکنید.** ابتدا در ChatGPT/دروازه بررسی کنید؛ Hub replay خودکار ندارد |
| `rate_limited` | پاسخ 429 یا `rate_limit`؛ همان حساب تا `max(provider_cooldown_minutes, Retry-After)` در `cooldown_until` می‌ماند | منتظر پایان cooldown بمانید؛ حساب عوض نکنید و محدودیت را دور نزنید |
| worker crash | supervisor در حلقهٔ بعدی آن را تشخیص می‌دهد و با backoff **۳۰/۱۲۰/۶۰۰/۱۸۰۰ ثانیه** دوباره راه می‌اندازد؛ پس از **۸ تلاش ناموفق** خودکار متوقف می‌شود و باید دستی Start کنید | لاگ `data/accounts/<id>/worker.log` و `doctor.py` را ببینید. اگر پشت‌سرهم crash می‌کند، نصب مرورگر/دروازه یا نشست را بررسی کنید |
| توقف دستی worker | `stop_worker` حساب را در `suppressed_workers` ثبت می‌کند | supervisor آن را زنده نمی‌کند. برای اجرای دوباره، از Accounts دکمهٔ Start را بزنید |
| شکست probe پیش از ارسال | Job به `queued` برمی‌گردد (`started_at=None`) و بعداً دوباره تلاش می‌شود | کاری لازم نیست؛ در صورت تکرار، سلامت worker و پورت را بررسی کنید |
| ری‌استارت اپلیکیشن | Jobهای `running` در شروع به `unknown` تبدیل می‌شوند؛ Jobهای `queued` می‌مانند؛ workerهای autostart دوباره شروع می‌شوند | Jobهای `unknown` را دستی بررسی کنید؛ هیچ صفی حذف نمی‌شود |
| دروازه نصب نیست | `startup_workers` worker راه نمی‌اندازد؛ `gateway_installed=false` در `/api/health` و `/api/settings` | `python scripts/prepare_gateway.py` و سپس doctor |
| پورت worker اشغال است | هاب فقط دروازهٔ یتیم همان حساب را با بررسی مسیر و مالکیت پورت می‌بندد. اگر پورت همچنان اشغال باشد و حساب کار در حال اجرا نداشته باشد، برای همان حساب یک پورت آزاد ثبت می‌کند. تغییر پورت روی حلقهٔ محلی، حساب، نشست مرورگر و شناسهٔ کار را حفظ می‌کند. درخواست در صف با همان شناسه ادامه می‌یابد. کار با نتیجهٔ نامعلوم دوباره ارسال نمی‌شود. اگر کار فعال باشد یا همهٔ پورت‌ها اشغال باشند، شروع تا تلاش بعدی به تعویق می‌افتد. | تغییر پورت در `worker.log` با عبارت `worker port recovered` ثبت می‌شود. در صورت اتمام ظرفیت، بازهٔ هزار پورتی از `GATEWAY_PORT_BASE` (پیش‌فرض ۴۱۰۰۰) را بررسی کنید. |
| قفل SQLite | WAL و `busy_timeout=15000` احتمال قفل را کم می‌کند؛ در قفل طولانی، نوشتن تصویر/ثبت ردیف می‌تواند شکست بخورد | آنتی‌ویروس/همگام‌ساز شبکه را از پوشهٔ داده دور کنید؛ فضای دیسک را بررسی کنید. `-wal`/`-shm` را دستی پاک نکنید |
| دیسک پر | نوشتن فایل یا ثبت SQL شکست می‌خورد و Job ممکن است `failed`/`partial` شود | فضا آزاد کنید؛ خروجی‌های تأییدشده را پس از بک‌آپ پاک کنید |
| نشست منقضی | jobها ممکن است `failed` یا `unknown` شوند | از `/accounts/<id>/login` دوباره دستی وارد شوید و Save بزنید |
| دروازه در حلقهٔ crash | backoff به ۱۸۰۰ ثانیه می‌رسد و پس از ۸ تلاش خودکار متوقف می‌شود (Start دستی وضعیت را پاک می‌کند) | نصب، Chrome، patchright و لاگ worker را بررسی کنید؛ پس از رفع، worker را دوباره Start کنید |

## ۳. پایش با `/api/health`

این endpoint بدون احراز هویت و فقط روی loopback پاسخ می‌دهد و **فقط شمارنده و بولین** برمی‌گرداند؛ هیچ path، prompt، نام حساب، API key یا cookie در آن نیست:

```powershell
Invoke-RestMethod http://127.0.0.1:8081/api/health
```

```json
{
  "ok": true,
  "version": "0.6.0",
  "gateway_installed": true,
  "accounts": 2,
  "running_workers": 2,
  "dispatch_paused": false,
  "queued": 3,
  "running": 1,
  "completed": 140,
  "partial": 2,
  "failed": 1,
  "unknown": 0
}
```

| فیلد | معنا | نشانهٔ هشدار |
|---|---|---|
| `ok` | پاسخ سرویس برقرار است | اگر پاسخ نداد، فرایند Uvicorn یا پورت را بررسی کنید |
| `version` | نسخهٔ FastAPI/اپلیکیشن | اگر `0.6.0` نیست، سورس/فرایند قدیمی اجراست |
| `gateway_installed` | وجود `vendor/gpt-web-gateway/src/server.js` و `node_modules` و Node | `false` یعنی workerها بالا نمی‌آیند |
| `accounts` | تعداد حساب‌های ثبت‌شده | افت ناگهانی یعنی حذف/بازیابی داده |
| `running_workers` | فرایندهای زندهٔ worker | کمتر از حساب‌های autostart = worker مرده یا در حال restart |
| `dispatch_paused` | توقف سراسری ارسال | `true` ناخواسته یعنی Jobها در صف می‌مانند |
| `queued` | Jobهای منتظر | رشد پیوسته بدون کاهش یعنی upstream/worker مشکل دارد |
| `running` | Jobهای در حال اجرا | ماندن طولانی روی یک عدد یعنی Job گیرکرده یا worker بی‌پاسخ |
| `completed` / `partial` / `failed` / `unknown` | شمارندهٔ تجمعی وضعیت‌ها | رشد `unknown` یا `failed` نیازمند بررسی دستی است |

این endpoint یک health check سطحی است: workerها و نشست ChatGPT را probe نمی‌کند. برای بررسی نصب از `python scripts/doctor.py` و برای وضعیت هر حساب از پنل استفاده کنید. در پایش خودکار، `gateway_installed=false`، `running_workers < accounts`، رشد پایدار `queued` و افزایش `unknown` را هشدار در نظر بگیرید.

## ۴. کارهایی که نباید انجام داد

- **دو فرایند Uvicorn** یا `--workers` بیشتر از ۱ روی یک دیتابیس/پورت‌ها اجرا نکنید. scheduler و قفل‌ها در حافظه‌اند؛ نتیجه Job تکراری، پورت اشغال و دادهٔ ناسازگار است.
- `--reload` را با Job فعال اجرا نکنید.
- پنل، دروازهٔ worker یا پورت‌ها را عمومی نکنید. تنها `127.0.0.1` مجاز است؛ برای دسترسی بیرونی TLS، reverse proxy، فایروال و احراز هویت لازم است.
- از **حساب اصلی ChatGPT** استفاده نکنید. حساب آزمایشی جدا و مجاز بسازید.
- برای عبور از محدودیت، حساب عوض نکنید، CAPTCHA/MFA را دور نزنید و درخواست را تکرار خودکار نکنید.
- Jobهای `unknown` را دوباره ارسال نکنید؛ اول نتیجهٔ upstream را دستی بررسی کنید.
- فایل‌های `hub.db-wal` یا `hub.db-shm` را در زمان اجرا پاک نکنید و ردیف‌های صف را دستی ویرایش/حذف نکنید.
- تنظیمات Gateway (`gateway_max_tabs`, `max_batch_images`) را بدون Stop/Start کردن worker خالی انتظار اعمال فوری نداشته باشید؛ Job فعال را هم قطع نکنید.
- فقط `hub.db` را در زمان اجرا به‌عنوان بک‌آپ کپی نکنید؛ WAL و پوشهٔ `gallery` را هم بگیرید.
- چند replica یا PostgreSQL را «پشتیبانی‌شده» فرض نکنید؛ این موارد در v0.6 **تأییدنشده** هستند.

## ۵. نگهداری دوره‌ای

- روزانه: `/api/health`، صف، `unknown`/`failed`، فضای دیسک.
- هفتگی: doctor، اندازهٔ `data/gallery`، `data/previews`، `data/exports` و لاگ workerها؛ بک‌آپ کامل.
- پس از هر ارتقا: doctor، یک Job کوچک، بررسی گالری/ZIP و پایش چند دقیقه‌ای.
- برای بازنشانی نشست/worker: ابتدا Stop از Accounts (تا supervisor آن را احیا نکند)، سپس Start. برای تغییر تنظیمات Gateway همین روش در worker خالی توصیه می‌شود.
- ترتیب خاموش‌کردن: Pause ارسال → انتظار برای Jobهای فعال → Ctrl+C روی Uvicorn → بک‌آپ. ترتیب روشن‌کردن: doctor → Uvicorn → بررسی `/api/health` و Accounts.

برای نصب و اولین اجرا [FIRST_RUN_FA.md](FIRST_RUN_FA.md) و برای شروع سریع [START_HERE_FA.md](../START_HERE_FA.md) را ببینید.

## workers روی تقاضا (پیش‌فرض v0.6)

rule اصلی: **مرورگر فقط وقتی کار هست باز می‌ماند.** تنظیم زنده: Operations → «Idle browser shutdown (min)» یا `PATCH /api/control` با `idle_worker_shutdown_minutes` (۰ = خاموش‌کردن قابلیت، یعنی همیشه باز).

- اگر یک اکانت به مدت N دقیقه نه Job داشته باشد و نه کسی صفحهٔ Login را باز کرده باشد، worker (Node + Chrome + Xvfb) متوقف می‌شود: **رم آزاد می‌شود**.
- با اولین Job جدید (یا باز کردن صفحهٔ Login) خودکار بیدار می‌شود. سشن از `data/accounts/<id>/gateway/auth/session.json` بازیابی می‌شود؛ پس Save Session را جدی بگیر.
- حسابی که **دستی Stop** شده بیدار نمی‌شود؛ Jobش در صف می‌ماند تا خودت Start کنی (عمداً، تا Stop اپراتور را زیر پا نگذاریم).
- تلاش‌های بیدارباش با backoff (۲۰ ثانیه تا ۵ دقیقه) انجام می‌شود؛ یک نصب خراب باعث storm پروسه نمی‌شود.
- اگر پنل با `kill -9`/taskkill بمیرد، gateway یتیم روی پورت می‌ماند؛ شروع بعدی فقط اگر آن پروسه **متعلق به همان حساب** باشد آن را می‌بندد (درخت پروسه هم کامل بسته می‌شود، نه فقط Node).
- معیارها: `/api/health` حالا `running_workers`, `idle_workers` و `worker_policy` را هم می‌دهد.

**اثبات زنده (این ماشین):** idle=1 → پس از ۳۷ ثانیه `running_workers=0, idle_workers=1`؛ سپس یک Job → worker خودکار بیدار شد و Job `completed` با ۱ تصویر. مصرف رم در حالت idle فقط پنل است (~۲۵۰MB).


## مقیاس ۱۰ اکانت / ۱۰ تولید هم‌زمان

هدف تأییدشدهٔ v0.6: ۱۰ اکانت و ۱۰ Job هم‌زمان روی یک فرایند.

| تنظیم | مقدار پیشنهادی | چرا |
|---|---|---|
| `max_running_accounts` | 10 | سقف workerهای زنده |
| `global_max_inflight` | 10 (تا 32) | استخر ۳۲ رشته‌ای با سقف هم‌تراز شده |
| `gateway_max_tabs` | 1 | هر تب یک صفحهٔ ChatGPT سنگین است |
| `parallel_limit` (هر اکانت) | 1–2 | جمع آن نباید از سقف کلی بیشتر شود |
| `idle_worker_shutdown_minutes` | 10–15 | بین دسته‌ها رم آزاد می‌شود |
| `min_free_memory_mb` | 800 | شروع worker جدید در رم کم را رد می‌کند (به‌جای OOM) |
| RAM سرور | ~16GB | ۱۰ × ۰.۸–۱.۳GB + پنل |
| CPU | ۸ هسته به بالا | رندر Chrome |
| دیسک | ~۳–۵GB برای ۱۰۰۰ تصویر | اصل PNG + preview |

پایش: `GET /api/health` هر ۱۰ ثانیه؛ اگر `idle_workers` بالا رفت طبیعی است (workers روی تقاضا). اگر `queued` رشد کرد و `running_workers` صفر ماند: `doctor.py` و `worker.log` را ببین.

**ویدیو:** این خط لوله فقط تصویر می‌سازد؛ برای ویدیو باید یک adapter ارائه‌دهندهٔ جدید اضافه شود (نقطهٔ تعویض: `hub/gateway.request_generation`).


## نگهداری خودکار، گارد دیسک و retention (v0.7)

یک tick ساعتی در scheduler (بعد از refresh سلامت و قبل از dispatch) این کارها را انجام می‌دهد:

| تنظیم | پیش‌فرض | رفتار |
|---|---|---|
| `preview_retention_days` | 30 | حذف preview های WebP قدیمی‌تر از N روز؛ `0` = خاموش. **اصنل‌ها هرگز حذف نمی‌شوند** |
| `export_retention_hours` | 24 | حذف ZIP های موقت قدیمی‌تر از N ساعت؛ `0` = خاموش |
| `worker_log_max_mb` | 20 | چرخش لاگ worker **متوقف** (به `worker.log.1`)؛ لاگ worker در حال اجرا دست نمی‌خورد. `0` = خاموش |
| `min_free_disk_mb` | 500 | اگر فضای آزاد کمتر شود، **dispatch جدید متوقف** می‌شود؛ Jobهای در صف می‌مانند و هیچ داده‌ای حذف نمی‌شود. `0` = خاموش |

- فایل‌های `.incoming-*` قدیمی‌تر از ۱ ساعت (spool نیمه‌کاره) پاک می‌شوند.
- هر حذف/چرخش در audit به‌صورت **فقط شمارش** ثبت می‌شود (بدون مسیر/پرامپت/راز).
- `GET /api/health` حالا `disk_free_mb`, `disk_low`, `unresolved_unknown` و `rate_limited` را هم می‌دهد.
- هشدار دیسک کم در Operations (بخش capacity) و در نوار وضعیت Overview هم دیده می‌شود.

## آشتی Jobهای `unknown` (بدون retry)

`unknown` یعنی «نمی‌دانیم upstream انجام شد یا نه». تا v0.7 فقط می‌شد حذف کرد؛ حالا:

```
POST /api/jobs/{id}/resolve
X-CSRF-Token: <csrf>
{"resolution": "delivered_manually", "note": "در تاریخچهٔ چت پیدا شد"}
```

| resolution | معنا | کار بعدی |
|---|---|---|
| `delivered_manually` | تصویر واقعاً ساخته شده | کاری نکن؛ دو بار نساز |
| `not_delivered` | چیزی ساخته نشده | اگر لازم است، آگاهانه دوباره submit کن |
| `abandoned` | رها کردن | رکورد برای حسابرسی می‌ماند |

- فقط روی Job با `status="unknown"` مجاز است؛ بقیه `409`.
- یک‌بارمصرف است؛ دوباره `409`.
- وضعیت Job عوض نمی‌شود (`unknown` می‌ماند)، فقط `resolution`, `resolved_at`, `resolution_note` ثبت می‌شود.
- در UI: Jobs → فیلتر Problems → دکمهٔ **Resolve** روی همان ردیف.

## بکاپ و بازیابی

```bash
python scripts/backup.py create --dest /var/backups/ninja-image-hub   # snapshot + manifest
python scripts/backup.py create --dest /var/backups/ninja-image-hub --exclude-credentials
python scripts/backup.py verify --path /var/backups/ninja-image-hub/<ts>
python scripts/backup.py restore --path ... --target /path/to/data --dry-run
python scripts/backup.py restore --path ... --target /path/to/data    # پنل را قبلش متوقف کن
```

- دیتابیس با API بکاپ SQLite (سازگار با WAL) snapshot می‌شود؛ کپی خام `hub.db` در حالت WAL کافی **نیست**.
- پیش‌فرض شامل: `hub.db`, originalهای `gallery/`, `accounts/<id>/auto-login.json`, `gateway/auth/` (سشن ChatGPT) و `.env` (mode 0600).
- `--exclude-credentials`: `auto-login.json` و کل `gateway/auth/` را کنار می‌گذارد (DB، originalهای گالری، `.env` در صورت وجود و manifest می‌مانند)؛ `backup.json` فقط فایل‌های واقعاً گنجانده‌شده را فهرست می‌کند و `includes_credentials=false` دارد. `restore` از هر دو نوع آرشیو کار می‌کند.
- شامل نمی‌شود: previews و exportهای موقت (قابل بازتولید)، مگر `--include-derived`.
- `verify` همهٔ hash ها را چک می‌کند؛ `restore` روی مقصد غیرخالی فقط با `--force`.
- `--force` در `create` فایل‌های بکاپ قبلی را که در manifest جدید نیستند روی دیسک نگه می‌دارد؛ برای آرشیو بدون راز همیشه `--dest` تازه بده (با `--exclude-credentials` هشدار فایل‌های قدیمی چاپ می‌شود).
- **آرشیو رمزنگاری نمی‌شود.** بکاپ پیش‌فرض شامل رمز/TOTP، کوکی‌های سشن ChatGPT و رازهای `.env` است؛ `create` هشدار واضح روی stderr می‌دهد (`backup contains secrets (passwords/TOTP/session cookies) and is not encrypted`) و مجوزها را best-effort مالک‌محور می‌کند: فایل‌ها `0600` و پوشه‌ها `0700` روی POSIX، و ACL مالک‌محور با `icacls` روی ویندوز. آرشیو را روی فضای ذخیره‌سازی رمزنگاری‌شده و مالک‌محور نگه دار.
- با `--exclude-credentials`، اگر `.env` موجود باشد باز هم کپی می‌شود و هشدار جداگانهٔ رازهای `.env` چاپ می‌شود؛ اگر `.env` نباشد، آرشیو هشدار راز ندارد.

Timer های آماده در `deploy/`:

```bash
sudo cp deploy/ninja-backup.service deploy/ninja-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now ninja-backup.timer
# watch (اختیاری، webhook):
sudo cp deploy/ninja-watch.service /etc/systemd/system/
sudo install -m 0600 /dev/null /etc/ninja-watch.env
sudo nano /etc/ninja-watch.env   # NINJA_WEBHOOK_URL=... و در صورت نیاز NINJA_ADMIN_PASSWORD=...
sudo systemctl enable --now ninja-watch
```

## هشدارها

```bash
python scripts/watch.py --once --panel http://127.0.0.1:8081   --webhook https://hooks.example/alert --unresolved-min 1   --disk-min-mb 500 --queued-age-min 15
```

- `--once` برای cron/systemd-timer؛ خروج `1` یعنی هشدار تازه دارد.
- بدون `NINJA_ADMIN_PASSWORD` فقط health خوانده می‌شود (بدون سن صف).
- هشدارها با state file تکرار نمی‌شوند (`--repeat-min`).
- کلیدهای هشدار: `unreachable`, `disk_low`, `unresolved_unknown`, `identity_blocked`, `workers_down`, `effort_downgrade`, `queue_age`.
- `identity_blocked` از شمارندهٔ `accounts_identity_blocked` در `/api/health` خوانده می‌شود (بدون نیاز به فلگ): اگر `> 0` باشد، متن «N account(s) are blocked by identity verification; queued jobs wait until resolved.» را می‌دهد؛ نبودن این فیلد در پنل قدیمی = `0`.
- `login_blocker` در `/api/health` شمارنده ندارد (`session_blocker` فقط در وضعیت هر حساب است)؛ بنابراین `watch.py` هشدار جداگانه‌ای برای آن ندارد.
- payload: `{"text": "...", "alerts": [...], "health": {...}}` — برای Slack/Telegram یک آداپتور کوچک کافی است.

## ممیزی زنده، TTL پلن و یکپارچگی داده (v0.20.0)

### TTL ۲۴ ساعتهٔ پلن و محافظت از حذف خودکار
- snapshot پلن **۲۴ ساعت** اعتبار دارد؛ قدیمی‌تر از آن برای dispatch «unknown» است
  (`queue_reason: plan_stale`، `accounts_plan_stale` در health، `plan_stale` در API اکانت). یک snapshot
  Free کهنه هرگز باعث حذف نمی‌شود.
- **بیدارکردن برای re-verify (v0.21.2):** snapshot کهنه فقط dispatch را می‌بندد؛ برای جلوگیری از
  deadlock، کار صف‌شده اکانتِ stale را بیدار می‌کند (`_wake_for_queue`؛ اکانت‌های Free بدون مجوز یا
  هرگز-تأییدنشده بیدار نمی‌شوند) و `_audit_stale_plans` در هر tick حساب‌های stopped با snapshot کهنه
  را حداکثر یک‌بار در `PLAN_AUDIT_RETRY_SECONDS` (۶ ساعت) بیدار می‌کند. Stop اپراتور
  (`suppressed_workers`) هرگز خودکار بیدار نمی‌شود. تا رسیدن خوانش تازهٔ signed-in، dispatch بسته
  می‌ماند. پس از اتصال، worker پلن را بررسی می‌کند. اگر خواندن پلن
  شکست بخورد snapshot کهنه می‌ماند و audit ۶ ساعت بعد دوباره تلاش می‌کند.
- احراز Free برای مجوز روزانه به تأیید Settings و ورود تازه نیاز دارد.
  entitlement شخصی ممکن است برای عضو workspace-Plus مقدار `guest/Free` بدهد؛ چنین خوانشی فقط
  dispatch را می‌بندد و **هرگز** حساب را حذف نمی‌کند. اگر Settings خوانده نشود، `plan_snapshot` مقدار
  قبلی را دست‌نخورده می‌گذارد (`None`).
- **حادثهٔ 2026-12-17 20:46 UTC:** یک حساب Plus به‌علت snapshot فقط-entitlement حذف شد. اصلاحات بالا +
  توقف revive شدن `idle_stopped` توسط supervisor این مسیر را بسته‌اند؛ حساب با همان id و تاریخچه بازیابی شد
  (Job `fa5e3772…`). تست‌های `tests/test_plan_policy.py` و `tests/test_idle_supervision.py` این رگرسیون را
  پوشش می‌دهند.
- workerهای idle-reaped (`idle_stopped`) فقط با صف کار، صفحهٔ Login، audit پلن کهنه یا Start دستی
  بیدار می‌شوند؛ supervisor آن‌ها را به‌خاطر autostart دوباره استارت نمی‌کند.

### `scripts/selftest.py` — چک آمادگی زنده (read-only)
```bash
python scripts/selftest.py --password "$ADMIN_PASSWORD"
python scripts/selftest.py --password "$ADMIN_PASSWORD" --json
```
بررسی‌ها: سلامت پنل، نصب gateway، دیسک، dispatch، identity-blocked، تازگی پلن‌ها، هر حساب فعال
(پلن paid و تازه، session متصل برای worker آنلاین، نبود identity block)، وجود حساب قابل‌استفاده،
نبود notice باز `no_paid_accounts`، پاسخ gallery، صف و unknownها (WARN). خروجی ۰ فقط وقتی هیچ FAIL نباشد.
خروجی زندهٔ مرجع (2026-12-18، v0.20.0): `14 passed, 1 warnings, 0 failures` (WARN = ۱۰۲ unknown)؛ در v0.21.0 پس از resolve بک‌لاگ: **`15 passed, 0 warnings, 0 failures`**.

### `scripts/audit_integrity.py` — ممیزی یکپارچگی DB/فایل (read-only)
```bash
python scripts/audit_integrity.py            # human
python scripts/audit_integrity.py --json
python scripts/audit_integrity.py --strict   # warnings هم خروجی ۱
```
- **FAIL:** فایل گالری گم‌شده برای Job تصویری/ردیف `job_images`، ردیف `job_images` با Job ناموجود،
  پورت تکراری/خارج از بازه، نام تکراری اکانت، باز نبودن DB.
- **WARN:** Jobهای تاریخیِ اکانت‌های حذف‌شده (طبق سیاست حفظ تاریخچه؛ «Deleted account»)، Jobهای `unknown`
  حل‌نشده، Jobهای `running` قدیمی (reaper باید تبدیل کند)، صف، فایل گالری بی‌ارجاع، `overlay_originals`
  یا upload بدون Job.
- خروجی زندهٔ v0.20.0: `10 passed, 2 warnings, 0 failures` (۵۶۳ Job تاریخچهٔ اکانت‌های حذف‌شده، ۱۰۲ unknown)؛ در v0.21.0 پس از resolve: **`11 passed, 1 warning, 0 failures`** (تنها WARN = ۵۶۳ Job تاریخچه).

### ورک‌اسپیس/لاگین (تأیید زندهٔ 2026-12-18)
- چرخهٔ انقضای نشست: `session.json` کنار گذاشته شد → auto-login کامل در **۷۲s** (ایمیل → Continue with
  password → رمز → TOTP → **Workspace chooser: Personal account** → chat → Session saved) → `connected`
  و `plan=paid`. (fallback مودال `/auth/login` خالی، فقط unit/JS تست شده است.)
- Quality Loop: بازبینی ۱۰/۱۰ (pass) روی دو Job زنده؛ با rubric تزریقیِ موقت (reset شد) verdict=fix →
  بازتولید same-chat در ۹۳s + بازبینی دوم ۶۴s، `attempts=1`، `refine_method=same_chat`؛ چون نمرهٔ
  تزریقی ثابت بود تصویر اصلی حفظ شد (`refined=false`). مسیر fast-fail متن→Edit هنوز زنده trigger نشده.

### سلامت میزبان و vendor
- کش‌های `.cache/huggingface` و `.cache/codex-runtimes` به `D:\AAA\caches` منتقل و با junction در جای
  قبلی نگه داشته شدند؛ کش پروفایل‌های Chrome پاک شد. Chrome کاربر با مرور مجدد کش می‌سازد؛ **`C:` را
  زیر نظر بگیرید (هدف: ≥۵GB آزاد)**. `TEMP/TMP` تست‌ها روی `D:` باشد.
- `prepare_gateway.py` به‌طور پیش‌فرض همان tag `v2.16.11` (commit `40dca726…`) را نصب و commit را
  تأیید می‌کند؛ `--revision` فقط برای ارتقای آگاهانه پس از سبز شدن تست‌های پچ است. (CI نشان داد
  upstream `2.18.0` چهار anchor پچ را جابه‌جا می‌کند و ۱۴ تست را می‌شکند.)
- `vendor/PINNED_COMMIT.txt` = tag `v2.16.11` (commit `40dca726…`)؛ vendor در 2026-12-18 **pristine** از
  همان tag بازنصب شد (`npm ci`، ۱۲۴ پکیج) و همهٔ ۲۸ پچ روی درخت پاک اعمال می‌شوند (۲۸/۲۸ نشانگر؛
  `LOCAL_PATCH_chatgpt_inUserTurn.diff` دیگر لازم نیست؛ رفتار خروجی از `ninja:reference-output-scope`
  می‌آید). تغییر رفتار عمدی فقط در `hub/gateway_patches.py` / `hub/patches/` باشد، نه ویرایش دستی vendor.
  `prepare_gateway.py` به‌طور پیش‌فرض `--branch v2.16.11` clone می‌کند و sha را برابر `40dca726…` تأیید
  می‌کند (عدم تطابق = abort + حذف پوشهٔ نیمه)؛ tarball fallback از همان commit است؛ `--revision` فقط
  برای ارتقای آگاهانه پس از سبز شدن patch tests؛ `npm`/`npx` روی ویندوز با `which` resolve می‌شوند.
  `doctor` باید gateway revision را PASS نشان دهد.

## مدیریت حساب و ظرفیت در ۰٫۲۴

برای ثبت مستقیم منابع روی میزبان، `python scripts/fleet_report.py --data /path/to/data --lookback-hours 0 --minutes 120 --interval 30` را اجرا کنید. بدون minutes فقط یک نمونهٔ حافظه و آمار ۲۴ ساعت قبلی برمی‌گردد. برای هزینهٔ هر تصویر ثبت‌شده، هزینهٔ کل همان بازه را با `--period-cost` بدهید. زمان صف و تکمیل از SQLite خوانده می‌شود و وضعیت دانلود مقصد جداست.

- تغییر پلن هیچ ردیف، پوشه، سشن یا درخواست صف‌شده‌ای را پاک نمی‌کند. هشدار نبود پلن پولی جداست. مجوز خودکار برای مهمان وجود ندارد. حساب پولی همچنان به بررسی تازهٔ پلن نیاز دارد.
- برای نصب عادی SQLite، مالک ابتدا امکان واقعی ساخت تصویر در همان فضای کاری Free را بررسی می‌کند. سپس با کاربر سرویس، مثلاً `python scripts/hub_audit.py --data /path/to/data --account UUID --attest-free-images 2` را اجرا می‌کند. عدد ۰ مجوز همان هویت را لغو می‌کند. بودجه از ۱ تا ۲۰ برای همان روز UTC است و سقف اعلامی سرویس بیرونی محسوب نمی‌شود. مجوز را نمی‌توان به حساب یا فضای کاری دیگری منتقل کرد. تکرار فرمان مصرف را صفر نمی‌کند.
- مجوز Free به ورود و تأیید تازهٔ Settings و هویت وابسته است. هر بار یک تصویر، هم‌زمانی یک، بدون بازسازی خودکار. قبل از ارسال، سهم در همان تراکنش رزرو می‌شود. در امتناع محلیِ قطعی سهم آزاد می‌شود. خروجی نامعلوم سهم را نگه می‌دارد. مسیر خصوصی NPN و حالت NINJA_HUB_LOW_RESOURCE=1 همچنان فقط پولی‌اند.
- صف علت انتظار را در queue_reason، وضعیت دورهٔ محدودیت را در cooldown_state و سیاست پلن را در plan_gate نشان می‌دهد. زمان محدودیت خراب فقط همان حساب را متوقف می‌کند. حساب متوقف‌شده به‌دست اپراتور خودکار فعال نمی‌شود.
- health شامل effective_slots، resource_reason، browser_waiting، accounts_invalid_cooldown و gallery_full است. ظرفیت با رم در دسترس، فضای آزاد swap و سقف‌های تنظیم‌شده تعیین می‌شود. در فشار شدید کار تازه نمی‌گیرد و بعد از دو نمونهٔ سالم باز می‌شود. صف‌های فعال قطع نمی‌شوند. اگر تعداد حساب‌های autostart بیشتر از ظرفیت باشد، مرورگرها با تقاضا بیدار می‌شوند. در صف انتظار مرورگر، زمان خروج مرورگر بی‌کار حداکثر ۳۰ ثانیه است. استقرار خصوصی مهلت راه‌اندازی اختصاصی خود را حفظ می‌کند.
- HUB_GALLERY_LIMIT_MB سقف نرم اختیاری حجم فایل‌های ثبت‌شده است. صفر یعنی خاموش. هر ۱۵ ثانیه جمع می‌شود و کارهای در حال اجرا می‌توانند اندکی از سقف عبور کنند. فایل اصلی خودکار پاک نمی‌شود. کنترل فضای آزاد دیسک مستقل می‌ماند. scripts/watch.py برای این سقف، زمان محدودیت خراب و توقف حافظه همراه صف هشدار می‌دهد.
- `python scripts/hub_audit.py --data /path/to/data` روی SQLite فقط‌خواندنی، بدون بالا آوردن برنامه، برای درخواست‌های مبهم یا ناقص شناسه و تطبیق SHA256 فایل را نشان می‌دهد. برای حل نهایی شواهد را با گفت‌وگوی مبدأ تطبیق دهید و از مسیر resolve استفاده کنید. اجرای مجدد خودکار وجود ندارد.
- آزمون محلی با FLEET_DEPTH=20 و HUB_IO_BATCHES=25 و دستور `python -m pytest -q -s tests/test_fleet.py tests/test_fleet_io.py` صف، رزرو، قطع پاسخ و تطبیق فایل را بدون مصرف سهمیهٔ واقعی می‌سنجد. برای پایش طولانی از `python scripts/soak.py --hours 4 --interval 60` بدون submit استفاده کنید. ابزار capacity_report.py زمان صف و تحویل را جدا گزارش می‌کند. هزینهٔ ارائه‌دهنده از روی تعداد حساب تخمین زده نمی‌شود.

- **ورک‌اسپیس:** auto-login در صفحهٔ «Choose a workspace» گزینهٔ Personal/عادی را انتخاب می‌کند (نه Business)؛
  در نبود گزینهٔ شخصی، blocker `workspace_choice_required` با راهنمای فارسی در پنل دیده می‌شود. اکانت جدید را
  بدون `project_url` اضافه کنید تا تصاویر در **چت عادی** ساخته شوند نه Work/پروژه.
- **اگر `/auth/login` خالی باز شد:** auto-login از صفحهٔ اصلی → «Log in» → مودال ایمیل → «Continue» بازیابی
  می‌کند. اگر باز هم شکست خورد، از `/accounts/<id>/login` دستی وارد شوید و «Save Session» بزنید.
- **تست زندهٔ مرجع (2026-12-17):** اکانت Plus با auto-login (ایمیل/رمز/TOTP) روی workspace `personal`
  وارد شد؛ `plan=plus/paid`، `identity=verified`، Job چت عادی در ۵۹s `completed` با `forced Chat`.

## اندازه‌گیری ظرفیت واقعی (۱۰ اکانت)

```bash
python scripts/capacity_report.py --password "$ADMIN_PASSWORD"
python scripts/capacity_report.py --password "$ADMIN_PASSWORD" --submit --yes --accounts 10
```

- حالت اول فقط snapshot می‌دهد: workerها، RAM، صف، سقف‌ها، دیسک، unknown حل‌نشده.
- حالت دوم به تعداد `--accounts` × `--jobs-per-account` Job واقعی می‌فرستد (مصرف سهمیه!) و اندازه می‌گیرد:
  wall time، تصاویر ذخیره‌شده، پایداری تصویر/ساعت، انتظار صف p50/p95 (از analytics) و تولید p50/p95.
- **قاعده:** هر عددی که این ابزار می‌دهد فقط برای همان اجرا معتبر است؛ آن را به «۵۰۰ تصویر در ۵ ساعت» تعمیم نده مگر اندازه‌گیری همان بازه همین را نشان دهد.

## پلن و اشتراک اکانت (Plus / Free و تاریخ انقضا)

از v0.7.1 پنل خودش پلن واقعی هر اکانت را از **API داخلی ChatGPT** (همان داده‌ای که صفحهٔ Subscription نشان می‌دهد) می‌خواند؛ نه حدس و نه برچسب دستی.

### چه چیزی خوانده می‌شود
| فیلد ChatGPT | معنی |
|---|---|
| `plan_type` / `plan_display_name` | `guest`/`Free`، `plus`/`Plus`، `pro`، `team` … |
| `subscription_plan` | `chatgptguestplan`، `chatgptplusplan` … |
| `has_active_subscription` | آیا اشتراک فعال است |
| `expires_at` | پایان واقعی اشتراک (اگر وب بدهد) |
| `renews_at` | تاریخ تمدید بعدی |
| `cancels_at` | تاریخ لغو/پایان برنامه‌ریزی‌شده |
| `will_renew` | آیا تمدید خودکار فعال است |
| `has_previously_paid_subscription` | آیا قبلاً پول داده |

### در پنل کجا دیده می‌شود
- کارت اکانت: `Plan: PLUS · 12d left · renews` یا هشدار **Not Plus** / **Expiring** (≤۳ روز).
- دیالوگ ویرایش اکانت: **Detected plan** + دکمهٔ **Refresh plan from ChatGPT**.
- `GET /api/accounts/<id>/plan` → خواندن و ذخیرهٔ فوری.
- `GET /api/health` → شمارنده‌های `accounts_free_plan` و `accounts_plan_expiring` (بدون نام/ایمیل).
- هر ۶ ساعت به‌صورت خودکار برای workerهای روشن تازه می‌شود.

### تفسیر درست تاریخ‌ها
- **اشتراک فعال:** `renews_at` تاریخ تمدید است؛ «چند روز مانده» فقط وقتی معنی دارد که `expires_at` یا `cancels_at` وجود داشته باشد.
- **لغو شده:** `cancels_at` = روزی که Plus تمام می‌شود؛ `days_left` از همان محاسبه می‌شود.
- **Free/مهمان:** همهٔ تاریخ‌ها `null` هستند؛ یعنی «اشتراک فعالی نیست»، نه «امروز منقضی شد».
- `session_expires` مربوط به **کوکی ورود مرورگر** است، نه اشتراک — با تاریخ اشتراک اشتباه نشود.

> محدودیت‌ها: این داده از «حساب/ورک‌اسپیس شخصی» می‌آید؛ برای workspaceهای تیمی ساختار متفاوت است. اگر اکانت با ایمیل دیگری Plus داشته باشد، این حساب Free نشان داده می‌شود. برای اطمینان، خروجی پنل را با صفحهٔ **Settings → Subscription** مقایسه کن.


## سطح تلاش مدل (Thinking effort) برای تصاویر — v0.8

ChatGPT در UI یک کنترل «Thinking effort» دارد. مقدار پیش‌فرض/قبلیِ آن روی هر چت می‌تواند
فرق کند؛ ما **برای هر درخواست تصویر** صریحاً همان سطح تنظیم‌شده را می‌فرستیم (پیش‌فرض **High**)
و از خروجی Gateway می‌خوانیم که UI واقعاً چه چیزی را اعمال کرده است.

| تنظیم | مقدار | معنی در Gateway |
|---|---|---|
| `thinking_effort` | `high` (پیش‌فرض) | `extended` → «High» |
| | `extra_high` | `extra_high` (اگر پلن اجازه دهد) |
| | `medium` | `standard` |
| | `instant` | `instant` |
| | `pro` | `pro` |

هر Job این فیلدها را نگه می‌دارد و در ستون وضعیت Jobs نشان می‌دهد:

| فیلد | معنی |
|---|---|
| `thinking_requested` | چیزی که خواستیم (`high`) |
| `thinking_applied` | چیزی که UI واقعاً اعمال کرد |
| `thinking_verified` | `1` تأییدشده، `0` تأیید نشد، `null` بدون گزارش (Gateway قدیمی) |
| `thinking_fallback` | سطح جایگزینی که Gateway اعلام کرده |
| `thinking_mixed` | در یک batch همهٔ تصاویر روی یک سطح نبودند |

نشانه‌ها در UI: `High ✓` (تأییدشده)، `High → Medium` (افت سطح)، `High · mixed`، `High ?` (نامعلوم).

**سیاست در بدترین حالت‌ها**

- **پلن High را ندارد یا سهمیه Pro تمام شده:** Gateway خودش سطح جایگزین را گزارش می‌کند؛
  تصویرِ سالم **حفظ می‌شود**، job شکست نمی‌خورد و هیچ retry ای انجام نمی‌شود (چون retry هزینهٔ
  دوباره و ریسک تصویر تکراری دارد). فقط badge + شمارندهٔ هشدار ثبت می‌شود.
- **Gateway قدیمی/بدون echo:** `thinking_verified = null` → `High ?` و در ۲۴ ساعت شمرده می‌شود؛
  هرگز به‌عنوان موفقیت نمایش داده نمی‌شود.
- **batch با سطوح مختلف:** `thinking_mixed=1` و badge «mixed».
- **مقدار نامعتبر در `.env`:** به High برمی‌گردد (هرگز به سطح پایین‌تر fallback نمی‌کند).

پایش:

```bash
curl -s http://127.0.0.1:8081/api/health | python -m json.tool | grep effort
python scripts/watch.py --once   # هشدار effort_downgrade اگر در ۲۴h افت ثبت شده باشد
```

اگر می‌خواهی بدون افت کار کنی، فقط اکانتی را وصل کن که High را در همان چت نشان می‌دهد؛ و
پس از هر تغییر UI توسط OpenAI، یک Job آزمایشی بفرست و `thinking_verified` را ببین.

### پلن workspace (Business / Pro) در برابر پلن شخصی

ChatGPT دو لایهٔ متفاوت دارد و ممکن است یکی Free باشد و دیگری پولی:

| لایه | مثال | منبع |
|---|---|---|
| حساب شخصی | `plan_type: guest` (Free) | `GET /backend-api/accounts/check` |
| **workspace فعال** | `Plan: Business` | صفحهٔ **Settings → Account** |

اگر اکانت شخصی Free باشد ولی کاربر داخل یک workspace پولی باشد، پنل هر دو را بررسی می‌کند:
اول دادهٔ API حساب را می‌خواند؛ اگر Free/Guest بود، صفحهٔ Settings → Account را از داخل همان مرورگر باز می‌کند و پلن workspace (مثلاً **Business**) را می‌خواند و آن را ترجیح می‌دهد. شناسهٔ workspace هم از همان صفحه خوانده می‌شود و در دیالوگ جزئیات نمایش داده می‌شود.

- فیلدهای `source` و `workspace_plan` می‌گویند پلن از کدام لایه آمده است.
- **تاریخ تمدید برای عضو workspace معمولاً نمایش داده نمی‌شود** (فقط مالک/ادمین آن را می‌بیند)؛ در این حالت پنل صریح می‌نویسد «managed by the workspace — not exposed to members» و هیچ تاریخی جعل نمی‌کند.
- صفحهٔ Settings برای هر حساب فقط یک‌بار در چرخهٔ تازه‌سازی (۶ ساعته) خوانده می‌شود؛ دکمهٔ **Refresh plan** هم آن را فوری اجرا می‌کند.

## بررسی هویت هنگام لاگین (ایمیل و workspace)

بعد از هر ورود — دستی، ریموت یا **لاگین خودکار** — پنل هویت واقعی مرورگر را می‌خواند:

- **ایمیل واردشده** از صفحهٔ Settings → Account
- **شناسهٔ workspace فعال**
- زمان آخرین بررسی

و با آنچه برای این اکانت انتظار داریم مقایسه می‌کند (ایمیل ذخیره‌شده در لاگین خودکار، یا ایمیل‌لیبل اکانت):

| وضعیت | معنی |
|---|---|
| `verified` | ایمیل واردشده با ایمیل موردانتظار (لاگین خودکار یا ایمیل‌لیبل) یکی است |
| `confirmed` | اپراتور صریحاً تأیید کرده «همین اکانت درست است» |
| `mismatch` | ایمیلِ واردشده با انتظار فرق دارد → **dispatch این حساب متوقف می‌شود** |
| `workspace_changed` | workspace فعال عوض شده (مثلاً از Business به Personal) → **dispatch این حساب متوقف می‌شود** |
| `unknown` | هنوز بررسی نشده، یا هیچ ایمیل موردانتظاری تعریف نشده (برچسب ایمیل/لاگین خودکار خالی است) |

> `verified` فقط وقتی ثبت می‌شود که ایمیل موردانتظار معلوم باشد؛ بدون آن هر ورود `unknown` است.
> تا وقتی `mismatch` یا `workspace_changed` باشد، Jobهای آن حساب در صف می‌مانند (مثل
> `dispatch_enabled=0`) و شمارندهٔ `accounts_identity_blocked` در `/api/health` بالا می‌رود.
> برای رفع: با حساب درست وارد شو، **Verify now** بزن یا در صورت اطمینان **This is the right account** را بزن.

### چه زمانی خودکار بررسی می‌شود؟
1. بلافاصله بعد از **Save Session** در صفحهٔ لاگین ریموت.
2. بعد از هر **Start** ورکر (شامل لاگین خودکار).
3. هنگام **ورود خودکار میان‌اجرا**: وقتی session از حالت غیرمتصل به `connected` برگردد، هویت در پس‌زمینه دوباره خوانده می‌شود.
4. در چرخهٔ تازه‌سازی هر ۶ ساعت و با دکمهٔ **Verify now**.

### جلوگیری از حساب تکراری
نام حساب، ایمیل‌لیبل و ایمیل لاگین خودکار بین همهٔ حساب‌ها (از جمله آرشیوشده‌ها) یکتا هستند؛
ثبت تکراری با `409` و پیام واضح رد می‌شود. اگر دو اکانت با یک ایمیل لازم داری، اول ایمیل‌لیبل یا
لاگین خودکار یکی را عوض کن.

### آدرس Project
`project_url` فقط به شکل دقیق `https://chatgpt.com/g/g-p-.../project` پذیرفته می‌شود؛ بدون
query، fragment، userinfo، پورت یا دامنهٔ دیگر. لینک دارای پارامتر (مثلاً `?next=/g/`) با `422` رد می‌شود.

### اگر ایمیل فرق داشت چه کنیم؟
دیالوگ **Details → Identity** ایمیل و workspace واقعی را نشان می‌دهد و دو دکمه دارد:
- **Verify now** — خواندن دوبارهٔ هویت از مرورگر.
- **This is the right account** — تأیید صریح اپراتور (وضعیت `confirmed`).

اگر `mismatch` دیدی یعنی ورکر با اکانت دیگری وارد شده؛ از مسیر لاگین خارج شو (Open ChatGPT → خروج) و با اکانت درست وارد شو، سپس دوباره Verify بزن. برای اکانت‌های لاگین خودکار، ایمیل ذخیره‌شده مبنای مقایسه است؛ اگر رمز/ایمیل عوض شده، اول Remove credentials و سپس مقادیر جدید را ذخیره کن.


## تصاویر مرجع (Reference images) — v0.9

هر Job می‌تواند تا **۱۰ تصویر مرجع** همراه پرامپت داشته باشد. این تصاویر در همان چت
ChatGPT به‌عنوان attachment کنار پرامپت گذاشته می‌شوند و خروجی از آن‌ها الگو می‌گیرد.

### جریان کار

1. در **Image Studio** تصاویر را drag/drop یا انتخاب کن (PNG/JPEG/WebP).
2. مرورگر اول `POST /api/uploads` (multipart، فیلد `files`) را می‌فرستد؛ خروجی `upload_id` است.
3. سپس `POST /api/generate` با همان `upload_id`؛ Job ساخته می‌شود و فایل‌ها تا لحظهٔ اجرا در
   `data/uploads/<uuid>/` (mode 0600) می‌مانند.
4. هنگام dispatch، worker آن‌ها را به‌صورت **multipart `reference_images`** به Gateway می‌دهد.
5. با terminal شدن Job، پوشهٔ upload حذف می‌شود؛ برای `unknown` می‌ماند تا retention.

### محدودیت‌ها (سه‌گانه: OpenAI + ChatGPT + Gateway)

| محدودیت | مقدار پیش‌فرض | منشأ |
|---|---|---|
| تعداد فایل | ۱۰ | سقف ورودی Images API و Gateway |
| فرمت | PNG / JPEG / WebP | فرمت‌های پذیرفته‌شدهٔ Images API |
| حجم هر فایل | ۲۰ MiB | سقف آپلود کامپوزر ChatGPT |
| حجم کل | ۵۰ MiB | پاکت بافرشدهٔ Gateway (RAM) |
| پیکسل هر تصویر | ۱۶٬۷۷۷٬۲۱۶ | سقف ورودی تصویر در API |
| animated | رد می‌شود | تصویر متحرک مرجع پذیرفته نیست |
| PDF/DOCX/… | رد می‌شود (415) | ورودی تصویر فقط image است؛ فایل متنی مرجع نیست |

همهٔ این‌ها زنده در Operations قابل تغییرند (`upload_max_files`, `upload_max_file_mb`,
`upload_max_total_mb`, `upload_retention_hours`) و سمت سرور اعمال می‌شوند — نه فقط در مرورگر.

### اعتبارسنجی و امنیت

- نوع فایل با **magic bytes** و decode واقعی تعیین می‌شود؛ پسوند و Content-Type مرورگر قابل اعتماد نیستند.
- فایل‌ها هرگز re-encode/resize نمی‌شوند؛ bytes اصلی ذخیره و ارسال می‌شوند، همراه sha256.
- نام فایل برای نمایش sanitize می‌شود؛ محتوای تصاویر لاگ نمی‌شود.
- مسیرهای آپلود با session admin + CSRF (یا Bearer agent) محافظت می‌شوند.
- اگر دیسک کم باشد (`disk_low`)، آپلود با 507 رد می‌شود.
- آپلود در بکاپ گنجانده نمی‌شود (موقت است) و retention آن را پاک می‌کند.

### خطاهای رایج

| نشانه | معنا / کار |
|---|---|
| `413` | حجم فایل یا کل بیش از سقف؛ یا هدر Content-Length از سقف middleware بزرگ‌تر است |
| `415` | فرمت پشتیبانی‌نشده (SVG/PDF/HEIC/…) |
| `422` | تصویر خراب، متحرک، >۱۶MP، یا `upload_id` منقضی/ناموجود |
| `409` (DELETE) | upload هنوز توسط Job در صف/در حال اجرا استفاده می‌شود |
| Job `failed` با «expired before dispatch» | فایل‌ها پیش از dispatch پاک شده‌اند؛ **هیچ درخواستی** به provider نرفت |
| Job `unknown` | ریسک upstream؛ مرجع‌ها برای بازبینی می‌مانند تا retention |

اگر پاسخ ساخت تصویر گم شد، درخواست را برای همان حساب، با همان `idempotency_key`، همان `upload_id` و همان پارامترها تکرار کنید. تا وقتی رکورد کار موجود است حتی پس از پاک شدن فایل موقت، شناسه و وضعیت همان کار برمی‌گردد. تغییر محتوا با همان کلید خطای `409` می‌دهد. کار جدید با فایل منقضی همچنان خطای `422` می‌گیرد.


## بازبینی عمیق جریان آپلود — v0.9.1

پس از ریلیز v0.9، کل مسیر آپلود دوباره بازبینی شد و این نقص‌ها بسته شدند:

| یافته | اصلاح |
|---|---|
| کل درخواست آپلود در RAM نگه داشته می‌شد (تا ۵۰MB × همزمانی) | حالا chunk-by-chunk روی دیسک نوشته می‌شود، همزمان sha256 محاسبه می‌شود؛ حافظهٔ پنل تقریباً ثابت |
| درخواست chunked (بدون Content-Length) می‌توانست از سقف هدر عبور کند و موقتاً دیسک را پر کند | برای مسیر آپلود `Content-Length` اجباری شد؛ نبودش `411` |
| پوشهٔ آپلود 0755 بود | `0700` برای پوشه و `0600` برای فایل‌ها و `meta.json` |
| دو فایل با نام یکسان در multipart نام تکراری می‌گرفتند | نام امن یکتا: `1-name.png`, `2-name.png`؛ نام اصلی اپراتور در metadata می‌ماند |
| لغو Job در صف، حذف Job و purge اکانت، پوشهٔ upload را باقی می‌گذاشت | همهٔ این مسیرها upload را آزاد می‌کنند |
| پوشه‌های `.incoming-*` نیمه‌کاره فقط با retention (۲۴h) پاک می‌شدند | حالا بعد از ۱ ساعت، مستقل از retention |
| `meta.json` دست‌کاری‌شده می‌توانست نام فایل خارج از پوشه بدهد | نام فایل هنگام load با الگوی سخت `<n>-<sha12>.<ext>` اعتبارسنجی می‌شود |
| UI، فایل‌های هم‌نام/هم‌اندازه با محتوای متفاوت را تکراری می‌دید | `lastModified` هم در تشخیص تکراری لحاظ می‌شود |
| فیلد drop zone در حالت keyboard فوکوس دیده نمی‌شد | حلقهٔ فوکوس `:focus-within` |
| کمبود تست برای سقف مجموع، جریان agent، پاک‌سازی‌ها، مجوز فایل | ۹ تست جدید (مجموع ۲۰ تست upload) |

نکته: محدودیت‌های رسمی تغییر نکرده‌اند (۱۰ فایل، ۲۰MiB هر فایل، ۵۰MiB مجموع، PNG/JPEG/WebP، ۱۶MP).


## بهینه‌سازی جریان تصاویر مرجع — v0.10

### اندازه‌گیری واقعی روی همین ماشین

| مرحله | قبل | بعد |
|---|---|---|
| تایپ پرامپت ۳٬۱۲۶ کاراکتری همراه مرجع | **۹۵٬۵۳۶ ms** | **۷۵۷ ms** (patch `insertText`) |
| کل درخواست Gateway (همان Job) | **۱۴۴.۹ s** | **۷۴.۰ s** |
| زمان Job از submit تا پایان | **۱۴۹.۸ s** | **۷۸.۹ s** |
| تب‌های مرجع ۱۰×۴MiB در مرورگر | ۱۰ decode کامل (حافظهٔ بالا) | ۱۰ thumbnail ۹۶px؛ JS heap ~۱MiB |
| آپلود ۴۰MiB (۱۰ فایل) | ۵۵۶ ms، RSS پنل +۰.۱MiB | همان (استریم روی دیسک) |

نکتهٔ مهم: ChatGPT وقتی attachment دارد، `fill()` را قبول نمی‌کند؛ upstream مجبور است
کاراکتر‌به‌کاراکتر تایپ کند (۱۰ms delay + round-trip CDP ≈ ۳۰ms/char). برای پرامپت‌های
بلند این تنها گلوگاه غالب بود. Patch فقط وقتی مرجع هست فعال می‌شود و fail-open است.

### اقدام لازم بعد از آپدیت

هر worker را یک‌بار **Stop → Start** کن تا `ensure_worker_copy` پچ جدید را روی workspace
اعمال کند (پچ idempotent است و در لاگ `[fast-insert]` دیده می‌شود).

### فرصت‌های بعدی (اندازه‌گیری/پیاده‌سازی نشده)

| ایده | سود تقریبی | هزینه/ریسک |
|---|---|---|
| کوچک‌کردن مرجع در مرورگر قبل از آپلود (اختیاری، ۲۰۴۸px / WebP) | آپلود ۴۰MiB → ۲–۵MiB؛ RAM مرورگر و Node کمتر | تغییر bytes مرجع؛ باید opt-in باشد |
| پچ Gateway برای diskStorage به‌جای multer memoryStorage | کاهش RAM Node تا ~۵۰MB در هر Job | پچ بزرگ‌تر روی vendor؛ ریسک بیشتر |
| کتابخانهٔ مراجع (استفادهٔ مجدد بین Jobها) | حذف آپلود تکراری هنگام تکرار یک ایده | نیاز به retention/UI جدید |
| آپلود موازی فایل‌ها در شبکهٔ پرتأخیر | سرعت بیشتر در اینترنت واقعی | چند request + ادغام سمت سرور |
| attach بعد از fill (به‌جای type) | حذف کامل مسیر تایپ | نیاز به تأیید React؛ شکننده‌تر از patch فعلی |

### محدودیت‌ها

- پچ به نسخهٔ پین‌شدهٔ Gateway (v2.16.11) وابسته است؛ اگر anchor تغییر کند patch بی‌اثر
  می‌شود و رفتار قبلی (تایپ کند) برمی‌گردد — بدون خرابی.
- اندازه‌گیری‌ها تک‌اجرایی‌اند و زمان تولید تصویر خودش متغیر است؛ اعداد تایپ دقیق‌اند
  (از لاگ خود worker)، اعداد کل تقریبی.

## تشخیص «Image generation failed» در ChatGPT

گاهی ChatGPT خودش تصویر را نمی‌سازد و در همان نوبت کارت **Image generation failed** با دکمهٔ **Try again** نشان می‌دهد — در حالی که ممکن است یک تصویر قدیمی‌تر یا کارت ناقص هم روی صفحه دیده شود.

از v0.10.1 gateway این حالت را **قبل از شمردن تصویر** تشخیص می‌دهد:

- متن نوبت آخر دستیار برای عبارت‌های «image generation failed» / «generation failed» (و معادل روسی) بررسی می‌شود؛ اگر تازه باشد، نتیجه `generation_failed` است.
- این تشخیص بر سیگنال «تصویر جدید» اولویت دارد، بنابراین تصویر کهنه/ناقص به‌عنوان موفقیت تحویل داده نمی‌شود.
- در انتظارهای تطبیقی (adaptive timeout) هم همین متن دیده شود، سریع شکست می‌خورد (بدون صبر تا پایان بودجه).
- خروجی: خطای typed با پیام «ChatGPT reported "Image generation failed" — no usable image was produced…» و کد `image_generation_failed` (HTTP 422).

در پنل، Job با وضعیت **failed** و همان پیام در ستون OUTPUT/آخرین وضعیت دیده می‌شود. هیچ retry خودکاری انجام نمی‌شود (طبق قرارداد: فقط عدم‌قطعیت خودکار نیست؛ خطای تولید هم بدون اجازه تکرار نمی‌شود). راه‌حل: در همان چت **Try again** را بزن یا Job را با همان prompt دوباره ثبت کن.

> پس از هر آپدیت، workerها را Stop → Start کن تا وصله روی کپی gateway اعمال شود (patch idempotent و guarded است).


## بهینه‌سازی دور دوم — v0.11

### ۱) انتظار رندر: از ۱۵ ثانیه ثابت به سقف قابل تنظیم

Upstream بعد از تشخیص تصویر، ۱۵ ثانیه ثابت صبر می‌کرد (`RENDER_WAIT_MS`). یک پچ adaptive
نوشتیم که منتظر کامل‌شدن `<img>` تمام‌اندازه بماند؛ در اجرای واقعی هر بار به سقف ۱۵s می‌خورد،
چون تصویر از مسیر backend/canvas خوانده می‌شود و در DOM به‌صورت `<img>` بزرگ و پایدار
ظاهر نمی‌شود. بنابراین پچ حذف شد و به‌جایش:

- `render_wait_sec` (پیش‌فرض **۸**، بازه ۳–۶۰) به worker پاس می‌شود (`RENDER_WAIT_SEC`).
- مسیر استخراج خودش تا آماده‌شدن تصویر polling می‌کند، پس این عدد فقط **سقف** است.
- تست زنده: با `render_wait_sec=5` یک Job مرجعی واقعی در **۵۳.۹۹s** کامل شد
  (`Waiting 5s...` سپس `Canvas extraction successful`)، در حالی که با ۱۵s همان Jobها
  ۵۷.۹–۷۳.۹s بودند (زمان تولید مدل هم متغیر است).
- بعد از تغییر تنظیم، worker را Stop/Start کن (env در استارت خوانده می‌شود).

### ۲) کوچک‌سازی اختیاری مرجع در مرورگر (opt-in)

در Image Studio یک تیک «Optimize large references» اضافه شد:

- فعال بودن: تصاویری که ضلع بزرگ‌شان > ۲۰۴۸px یا حجم‌شان > ۲.۵MiB است، با
  `createImageBitmap` + canvas به WebP (کیفیت ۰.۸۵، حداکثر ۲۰۴۸px) تبدیل می‌شوند —
  فقط اگر خروجی کوچک‌تر از فایل اصلی باشد.
- **پیش‌فرض خاموش** است (opt-in): با خاموش بودن، همان فایل انتخاب‌شده byte-for-byte آپلود می‌شود.
- اندازه‌گیری زنده: دو PNG ۴.۱MiB → دو WebP **۱.۰MiB** (جمع ۸.۲ → ۲.۱MiB)؛ Job در صف
  با `refs=2` و فایل‌های `image/webp` در `data/uploads` تأیید شد.
- سمت سرور هیچ re-encode/resize انجام نمی‌دهد و محدودیت‌های رسمی همان‌ها هستند.

### ۳) مواردی که عمداً پیاده نشدند

| مورد | دلیل |
|---|---|
| multer → diskStorage در Gateway | نیاز به تغییر ساختاری مسیر buffer→path در generate و edit، ریسک رگرسیون بالا؛ سود آن فقط RAM نودی است که با سقف ۵۰MiB کنترل شده |
| کتابخانهٔ مراجع | نیاز به retain/reuse + UI انتخاب؛ در backlog |
| fill-then-attach | ممکن است React متن را با attach پاک کند؛ با insertText فعلی تایپ زیر ۱s است و سود حاشیه‌ای کم |


## طبقه‌بندی خطا، ابزار آشتی و بررسی پچ‌ها — v0.12

### خطاهای Gateway حالا از body خوانده می‌شوند

| error_kind | نتیجه | چرا |
|---|---|---|
| `page_load_failed`, `login_failed`, `login_required`, `upload_failed`, `invalid_request`, `unauthorized`, `queue_full` | `failed` | پیش از ارسال به ChatGPT شکست خورده؛ چیزی تحویل نشده |
| `policy_violation`, `refused`, `image_generation_failed` | `failed` | provider صریحاً گفته تصویری تولید نشده |
| `timeout`, `server_error`, بدون kind | `unknown` | واقعاً نامعلوم؛ هیچ retry خودکاری انجام نمی‌شود |

پیام Job حالا شامل kind، پیام Gateway و `login_blocker` است؛ برای failed عبارت
«safe to re-submit» و برای unknown «check the account manually before retry» ثبت می‌شود.
تست‌های منفی: ۵۰۰ با `page_load_failed` → failed؛ ۵۰۰ بدون kind → unknown.

### ابزار `scripts/resolve_unknown.py`

```bash
python scripts/resolve_unknown.py --password "$ADMIN_PASSWORD"                 # فقط لیست
python scripts/resolve_unknown.py --password ... --match "page_load"           # فیلتر
python scripts/resolve_unknown.py --password ... --resolution not_delivered \
    --match "page_load" --yes                                                  # اعمال
```

- پیش‌فرض read-only است؛ بدون `--yes` هیچ نوشتنی انجام نمی‌شود.
- فقط Jobهای `unknown` که هنوز `resolution` ندارند.
- اسکریپت **همهٔ صفحه‌های** `unknown` را با `GET /api/jobs?status=unknown&offset=…` می‌پیماید
  (نه فقط ۲۰۰ ردیف جدید). در رخداد ۲۰۲۶-۱۲-۱۸، ۱۰۲ unknown باز وجود داشت که فقط ۳۶ موردش در
  صفحهٔ جدید بود؛ `offset/status` به `/api/jobs` اضافه شد تا هیچ موردی پشت صفحه اول پنهان نماند.
- `selftest.py` برای هشدار «نیاز به اقدام اپراتور» `unresolved_unknown` را می‌شمارد؛
  `unknown` کل شامل تاریخچهٔ resolve‌شده هم هست و نباید ملاک هشدار باشد.
- هر resolve از مسیر endpoint یک‌بارمصرف + audit استفاده می‌کند و upload مرجع را آزاد می‌کند.
- هرگز چیزی را دوباره submit نمی‌کند.

> ۱۵ Job `unknown` فعلی (خطای page-load پیش از ارسال) هنوز به‌صورت دستی تأیید نشده‌اند؛
> خروجی dry-run لیست آن‌ها را نشان می‌دهد. با `--resolution not_delivered --yes` بسته می‌شوند
> و uploadهایشان آزاد می‌شود.

### بررسی پچ‌ها در doctor

`python scripts/doctor.py` حالا:
- وجود `ninja:fast-prompt-insert` را در هر workspace نصب‌شده چک می‌کند (WARN + راهنمای Stop→Start).
- برای workerهای در حال اجرا بررسی می‌کند `RENDER_WAIT_SEC` با تنظیم `render_wait_sec` یکی باشد.
- در اجرای واقعی: `[PASS] worker patches: prompt-insert present in 2 workspace(s); render cap matches`.

### ایزوله‌کردن تست‌ها

تست‌ها پورت‌ها را از `GATEWAY_PORT_BASE` می‌گیرند (conftest → 43000) تا worker زندهٔ پنل
(41000-41999) با تست‌ها تداخل نکند. کل تست‌ها **با پنل و worker زندهٔ در حال اجرا** اجرا شد و
سبز ماند (۱۵۷ passed، ۱ skipped).

### تمرین‌های واقعی این دور

| تمرین | نتیجه |
|---|---|
| backup زنده از دادهٔ واقعی | ۲۸ فایل · ۵۰.۹۹MB · `verify OK` · `PRAGMA integrity_check=ok` · ۴۰ Job در snapshot |
| restore به پوشهٔ خالی | ۴۰ Job و ۲۴ فایل گالری بازیابی شد؛ uploadها (طبق طراحی) در بکاپ نیستند |
| دوام Job در صف با ری‌استارت پنل | Job `queued` با `refs=1` و upload موجود پس از restart؛ سپس cancel و آزادسازی upload |
| اجرای تست‌ها با worker زنده | ۱۵۷ passed، ۱ skipped (بدون تداخل پورت) |

### اعتبارسنجی‌هایی که هنوز انجام نشده (صادقانه)

- **۱۰ اکانت واقعی**: نیاز به ۱۰ اکانت/سرور واقعی؛ ابزار `capacity_report.py` آماده است.
- **۲۴–۴۸ ساعت auto-login**: نیاز به گذشت زمان؛ فقط رفتار کوتاه‌مدت دیده شده.
- **timerهای لینوکس**: فایل‌های systemd آماده‌اند ولی روی این ماشین (Windows) فعال نشده‌اند.



## نوسان موقتی session / شبکه (رفتار واقعی و hanya-handling)

### علت `session: unverified` لحظهای
وقتی worker تازه استارت میشود، gauge `gpt_web_gateway_session_valid` از 0 شروع میشود تا اولینprobe موفق (warm-up). در این پنجره (معمولاً ۵–۲۰ ثانیه) پنل `unverified` نشان میدهد. **این به معنای منقضی شدن سسن نیست.**

محافظتهای موجود ( نیاز به پچ جدید ندارد):
- `unknown`probeها gauge را پایین نمیآورند.
- flapping guard: دو negative متوالی لازم است تا gauge به 0 برود.
- warm-up موقع استارت، قبل از اولین Job، سسن راrellogin میکند.
- **تست عملی**: Job بلافاصله بعد از restart (با session=unverified) ارسال شد؛ Job در ۲۲ ثانیه دید `session: connected` و در ۱۴۹ ثانیه `completed` — یعنی پنجرهٔ unverified عملاً Job را خراب نمیکند.

### خطاهای موقتی شبکه (`ERR_INTERNET_DISCONNECTED` / `ERR_NAME_NOT_RESOLVED`)
اگر میزبان موقتاً ابترنت را از دست بدهد:
- Gateway `page_load_failed` برمیگرداند (یک خطای **قطعیpre-send**: هیچ پرامپتی ارسال نشده).
- Hub Job را `failed` با دلیل واضح علامتها میزند **و retry-automatic نمیکند** (قانون پروژه: upstream-uncertain هرگز تکرار نمیشود).
- با برگشتnetwork،下一个 Job عادی完成 میشود — نیاز به دخالت دستی نیست.
- اگر Job به `unknown` رفت (پاسخ ناقص/timeout)، آنرا با `scripts/resolve_unknown.py --yes` reconciliation کن؛ هرگز تکرار خودکار نشود.

### اپراتور چه ببیند / چه کند؟
| مشاهده | معنی | اقدام |
|---|---|---|
| `unverified` چند ثانیهای بعد از start | gauge در انتظارwarm-up | None — صبر کن |
| `unverified` + `session_blocker: device_verification` | OpenAI verification خواسته | `/login` دستی ( Auto-login پچ v5 دکمهٔ password path را میزند) |
| `failed` + `page_load_failed: ERR_INTERNET_DISCONNECTED` | قطعی موقتی شبکهhost | Job دوباره ثبت کن (پرامپت ارسال نشده) |
| `unknown` + timeout | نتیجه مبهم upstream | `resolve_unknown.py` (فقط با --yes) |

### تنظیمات مربوطه
- `max_running_accounts` = **3** (تا هر سه اکانت همزمان online شوند).
- worker policy: on-demand — اکانت بیکار بعد از ۲۰ دقیقه متوقف میشود (طبیعی). Job بعدی آنرا بیدار میکند.

### آزمون دستی انقضای نشست (تأییدشده روی اکانت واقعی)

1. Worker اکانت را Stop کن و `data/accounts/<id>/gateway/auth/session.json` را به نام دیگری جابه‌جا/پاک کن (نسخهٔ پشتیبان نگه دار).
2. Start بزن و بدون هیچ دخالت دیگری منتظر بمان.
3. در لاگ باید ببینی: ایمیل → «Verification screen detected — clicking Continue with password» → «Filled password» → «TOTP code field found in frame» → «Entering TOTP code» → «Login flow finished» → «Session saved» → `session ready — state=in`.
4. پنل `session: connected` می‌شود، `session.json` دوباره ساخته می‌شود و Job بعدی عادی `completed` می‌شود.
5. اگر شکست خورد: `session_blocker` و `session_blocker_hint` در پنل/لاگ را ببین؛ در صورت نیاز یک‌بار دستی از `/login` وارد شو.

> این آزمون روی اکانت DeenRosamond انجام و موفق شد (بدون دخالت اپراتور).
> توجه: TOTP سگمنتی داخل iframe (۶ فیلد تک‌رقمی) با پچ `ninja:totp-all-frames-v2` پشتیبانی می‌شود؛ با DOM ساختگی تست شده، نه MFA واقعی OpenAI.

## Quality Loop — بازبینی و اصلاح هوشمند (قابل انتخاب موقع تولید)

**Quality Loop** همان گیت کیفیت است که حالا به‌صورت **انتخاب per-job در Image Studio** هم در دسترس است:

| ورودی | معنی |
|---|---|
| `Off` | بدون بازبینی؛ تصویر اول تحویل می‌شود (یا تابع تنظیمات سراسری) |
| `1 round` | بازبینی + حداکثر یک اصلاح در همان چت |
| `2 rounds` | بازبینی + حداکثر دو چرخهٔ اصلاح |
| `3 rounds` | بازبینی + حداکثر سه چرخهٔ اصلاح |

**هر چرخه:** تصویر فعلی در همان `conversation_id` بازبینی می‌شود؛ اگر متن/عدد غلط بود، یک پرامپت اصلاحی («فقط متن/عدد را درست کن، ترکیب را تغییر نده») در همان چت فرستاده می‌شود و تصویر جدید با همان معیار سخت‌گیرانه دوباره نمره می‌گیرد:
- نمرهٔ بهتر ⇒ همان تصویر «بهترین» می‌شود و چرخه ادامه پیدا می‌کند؛
- نمرهٔ بدتر ⇒ همان تصویر قبلی بهترین می‌ماند و چرخه **متوقف** می‌شود.

**معیار سخت‌گیرانه:** هر حرف/رقم اشتباه (مثل ۱۵ که ۵۱ نوشته شود) حتی با نمرهٔ کلی بالا هم «نیاز به اصلاح» است؛ نمرهٔ کلی از ضعیف‌ترین نمرهٔ متنی/عددی بالاتر نمی‌رود. RTL و نیم‌فاصله هم چک می‌شود.

**هزینه و محافظ‌ها:** هر round = یک تولید اضافه (سهمیه/زمان)؛ فقط وقتی ایراد متنی/عددی هست تولید می‌شود؛ حداکثر ۳ چرخه؛ خطای بازبینی/اصلاح Job را fail نمی‌کند و نسخهٔ قبلی حفظ می‌شود. URL نسخهٔ اول و تاریخچهٔ نمره‌ها در `quality_meta` می‌ماند. اگر `Off` بگذاری، تنظیم سراسری `Quality gate` (0/1/2) و `Quality threshold` اعمال می‌شود.

## سنجش واقعی و Soak — v0.16

- `scripts/capacity_report.py --submit --yes --accounts 10 --out docs/measurements/...json`
  تنها راه ادعای ظرفیت است؛ خروجی JSON ثبت می‌شود و method/plan/quota در
  `docs/MEASUREMENTS_FA.md` مستند شده است.
- `scripts/soak.py --hours 48 --interval 900 --out logs/soak.csv` هر ۱۵ دقیقه health،
  session، queue و disk را ثبت می‌کند؛ `--submit --yes --jobs N` سقف واقعی Job را
  محدود می‌کند. پیش‌فرض بدون Job است تا سهمیه مصرف نشود.
- `login_issue` فقط برای worker آنلاینِ غیر-connected ثبت می‌شود؛ اکانت stopped هشدار
  کاذب نمی‌سازد.
- CI اکنون coverage gate (حداقل ۷۹٪)، browser smoke هشت view و `pip-audit` روی
  `requirements.lock` را اجرا می‌کند؛ نصب‌ها hash-pinned هستند.

- برای اجرای ۴۸ ساعته روی سرور: deploy/ninja-soak.service را نصب کن؛ CSV هر سیکل fsync می‌شود و پس از ری‌استارت سرویس، بدون هدر تکراری ادامه می‌دهد. رمز را در /etc/ninja-soak.env بگذار.

### به‌روزرسانی v0.21.0 — بک‌لاگ unknown، pin دروازه، seed مرورگر و soak

- **بک‌لاگ unknown:** ۱۰۲ Job `unknown` تاریخی (همگی از دو اکانت Free حذف‌شده؛ ۶۹+۳۳) با
  `resolve_unknown.py --resolution abandoned --note "..." --yes` یک‌بار و audit‌شده reconcile شدند
  (۳۶ + ۶۶). هیچ‌چیز upstream دوباره ارسال نشد؛ تصاویر گالری حفظ شد؛ طبق invariant وضعیت `unknown`
  بازنویسی نشد. الان `unresolved_unknown=0` (و `unknown=102` تاریخی)؛ `selftest` باید ۱۵ PASS / ۰ WARN /
  ۰ FAIL و `audit_integrity` باید ۱۱ PASS / ۱ WARN (فقط تاریخچهٔ ۵۶۳ Job اکانت‌های حذف‌شده) / ۰ FAIL بدهد.
- **باگ ابزار resolve (رفع‌شده):** نسخهٔ قبلی فقط `GET /api/jobs?limit=200` را می‌خواند و از ۱۰۲ unknown
  فقط ۳۶ مورد جدید را می‌دید. `/api/jobs` حالا `offset` و فیلتر `status` (اعتبارسنجی‌شده) دارد و
  `resolve_unknown.py` همهٔ صفحه‌های `status=unknown` را می‌پیماید (با dedupe). `selftest` نیز برای هشدار
  «نیاز به اقدام» `unresolved_unknown` را می‌شمارد، نه کل `unknown`.
- **CI (وضعیت v0.20.0):** `full-suite` به‌دلیل clone شدن `main` بالا (2.18.0، `a15c8cc`) و drift چهار
  anchor پچ (`refine_no_stale`، `reference_output_scope`، `single_image_turn`، `ready_image`) ۱۴ تست را
  می‌شکست؛ `browser` به‌دلیل پلن `unknown` اکانت seed و گیت واقعی paid هیچ Jobی dispatch نمی‌شد.
  رفع: pin دروازه + `tests/test_gateway_pin.py`؛ پاسخ‌های `/login/plan` و `/login/settings` در fake
  gateway (عضو signed-in پلن Plus) + probe صریح `/api/accounts/{id}/plan` و assert پلن paid در
  `seed_demo.py` + `tests/test_ci_seed.py`. تأیید زندهٔ محلی seed روی پنل تازهٔ موقت: `plan=plus/paid`،
  Job موفق complete، Job دوم unknown، exit 0.
- **soak ۲۴ ساعته (در حال اجرا):** `scripts/soak.py --hours 24 --interval 300 --submit --yes --jobs 3
  --out data/soak/soak.csv --summary data/soak/summary.json` به‌صورت detached (PID 48588). سه Job
  probe (`f6ea173f`، `85a3e54e`، `f0535257`) همگی `completed` با ۱ تصویر؛ چرخه‌ها هر ۵ دقیقه در
  `data/soak/soak.csv` ثبت می‌شوند. **در زمان گزارش کامل نشده**؛ نتیجهٔ نهایی پس از ۲۴ ساعت از CSV
  خوانده شود.
- **تست/انتشار:** `495 passed, 2 skipped`، coverage **86.94٪** (گیت ۸۳٪)؛ تست‌های جدید: ۵ (pin) +
  ۳ (CI seed) + ۵ (بک‌لاگ/صفحه‌بندی) = ۱۳؛ نسخه `0.21.0`؛ seal؛ push؛ پنل با کد جدید و vendor pin‌شده.
  CI روی `1becc65` سبز شد (هر سه job: `static`، `full-suite`، `browser`؛ run `50183969145`). soak در حال اجراست؛ ۴ چرخهٔ اول `reachable=True` ثبت شد.

### به‌روزرسانی v0.21.1 — صداقت soak: gap خواب میزبان و `--analyze`

- اجرای زندهٔ `soak.py` اکنون اگر فاصلهٔ دیواری دو چرخه از `interval × gap-factor` (پیش‌فرض ۲٫۵،
  حداقل ۶۰s) بیشتر شود، به `note` ردیف `gap_s=<ثانیه>` اضافه می‌کند و در stderr هشدار
  «host sleep gap … effective coverage is lower than wall time» می‌دهد.
- `python scripts/soak.py --analyze <csv> --interval 300` (بدون پنل/رمز) گزارش می‌دهد:
  `window_hours`، `expected_cycles`، `cycle_coverage_percent`، `gaps`، `gap_minutes`،
  `effective_hours`، `effective_coverage_percent`، `submitted_probes`، `online_worker_cycles`،
  `unreachable_cycles`، `login_issue_cycles`.
- **وضعیت soak ۲۴h تا 2026-12-18T07:31Z:** ۳۹ چرخه، ۰ unreachable، ۰ login issue، ۳ probe موفق؛ اما
  **۳۱۰٫۴ دقیقه gap خواب میزبان** (`00:21→05:31Z`) → پوشش مؤثر ۳٫۰۹h از پنجرهٔ ۸٫۲۶h (۳۷٫۴٪).
  پایان برنامه‌ریزی‌شده `2026-12-18T23:15:40Z`؛ بعد از آن `--analyze` نهایی ثبت شود.
- **CI v0.21.1 روی `de14480` سبز شد** (هر سه job؛ run `50251046273`). `soak.csv` پس از restart پنل هم
  `reachable=True` ادامه داد (ردیف‌های 07:36/07:41/07:46Z).
- **UX فاز ۵ (commit `536b3f4` کار هم‌زمان):** RTL واقعی فارسی، More sheet موبایل + CTA شناور Studio،
  دیالوگ‌های Darkroom؛ CI روی آن سبز (`50234494249`)؛ پنل پس از restart همان کد را سرو می‌کند.

### به‌روزرسانی v0.21.2 — رفع deadlock پلن کهنه (بیدارکردن برای re-verify + audit دوره‌ای)

- **مشکل:** با TTL ۲۴h، اکانت idle/stopped با snapshot کهنه `plan_status=unknown` می‌گرفت و
  `_wake_for_queue` (که فقط fresh paid را بیدار می‌کرد) آن را skip می‌کرد → Job صف‌شده هرگز
  probe نمی‌خورد و dispatch نمی‌شد؛ همچنین اکانت stopped که به Free تنزل می‌کرد بدون بیدارشدن
  خودکار حذف نمی‌شد.
- **رفع:** (۱) `_wake_for_queue` حالا snapshot کهنه (paid یا free) را بیدار می‌کند ولی fresh
  Free/never-verified را نه؛ (۲) `_audit_stale_plans` پس از reap در هر tick حساب‌های stopped با
  snapshot کهنه را حداکثر یک‌بار در ۶ ساعت بیدار می‌کند؛ Stop اپراتور و worker در حال اجرا skip
  می‌شوند؛ (۳) dispatch تا رسیدن خوانش تازه بسته می‌ماند؛ پس از اتصال، `_apply_session_states`
  probe را زمان‌بندی می‌کند و نتیجهٔ fresh (paid یا Free→حذف) ذخیره می‌شود.
- **تست‌ها:** `tests/test_plan_audit.py` (۵ تست: بیدارشدن فقط stale، احترام به Stop، cooldown ۶h،
  skip worker در حال اجرا/archived/fresh، بازیابی dispatch پس از probe تازه، حذف Free پس از probe
  تازه) + به‌روزرسانی تست stale در `test_plan_policy.py`. ترتیب حلقهٔ scheduler در AGENTS ثبت شد.
- CI این commit: **CI روی `6acdb63`: سبز** — هر سه job (`static`، `full-suite`، `browser`) موفق (run `50254380972`).. پنل پس از restart روی `0.21.2`؛ soak ۲۴h همچنان در حال اجراست.

### به‌روزرسانی v0.21.3 — رمزنگاری اعتبارنامهٔ auto-login در حالت سکون (DPAPI روی ویندوز)

- `data/accounts/<id>/auto-login.json` پیش‌تر فقط با مجوز ۰۶۰۰/ACL محافظت می‌شد و متن ساده بود.
  از v0.21.3 روی ویندوز محتوای اعتبارنامه با **DPAPI (current-user)** مهر می‌شود:
  `{"v": 1, "dpapi": "<base64>"}`؛ بدون پروفایل همان کاربر ویندوز (کپی data/بکاپ روی ماشین/کاربر
  دیگر) قابل خواندن نیست. `hub/secure_store.py` تنها پیاده‌سازی encode/decode است و هر دو خواننده
  (`accounts.read_auto_login` و `worker_setup._read_auto_login`) از آن استفاده می‌کنند.
- فایل‌های plaintext قدیمی هنگام اولین خواندن به‌صورت خودکار به پاکت DPAPI مهاجرت می‌کنند (بهترین
  تلاش؛ اگر نوشتن ممکن نباشد خواندن ادامه دارد). `set_auto_login` اتمیک می‌نویسد و مجوز tmp/نهایی
  را حفظ می‌کند.
- **محدودیت صادقانه:** روی لینوکس DPAPI وجود ندارد؛ فایل همان JSON متن ساده با ۰۶۰۰ می‌ماند
  (مستند است). بکاپ‌های ویندوزی حاوی پاکت DPAPI روی کاربر/ماشین دیگر قابل بازیابی نیستند؛ در آن
  صورت اعتبارنامه را دوباره وارد کنید. API هرگز password/totp را برنمی‌گرداند (`configured`/
  `has_totp` فقط) و worker فقط `CHATGPT_EMAIL/PASSWORD/TOTP_SECRET` را می‌بیند.
- تست‌ها: `tests/test_secure_store.py` (۸ تست: roundtrip پاکت و نبود plaintext، سازگاری legacy و
  پاکت‌های خراب، fallback بدون DPAPI، ذخیره/خواندن API + `worker_env` + یکتایی ایمیل با پاکت،
  مهاجرت خودکار، فایل خراب، fallback لینوکس ۰۶۰۰، DPAPI واقعی ویندوز). تست‌های TOTP و ACL به
  خوانندهٔ decode‌کننده به‌روز شدند.
- **تأیید زنده:** فایل زندهٔ `auto-login.json` با `GET /api/accounts/{id}/auto-login` از plaintext به پاکت DPAPI مهاجرت کرد (`v=1`، `dpapi=true`، `password` plaintext دیگر در فایل نیست، ۰ افشای email/password/TOTP). سپس `session.json` حذف و worker ری‌استارت شد: لاگ `Session check returned "out" — triggering auto-login` → `Entering TOTP code`/`Submitted TOTP` (رمزگشایی موفق فایل مهرشده) → `Workspace chooser — selecting personal workspace` → `Login flow finished — chat interface rendered` → `Session saved` → حساب `connected/paid/identity=verified`؛ پس از تأیید، backupهای plaintext حذف شدند؛ `selftest` ۱۵ PASS/۰ WARN/۰ FAIL و `audit_integrity` ۱۱ PASS/۱ WARN/۰ FAIL.
- CI: **CI روی `33c4124`:** `full-suite` (لینوکس: **516 passed, 1 skipped**، coverage **86.38٪**) و `browser` سبز بودند ولی `static` در mypy (`no-any-return` در `worker_setup`) شکست خورد؛ با `cast` در commit `d46ef04` رفع شد و **CI روی `d46ef04` هر سه job سبز** شد (run `50258712829`).

### به‌روزرسانی v0.21.4 — رفع cache نشست در بیدارکردن پلن کهنه + سقف مصرف تصویر provider

- **باگ پیدا‌شده در تأیید زندهٔ v0.21.2:** وقتی worker در همان پروسهٔ پنل idle-reaped می‌شد،
  `ctx.session_states[aid]` روی «connected» می‌ماند؛ workerِ بیدارشده دوباره connected می‌شد
  (`connected → connected`) و `_apply_session_states` هیچ transition نمی‌دید → probe پلن/هویت
  زمان‌بندی نمی‌شد و اکانت `plan_stale` می‌ماند تا `_refresh_plans` ۶ساعته. رفع:
  `_track_session_states` قبل از early-return همهٔ idهای غیر-running را از `ctx.session_states`
  حذف می‌کند. تست: `test_wake_after_stop_reprobes_plan_and_identity` در `tests/test_plan_audit.py`.
- **تأیید زندهٔ audit پلن کهنه (بدون Job، چون سهمیهٔ تصویر provider تمام بود):**
  `idle_worker_shutdown_minutes=1` → worker در ۲٫۱ ثانیه reap شد؛ هر دو timestamp
  (`checked_at` و `settings_checked_at`) به ۴۸h قبل برده شد → `plan_status=unknown`,
  `plan_stale=True`, `accounts_paid=0`, `accounts_plan_stale=1`, `no_paid_accounts=True`.
  سپس scheduler (audit) worker را بیدار کرد: `t=4s online/unverified` → `t=11s connected` →
  **`t=15s plan=paid, stale=False, identity=verified`**؛ لاگ `GET /login/plan` و `/login/settings`
  و `[startup] session ready — state=in` را نشان داد؛ `no_paid_accounts` خودکار ack شد. پس از
  تست، کنترل idle به ۲۰ برگشت و اسنپ‌شات تازه حفظ شد؛ `selftest` ۱۵/۰/۰ و `audit` ۱۱/۱/۰.
- **سقف مصرف تصویر ChatGPT (رویداد واقعی):** Job آزمایشی زندهٔ ما (`aa74a9f3`) با پاسخ متنی
  provider «There's not enough usage available on your plan to create images right now…»
  مواجه شد؛ gateway پس از ۲۴۰s آن را `unknown` (timeout) کرد. چون log نشان می‌داد تصویری تولید
  نشده، Job با resolver یک‌بارمصرف به **`not_delivered`** حل شد (بدون ارسال مجدد؛
  `unknown=103` تاریخی، `unresolved_unknown=0`). این یک **محدودیت سهمیهٔ provider** است نه باگ کد؛
  تا ریست‌شدن سهمیه، Job زندهٔ جدید نفرستید (soak هم بودجهٔ ۳ probe را قبلاً مصرف کرده و فقط پایش
  می‌کند). اگر متن سقف مصرف به‌عنوان refusal سریع طبقه‌بندی شود، ارتقای بعدی gateway predicate است.
- **soak تا `09:07Z`:** ۵۸ چرخه، ۵۸ reachable، ۰ unreachable، ۲ `login_issue` گذرا (warm-up پس از
  restartهای پنل در 08:06 و 08:51)، ۱ gap خواب میزبان ۳۱۰٫۴m، `effective_hours=4.68` (~۴۷٫۵٪ پوشش
  تا این لحظه). soak همچنان تا `23:15:40Z` ادامه دارد.

### به‌روزرسانی v0.21.5 — fast-fail متن سقف مصرف/usage limit و بازگردانی refusal در predicate

- **مشکل ۱ (زنده 2026-12-18):** پاسخ متنی ChatGPT «There's not enough usage available on your
  plan to create images right now…» با الگوهای موجود predicate (فقط «reached your image creation
  limit») تطبیق نمی‌کرد؛ gateway تا ۲۴۰s منتظر می‌ماند و Job با ۵۰۴ → **`unknown`** می‌شد (Job
  `aa74a9f3` و `0f4d1643`). این یک سقف قطعی provider است نه outcome نامعلوم.
- **مشکل ۲ (رگرسیون پچ):** پچ refine نسخهٔ v0.18.2 خط `if (tailChanged && refusalPatterns.some(...))
  return 'refused';` را از predicate حذف کرده بود؛ refusalهای غیر از بنر «we're so sorry» هم به
  timeout می‌رفتند. حالا در همان asset برگشته و تست رفتاری دارد.
- **رفع:** asset `hub/patches/refine_text_reply_fastfail.js` با `usageLimitPatterns`
  («not enough usage available»، «image generation limit/creation limit»، …) در صورت **متن جدید**
  در نوبت assistant مقدار `'limit'` می‌دهد → gateway `rate_limit`/429 → hub Job **`rate_limited`**
  + `cooldown_until` (پیش‌فرض ۳۰ دقیقه) و هیچ auto-retry؛ `unknown` نمی‌شود. `_patch_refine_text_reply_fastfail`
  حالا **upgrade-aware** است: workerهای موجود (v0.18.2–v0.21.4) در Start بعدی بلوک قدیمی درجا با
  asset جدید جایگزین می‌شوند (idempotent؛ current = no-op).
- **تأیید زنده:** پس از restart پنل، worker copy دارای نشانگرهای
  `ninja:usage-limit-text-fastfail` و خط `refusalPatterns...return 'refused'` شد. Job
  `a66f797b` در حالی که سهمیهٔ تصویر provider هنوز تمام بود: queued → running → **`rate_limited`
  در ۲۷٫۲ ثانیه** (gateway 429 در ۲۲٫۹s؛ قبلاً ۲۴۰s → `unknown`). خطا:
  `Provider rate-limited this account; paused until 2026-12-18T10:01:45Z. No automatic retry.`;
  `rate_limited` در health از ۴ به ۵ رفت، `unknown` روی ۱۰۴ تاریخی ثابت ماند،
  `unresolved_unknown=0`؛ حساب در cooldown ۳۰ دقیقه‌ای تا `10:01:45Z` (پس از آن اگر سهمیه هنوز
  تمام باشد، دوباره سریع `rate_limited` می‌شود). `selftest` ۱۵/۰/۰؛ `audit` ۱۱/۱/۰.
- **تست‌ها:** `tests/test_usage_limit_fastfail.py` (۴ تست: نشانگرها/حفظ refusal/idempotence،
  رفتار predicate برای usage/refusal/policy/text_reply/متن قدیمی، ارتقای درجای worker قدیمی،
  نگاشت 429/rate_limit). `unknown=104` تاریخی، `unresolved_unknown=0`.
- soak همچنان تا `23:15:40Z` ادامه دارد؛ Job probe جدیدی ارسال نمی‌شود (بودجهٔ ۳ probe مصرف شده و
  سهمیهٔ تصویر provider محدود است).

### به‌روزرسانی v0.21.6 — نمایان‌کردن cooldown provider در health و selftest

- **شکاف دیده‌شده در 2026-12-18:** پس از fast-fail سقف مصرف، هر دو اکانت paid در cooldown بودند
  (personal تا `10:01:45Z`، business تا `13:15:00Z`) ولی `health` فقط `accounts_paid=2` می‌گفت و
  `selftest` هم WARNی نداشت (در آن لحظه ۱۷ PASS/۰ WARN) — اپراتور ممکن بود پنل را «آماده» ببیند در
  حالی که تا پایان cooldown هیچ dispatchی ممکن نبود.
- **رفع:** (۱) `/api/health` شمارندهٔ `accounts_cooldown` را اضافه کرد (اکانت‌های non-archived با
  `cooldown_until` در آینده؛ فقط عدد، بدون timestamp/نام). (۲) `scripts/selftest.py` برای هر اکانت
  در cooldown یک WARN (`account:<name>:cooldown: provider cooldown until ...`) و اگر همهٔ اکانت‌های
  قابل‌استفاده در cooldown باشند WARN `provider_cooldown` («all N usable account(s) are in provider
  cooldown; dispatch waits until cooldown expiry (no automatic retry)») می‌دهد؛ FAIL نیست چون
  محدودیت موقت provider است و پلن/هویت دست‌نخورده‌اند. cooldown هیچ‌وقت باعث حذف خودکار یا
  auto-retry نمی‌شود.
- **تأیید زنده پس از restart پنل:** `health` → `accounts_paid=2`, `accounts_cooldown=2`؛
  `selftest`: **۱۷ PASS / ۳ WARN / ۰ FAIL** (۲ WARN اکانتی + WARN «all 2 usable accounts in provider
  cooldown»؛ cooldownهای `10:01:45Z` و `13:15:00Z`). اجرای اول بلافاصله بعد از restart یک FAIL
  گذرای `session=unverified` داشت و پس از warm-up پاک شد. `audit`: ۱۱ PASS/۱ WARN/۰ FAIL؛ `doctor`:
  ۲۴ pass/۱ warn (RAM). اکانت‌ها: ۲ (Thomas Plus personal/Plus و Business workspace/Business — از
  قابلیت multi-workspace session هم‌زمان که هنوز commit نشده است).
- **تست‌ها:** `tests/test_selftest.py` (+۲ تست: WARN cooldown برای یک/همه اکانت‌ها و PASS برای
  cooldown منقضی؛ شمارندهٔ health فقط non-archived future و بدون افشای timestamp/نام).
- CI: **CI روی `add4177`: سبز** — هر سه job (`static`، `full-suite` لینوکس **523 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50271025461`).

### به‌روزرسانی v0.21.7 — هشدار بیرونی cooldown در watch و تأیید زندهٔ بازیابی پس از cooldown

- **هشدار `provider_cooldown` در `scripts/watch.py`:** وقتی **همهٔ** اکانت‌های paid در cooldown
  باشند (`accounts_cooldown >= accounts_paid > 0`) هشدار «All N paid account(s) are in provider
  cooldown; dispatch waits until cooldown expiry (no automatic retry).» تولید می‌شود؛ cooldown
  جزئی (مثلاً ۱ از ۲) هشدار نمی‌دهد و پنل قدیمی بدون این شمارنده‌ها هم هشدار نمی‌دهد. با سایر
  هشدارها (unresolved unknown/identity/disk/queue stall) جمع می‌شود. تست‌ها در
  `tests/test_wave4_ops.py` (+۱ تست).
- **تأیید زندهٔ بازیابی پس از cooldown:** پس از انقضای cooldown اکانت personal در `10:01:45Z`،
  در `10:06Z` یک Job زندهٔ دستی روی «Thomas Plus» ارسال شد: `queued → running → **completed`
  در ۳۳٫۳ ثانیه** (`/v1/images/generations` در ۲۸٫۰۵s؛ لاگ `[image-latency] path=ready_card
  detect_ms=18764 extract_ms=2434`)؛ `image_count=1`، تصویر PNG با **۶۱۷٬۵۰۸ بایت** از
  `/api/images/<job>` (HTTP 200)؛ `thinking_requested/applied=high`, `thinking_verified=1`؛
  `completed` ۳۵۵→۳۵۶؛ `unknown` روی ۱۰۴ تاریخی ثابت؛ `unresolved_unknown=0`؛ `rate_limited=6`.
  یعنی provider پس از سقف مصرف دوباره اجازهٔ تولید داد؛ cooldown هنگام ارسال رعایت شد (Job در
  مدت cooldown dispatch نشد و هیچ auto-retry رخ نداد) و پس از انقضا با ارسال دستی موفق شد.
- **وضعیت فعلی:** `accounts_cooldown=1` (اکانت business از WIP هم‌زمان تا `13:15:00Z`؛
  cooldown personal منقضی است)؛ اکانت business همچنان `session=unverified` است (WIP) و selftest
  در `10:02–10:05Z` ۱۶ PASS/۲ WARN/۱ FAIL (همان session) داد؛ اکانت personal `connected/paid`
  است. soak همچنان تا `23:15:40Z` فقط پایش می‌کند (بودجهٔ ۳ probe قبلاً مصرف شده).
- CI: **CI روی `ae3233c`: سبز** — هر سه job (`static`، `full-suite` لینوکس **524 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50273102345`).

## ورک‌اسپیس‌های چندگانه — همهٔ ورک‌اسپیس‌ها بررسی، فقط پولی‌ها اضافه/استفاده می‌شوند (v0.22.0)

**قاعدهٔ کاربر (2026-12-18):** وقتی یک اکانت چند ورک‌اسپیس دارد، سشن/پلن هر ورک‌اسپیس بررسی شود؛ اگر
یکی Plus و یکی Business بود هر دو اضافه و قابل استفاده شوند؛ اگر ورک‌اسپیس عادی (personal) Free بود
از آن استفاده نشود؛ در کل فقط ورک‌اسپیس‌های **پولی** اضافه/استفاده می‌شوند.

### شواهد زنده (2026-12-18، همین اکانت)
- صفحهٔ «Choose a workspace» در `auth.openai.com/workspace` دو دکمهٔ
  `button[name="workspace_id"]` نشان داد: «Không gian làm việc của GDC» با مقدار
  `ae73f19f-cea6-4860-89b8-5cd3a7469143` و «H Personal account HCY» با مقدار `7dc061e0-…`.
- عوض‌کردن کوکی `_account` به هر مقدار، همان ورک‌اسپیس را فعال می‌کند: Settings → Account برای GDC
  **Plan … Business** و برای HCY **Plan … Plus** نشان داد. `/backend-api/accounts/check` در هر دو
  حالت `default: guest/Free` برمی‌گرداند؛ پس پلن هر ورک‌اسپیس فقط از Settings خودِ آن ورک‌اسپیس
  خوانده می‌شود.
- پس از re-login اکانت، auto-login ورک‌اسپیس‌ها را ثبت و هر دو Settings را probe کرد؛ Hub ورک‌اسپیس
  پرداختی دوم را به‌عنوان حساب جداگانه ساخت:
  - `Thomas Plus` — target `personal`، پلن `Plus/paid`، سشن `_account=personal`، online/connected.
  - `Thomas Plus · Không gian làm việc của GDC` — target `ae73f19f-…`، پلن `Business/paid`،
    سشن `_account=ae73f19f-…`، online/connected.
  - `health`: `accounts=2`, `accounts_paid=2`, `accounts_free_plan=0`, `accounts_plan_stale=0`؛
    `selftest` در لحظهٔ افزودن هر دو: `17 passed, 0 warnings, 0 failures`؛ `audit_integrity`: `11 passed, 1 warning, 0 failures`.
    پس از تست مصرف Business، سشن Business پس از چند ری‌استارت پنل `unverified` metrics شد؛ یک Stop→Start آن را دوباره
    `online + connected` کرد و `selftest` فعلی `17 passed, 2 warnings, 0 failures` است (هشدارها فقط cooldown provider Business؛
    Personal در 10:01:45Z از cooldown خارج شد و Job زندهٔ `74a4da6b` با ۱ تصویر `completed` شد؛ Business تا 13:15Z cooling است).

### پیاده‌سازی
- **پچ auto-login (`ninja:workspace-choose` + `ninja:workspace-scan`):**
  - انتخاب‌گر، ورودی‌ها (`id` = UUID، نام از title/text، kind personal/business) را در
    `data/accounts/<id>/gateway/auth/workspaces.json` ثبت می‌کند.
  - `CHATGPT_WORKSPACE` (از ستون `workspace_id` حساب) انتخاب می‌کند: خالی/`personal` = ورک‌اسپیس
    شخصی/عادی؛ UUID = همان دکمهٔ دقیق. اگر target در chooser نباشد، به‌جای ورود به ورک‌اسپیس اشتباه/Free
    با `workspace_choice_required` شکست می‌خورد.
  - پس از chat-ready و پیش از saveSession، مرحلهٔ `workspace-scan` برای هر ورک‌اسپیس کوکی `_account` را
    موقتاً عوض می‌کند، Settings → Account را می‌خواند و در پایان کوکی ورک‌اسپیس انتخاب‌شده را برمی‌گرداند؛
    متن خام Settings در `workspaces.json` ذخیره می‌شود. پچ upgrade-aware است و workerهای دارای پچ قدیمی
    را هنگام Start به‌روز می‌کند (workerهای تازه از vendor + همهٔ پچ‌ها ساخته می‌شوند).
- **`hub/workspaces.py`:** `classify_entry` پلن هر ورک‌اسپیس را با `plans.parse_settings` می‌خواند؛
  فقط `PAID_PLANS` مجاز است. `sync_workspace_accounts` پس از ذخیرهٔ پلن (`accounts.save_detected_plan`) و
  پیش از حذف خودکار Free (`plan_policy`) صدا زده می‌شود: برای هر ورک‌اسپیس پرداختی که حسابی با همان
  ایمیل+ورک‌اسپیس ندارد، ردیف حساب جدید با target، نام/نوع ورک‌اسپیس، پورت/worker مستقل،
  `autostart` هم‌سان و **کلون اعتبارنامه‌های DPAPI-sealed** می‌سازد (بدون log). audit:
  `account.workspace_added` (فقط id/نام/پلن). ورک‌اسپیس Free/unknown هرگز اضافه نمی‌شود؛ اگر personal
  Free باشد ردیف خودش طبق سیاست Free حذف می‌شود و حساب Business پرداختی می‌ماند.
- **DB/API:** ستون‌های `workspace_id`, `workspace_name`, `workspace_kind` (migration افزایشی)؛
  `safe_account` آن‌ها را برمی‌گرداند؛ `AccountBody` فیلد اختیاری `workspace_id` دارد؛
  `worker_env` متغیر `CHATGPT_WORKSPACE` را می‌دهد. یکتایی ایمیل/email_label/auto-login به ازای
  ورک‌اسپیس است (`accounts.workspace_key`: `""` ≡ `personal`) تا دو ورک‌اسپیس یک لاگین بتوانند همان
  ایمیل را داشته باشند؛ نام حساب‌ها همچنان یکتاست.
- **تست‌ها:** `tests/test_workspaces.py` (۹ تست: طبقه‌بندی Plus/Business/Free/قابل‌تجزیه‌نبودن، افزودن
  فقط Business پولی وقتی personal Free است + حذف Free و باقی‌ماندن Business، هر دو پولی، idempotent،
  کلون اعتبارنامه، بدون admission ی auto-login، یکتایی per-workspace، `CHATGPT_WORKSPACE`، فایل
  corrupt، انتخاب target در chooser و اسکن/بازگرداندن کوکی در JS).

### محدودیت‌های صادقانه
- اسکن ورک‌اسپیس‌ها فقط در **auto-login تازه** (وقتی chooser دیده می‌شود) انجام می‌شود؛ سشن ذخیره‌شده
  قدیمی بدون `workspaces.json` تا لاگین بعدی گسترش پیدا نمی‌کند. برای بازتولید اسکن: worker را Stop،
  `gateway/auth/session.json` را بردارید (پشتیبان بگیرید) و Start کنید.
- ورود دستی از `/accounts/<id>/login` اسکن را اجرا نمی‌کند؛ فقط ورک‌اسپیس انتخاب‌شده را باز می‌کند.
- در لحظهٔ ثبت این سند، هر دو ورک‌اسپیس از نظر سشن/پلن سالم‌اند اما **محدودیت مصرف تصویر خود ChatGPT**
  فعال است: پیام «There's not enough usage available on your plan to create images right now…»
  (Business: available after 4:45 PM؛ personal: after 1:02 PM — به وقت مرورگر). Job آزمایشی Business
  (`5ec081eb…`) با fast-fail به `rate_limited` در ۱۶s رسید (بدون retry) و Personal قبلاً پیام مشابه داشت.
  این محدودیت سمت provider است، نه خطای سشن/پلن؛ پس از بازنشانی سهمیه، ارسال به هر دو ورک‌اسپیس باید
  کار کند. تا آن زمان dispatch برای هر حساب طبق cooldown/plan gate رفتار می‌کند.
- نام ورک‌اسپیس personal از title دکمه (مثلاً `HCY`) گرفته می‌شود؛ برچسب کامل‌تر در نام حساب Business
  می‌آید. ورک‌اسپیس‌های غیرpersonal با UUID دقیق انتخاب می‌شوند (نه حدس متنی).

### به‌روزرسانی v0.22.1 — طبقه‌بندی قطعی `tier_limit` و `empty_turn` (رفع `unknown` بی‌مورد)

- **شکاف:** پس از بررسی همهٔ `error_kind`های gateway مشخص شد دو outcome شناخته‌شدهٔ provider
  (`tier_limit` با HTTP 503 و `empty_turn` با HTTP 502) در `CERTAIN_GATEWAY_FAILURE_KINDS` نبودند؛
  بنابراین Job به‌جای `failed` شناخته‌شده با `unknown` تمام می‌شد و نیاز به resolve دستی می‌ساخت
  (در حالی که gateway خودش قبلاً fallback/retry را انجام داده و هیچ تصویری تحویل نشده است).
  - `tier_limit`: gateway پس از تلاش‌های داخلی tierهای جایگزین، سهمیهٔ یک tier (مثلاً Pro) را
    تمام می‌بیند و 503 برمی‌گرداند؛ سرویس سالم است و **نباید** cooldown سراسری حساب را فعال کرد.
  - `empty_turn`: ChatGPT نوبت را فقط با reasoning تمام کرده (بدون پاسخ)؛ gateway یک‌بار در چت
    جدید retry کرده و سپس 502 داده؛ هیچ تصویری ساخته نشده.
- **رفع:** این دو به `CERTAIN_GATEWAY_FAILURE_KINDS` اضافه شدند → Job **`failed` شناخته‌شده** با
  پیام «Nothing was delivered … safe to re-submit»، **بدون auto-retry و بدون cooldown**؛
  fallback پیام برای gatewayهای قدیمی (بدون `error_kind`) هم اضافه شد (`ended the turn without an
  answer` / `pro tier limit`). `rate_limit` (429) همچنان `rate_limited` + cooldown است.
- **تست‌ها:** `tests/test_failure_classification.py` (+۳ تست: parametrize 503 tier_limit و 502
  empty_turn → `failed` بدون cooldown؛ fallback پیام قدیمی؛ 502 ناشناس همچنان `unknown`).
  اجرای این فایل + `test_usage_limit_fastfail`: **۲۱ passed**؛ ruff پاک.
- CI: **CI روی `dd32e8f`: سبز** — هر سه job (`static`، `full-suite` لینوکس **536 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50278582353`، 10:45:04Z).

### به‌روزرسانی v0.22.2 — ساخت اتمیک حساب‌های ورک‌اسپیس (بدون ردیف یتیم)

- **شکاف در `hub/workspaces.py`:** در ساخت حساب sibling برای ورک‌اسپیس پولی، ابتدا ردیف در DB
  insert می‌شد و سپس پوشه/اعتبارنامهٔ auto-login نوشته می‌شد. اگر نوشتن اعتبارنامه (دیسک پر، مجوز،
  خطای DPAPI) شکست می‌خورد، یک ردیف حساب بدون credential باقی می‌ماند که هرگز auto-login نمی‌شود و
  اسکن بعدی هم آن را «موجود» می‌بیند و رد می‌کند؛ بدتر، خطا کل حلقه را قطع می‌کرد و ورک‌اسپیس‌های
  بعدی هم ساخته نمی‌شدند.
- **رفع:** ابتدا پوشهٔ حساب و اعتبارنامهٔ DPAPI نوشته می‌شود، سپس ردیف DB insert می‌شود؛ هر خطا در
  سطح همان ورک‌اسپیس گرفته می‌شود، پوشهٔ نیمه‌ساخته پاک می‌شود (`shutil.rmtree` best-effort) و
  حلقه برای ورک‌اسپیس‌های بعدی ادامه می‌یابد. audit و `start_worker_async` فقط پس از موفقیت ثبت
  ردیف اجرا می‌شوند. هیچ ردیف یتیم/بدون credential باقی نمی‌ماند و retry پس از رفع خطا همان sibling
  را می‌سازد.
- **تست:** `tests/test_workspaces.py` (+۱ تست: خطای `store_auto_login` → بدون ردیف/پوشه، retry موفق
  sibling را می‌سازد). کل این فایل: **۱۰ passed**؛ `hub/workspaces.py` coverage ۷۶٪→۷۷٪.
- CI: **CI روی `4137f09`: سبز** — هر سه job (`static`، `full-suite` لینوکس **537 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50280015281`، 10:53:37Z).

### به‌روزرسانی v0.22.3 — ثبت شواهد زندهٔ بیدارشدن worker idle و پوشش کامل محلی

- **تست زندهٔ idle → wake (2026-12-18 10:57–11:04Z):** هر دو worker با idle reaper متوقف بودند
  (`running_workers=0, idle_workers=2`, `session=unknown`). Job `71bafdf6` در `10:58:04Z` صف شد و
  در `10:58:06Z` (≈۲ ثانیه) به `running` رفت — یعنی **بیدارکردن و dispatch روی worker idle سالم است** —
  اما gateway پس از ۲۴۰s با «no progress signal» تایم‌اوت کرد (`unknown`)؛ لاگ worker نشان می‌دهد
  مرورگر تازه بالا آمده، `[startup] session ready — state=in`، پرامپت ارسال شده و فقط متن پرامپت در
  tail صفحه مانده و تصویری شناسایی نشده است. چون لاگ تصویری نشان نمی‌داد، Job با resolver یک‌بارمصرف
  به `not_delivered` حل شد. Job بعدی `9e622686` روی همان worker گرم در **۴۲٫۳s** `completed` شد
  (۱ تصویر، `thinking high verified=1`).
- **نتیجه:** بیدارشدن idle درست کار می‌کند؛ اما نخستین تولید بلافاصله پس از راه‌اندازی سرد مرورگر
  ممکن است از پنجرهٔ ۲۴۰s تولید فراتر برود (تغییرپذیری provider، نه باگ dispatch). Hub طبق سیاست
  هیچ auto-retry نکرد و `unknown` را برای resolve دستی نگه داشت؛ ارسال مجدد دستی روی worker گرم موفق شد.
  در صورت تکرار، گزینه‌های امن: warm-up/افزودن زمان انتظار یا پذیرش resolve دستی — تغییر کورکورانهٔ
  timeout توصیه نمی‌شود چون سیاست «هیچ auto-retry روی outcome نامعلوم» باید حفظ شود.
- **تست کامل محلی روی درخت تمیز v0.22.2:** `536 passed, 2 skipped` در ۸m۲۳s با coverage **۸۶٫۶۷٪**
  (گیت ۸۳٪)؛ CI لینوکس: `537 passed, 1 skipped`، coverage **۸۶٫۰۹٪**.
- وضعیت زنده (11:12Z): `accounts=2`, `accounts_paid=2`, `accounts_cooldown=1` (Business تا 13:15Z)،
  Personal `online/connected/paid`، Business `stopped` (idle)؛ `completed=360`, `unknown=105`
  (۱۰۴ تاریخی + ۱ resolveشده `not_delivered`)، `unresolved_unknown=0`, `rate_limited=6`؛
  `selftest` ۱۶ PASS/۳ WARN/۰ FAIL؛ `audit` ۱۱ PASS/۱ WARN/۰ FAIL؛ soak تا 11:07Z: ۸۲ چرخه،
  ۸۲ reachable، ۰ unreachable، `effective_hours=6.7` (پوشش ۵۶٫۴۲٪).
- CI روی `24de64e`: **سبز** — `static`، `full-suite` (لینوکس **537 passed, 1 skipped**، coverage **86.14٪**) و `browser` موفق (run `50283687705`، 11:16:21Z).

### به‌روزرسانی v0.22.4 — تأیید زندهٔ مسیر «بازبینی → اصلاح same-chat → بازبینی» Quality Loop

- **روش تست:** برای اینکه مسیر اصلاح در عمل trigger شود، `quality_threshold` موقتاً از ۸ به ۱۰
  بالا برده شد (`PATCH /api/control`) و یک Job با متن فارسی/عدد چالشی (`quality_rounds=1`) ارسال شد؛
  پس از پایان تست، threshold به ۸ برگشت.
- **نتیجهٔ زنده (Job `8a283464`، 11:19:03Z→11:25:10Z، ۳۶۶٫۳s، `completed`):**
  - بازبینی ۱: `overall=7`, `text=7`, `numbers=7`, `verdict=fix`، دو ایراد: جداکنندهٔ هزارگان
    ویرگول لاتین `,` به‌جای `٬` و علامت درصد لاتین `%` به‌جای `٪` (req `2cf865c8`، ۷۷٫۳s).
  - **اصلاح same-chat:** درخواست «Regenerate … Change ONLY the text/number defects» در همان چت
    (`conversation_id=6b2516b2…`) ارسال شد؛ تصویر جدید در **۱۱۶٫۶s** تولید شد (`req b2a666d4`،
    `ready_card` detect ۵۱٫۴s + extract ۱٫۳s).
  - بازبینی ۲: `overall=7`, `text=7`, `numbers=7`, `spelling=10`, `layout=10`, `verdict=fix`، یک
    ایراد باقی‌مانده: «جداکنندهٔ هزارگان اصلاح شده، اما علامت درصد همچنان لاتین `%` است» (req `b41af9a4`، ۶۹٫۷s).
  - `improved()` با `overall` برابر و تعداد ایراد کمتر (۲→۱) اصلاح را پذیرفت →
    `refined=true`, `refine_method=same_chat`, `attempts=1`, `score=7`, `verdict=fix`.
  - تصویر نهایی ذخیره‌شده: PNG **۱٬۰۸۵٬۱۹۹ بایت** (`/api/images/8a283464…` HTTP 200، sha256 `ae5d753c…`)؛
    `thinking_requested/applied=high`, `thinking_verified=1`؛ `error=None`.
  - جمع‌ها: `completed=361`, `unknown=105` (۱۰۴ تاریخی + ۱ resolveشده)، `unresolved_unknown=0`,
    `rate_limited=6`.
- **نکتهٔ رفتاری:** Job با `quality_verdict=fix` همچنان `completed` است (Quality Loop مشورتی است و
  تصویر اصلاح‌شده را نگه می‌دارد؛ هرگز Job را fail نمی‌کند). threshold موقت ۱۰ فقط برای trigger تست بود
  و اکنون به ۸ برگشته است.
- soat تا 11:22Z: ۸۵ چرخه، ۰ unreachable؛ ۳ probe قبلی موفق.
- CI روی `d946719`: **سبز** — `static`، `full-suite` (لینوکس **537 passed, 1 skipped**، coverage **86.09٪**) و `browser` موفق (run `50285544696`، 11:28:54Z).

### به‌روزرسانی v0.22.5 — رفع متن نامرئی Overlay روی پس‌زمینهٔ روشن (رنگ جوهر تطبیقی)

- **باگ واقعی که با تست زنده کشف شد:** Job `4df70721` (پوستر سفید + دو متن فارسی، `text_overlay=true`,
  `quality_rounds=1`) در ۵۸٫۳s `completed` شد و `quality_verdict=skipped` (مسیر skip واقعاً زنده تأیید شد)
  و `overlay_originals` هم نوشته شد؛ اما مقایسهٔ پیکسلیِ تصویر اصلی با تصویر نهایی نشان داد
  **حداکثر اختلاف ۲ از ۲۵۵ و صفر پیکسل تغییر قابل‌مشاهده** → متن‌ها با جوهر ثابت سفید روی پس‌زمینهٔ سفید
  **نامرئی** بودند. یعنی «overlay اجرا شده بود» ولی متنِ تضمین‌شده خوانده نمی‌شد.
- **رفع:** `hub/text_overlay.py::render` رنگ جوهر را برای **هر باند** از میانگین روشنایی (luminance) تصویر
  اصلی در همان کادر انتخاب می‌کند: پس‌زمینهٔ روشن/سفید → جوهر تیره `(17,17,17)`؛ پس‌زمینهٔ تیره → جوهر
  سفید `(255,255,255)`؛ اگر crop خالی بود از میانگین کل تصویر استفاده می‌شود. پوسترهای دو‌بخشی
  (سر تیره + بدنهٔ روشن) هر باند رنگ مناسب خود را می‌گیرند. خروجی همچنان قطعی (deterministic) است.
- **تأیید روی همان تصویر واقعی:** رندر مجدد `original-1.bin` با کد جدید → اختلاف پیکسلی از max **۲**
  به max **۲۳۸** با **۶۳٬۸۳۶** پیکسل تغییر قابل‌مشاهده رسید؛ extrema روشنایی تصویر ترکیبی `(17, 255)`
  شد (متن تیره خوانا). چهار تست جدید در `tests/test_text_overlay_contrast.py` (پس‌زمینهٔ روشن → متن
  تیرهٔ قابل‌مشاهده؛ پس‌زمینهٔ تیره → متن سفید؛ تصمیم per-band برای پوستر دو‌بخشی؛ determinism).
  کل تست‌های مرتبط (overlay/quality/execution/ux): **۷۲ passed**؛ ruff پاک.
- **نکتهٔ صادقانه:** به‌دلیل WIP فعال session دیگر روی `gateway_patches/workspaces/workspace_choose`
  پنل زنده در این دور restart نشد؛ تأیید زنده پس از restart (Job روی پوستر سفید) باقی‌مانده است. اما
  خود رندر روی تصویر واقعی همان Job تست و اثبات شد.
- CI: **CI روی `0d0ae69`: سبز** — هر سه job (`static`، `full-suite` لینوکس **541 passed, 1 skipped** با coverage **86.06٪**، `browser`) موفق (run `50287551524`، 11:40:59Z).

### به‌روزرسانی v0.22.6 — اثبات مسیر کامل Overlay روی تصویر واقعی و رویداد سهمیهٔ provider

- **اثبات مسیر کامل `_apply_text_overlay` روی تصویر خام واقعی Job `4df70721`:** با سرو کردن
  `original-1.bin` (۷۳۴٬۷۱۶ بایت) روی یک HTTP محلی و فراخوانی مستقیم
  `execution._apply_text_overlay` با همان دو متن فارسی: `errors=[]`؛ `url` حذف و `b64_json`
  جایگزین شد؛ نسخهٔ audit در `overlay_originals/<job>/original-1.bin` نوشته شد؛ خروجی PNG
  **۳۵۶٬۴۸۹ بایت**؛ اختلاف پیکسلی با تصویر خام max **۲۳۸** و **۶۳٬۸۳۶** پیکسل با تغییر
  قابل‌مشاهده؛ extrema روشنایی خروجی `(17, 255)` → متن تیره روی پوستر روشن خواناست.
  یعنی مسیر Hub (دانلود → رندر → کپی audit → b64) با کد جدید درست کار می‌کند؛ فقط تأیید Job زندهٔ
  جدید پس از restart به‌خاطر سهمیهٔ provider عقب افتاد.
- **رویداد سهمیهٔ provider (12:00Z):** تلاش برای Job زندهٔ Overlay روی «Thomas Plus» (`2b0f239f`)
  در **۲۲٫۴ ثانیه** با `rate_limited` تمام شد؛ پاسخ ChatGPT: «There's not enough usage available
  on your plan to create images right now, but more will be available after 4:45 PM»؛ gateway
  cooldown را **۷۵ دقیقه** تا `13:15:00Z` پارس کرد (۴:۴۵ بعدازظهر به وقت محلی Tehran = 13:15Z) و
  Hub حساب را تا همان زمان cooldown کرد. اکنون هر دو اکانت (Personal و Business) تا `13:15Z` در
  cooldown هستند (`accounts_cooldown=2`)؛ `rate_limited` ۶→۷؛ `unknown` روی ۱۰۵ ثابت ماند (هیچ
  `unknown` جدیدی ساخته نشد). این رفتار مطلوب است: fast-fail + cooldown + بدون auto-retry.
- **وضعیت زنده (12:00Z):** پنل `0.23.0` (WIP commit‌نشدهٔ session دیگر بارگذاری شده)، هر دو اکانت
  `online/connected/paid`، `accounts_cooldown=2`، `unresolved_unknown=0`، `completed=362`؛
  `selftest`: ۱۶ PASS/۳ WARN/۰ FAIL (cooldownها + runtime)؛ `audit`: ۱۱/۱/۰.
  soak تا 11:58Z: **۹۲ چرخه، ۹۲ reachable، ۰ unreachable**، ۵ `login_issue` گذرا (restart پنل)،
  `effective_hours=7.54` (پوشش ۵۹٫۳٪).
- **باقی‌مانده:** Job زندهٔ Overlay سفید پس از `13:15Z` (وقتی سهمیهٔ provider باز شود) اجرا و پیکسل‌های
  متن تیره تأیید شود؛ WIP session دیگر باید commit/تثبیت شود؛ soak ۲۴h تا `23:15:40Z`.

### به‌روزرسانی v0.22.7 — خوانایی Overlay روی تصاویر شلوغ/سوژه‌ی تیره (نمونه‌گیری از مستطیل متن + حاشیه)

- **بهبود روی v0.22.5:** انتخاب جوهر قبلاً فقط از میانگین روشنایی *کل کادر باند* بود؛ اگر در
  پس‌زمینهٔ روشن یک سوژهٔ تیره وسط متن قرار می‌گرفت، جوهر تیره روی آن سوژه نامرئی می‌شد، و روی
  تصاویر شلوغ/راه‌راه لبه‌های متن گم می‌شد.
- **رفع:** `_text_ink(image, rect)` اکنون:
  - روشنایی و انحراف معیار را از **مستطیل دقیق خودِ متن** (جای واقعی glyphها) می‌خواند؛ آستانهٔ
    انتخاب جوهر ۱۳۶ (`(17+255)/2`): تیره روی روشن، سفید روی تیره.
  - اگر انحراف معیار روشنایی مستطیل ≥ ۳۵ (پس‌زمینهٔ شلوغ/الگو) باشد، متن با حاشیهٔ ۲ پیکسلی در رنگ
    مخالف (`stroke_width=2, stroke_fill=opposite`) کشیده می‌شود تا لبه‌ها روی جزئیات گم نشوند؛
    باندهای تخت بدون حاشیه می‌مانند.
  - خروجی همچنان deterministic است؛ خطا در آماره هرگز overlay را fail نمی‌کند (fallback امن).
- **تست‌ها:** `tests/test_text_overlay_busy.py` (۳ تست: سوژهٔ تیره در وسط پوستر روشن → متن خوانا در
  همان ناحیه و بدون رنگ‌آمیزی بیرون آن؛ پس‌زمینهٔ راه‌راه → حاشیه و تغییر قابل‌مشاهده + determinism؛
  قرارداد `_text_ink`: تخت‌روشن/تخت‌تیره بدون حاشیه، شلوغ با حاشیهٔ ۲px). کل تست‌های overlay/quality:
  **۴۳ passed** (و overlay+execution+ux: ۷۵ passed در دور قبل+۳ جدید)؛ ruff/mypy پاک.
- **تأیید روی تصویر واقعی Job `4df70721`:** مسیر کامل `_apply_text_overlay` روی `original-1.bin`
  واقعی: `errors=[]`؛ PNG ۳۵۷٬۴۸۳ بایت؛ diff با خام max **۲۳۸** و **۶۳٬۸۲۵** پیکسل تغییر
  قابل‌مشاهده؛ extrema `(17,255)` → متن تیره روی پوستر سفید خوانا.
- **باقی‌مانده:** هر دو اکانت تا `13:15Z` در cooldown provider هستند؛ Job زندهٔ Overlay سفید پس از
  `13:15Z` اجرا و پیکسل‌های آن تأیید می‌شود. WIP session دیگر (session snapshot ورک‌اسپیس‌ها) هنوز
  commit‌نشده است و به آن دست نزدم.
- CI: **CI روی `62b4e17`: سبز** — هر سه job (`static`، `full-suite` لینوکس **544 passed, 1 skipped** با coverage **86.05٪**، `browser`) موفق (run `50293565465`، 12:19:35Z).
## v0.23.0 — یک لاگین، سشن جدا برای هر ورک‌اسپیس پولی (Business + Personal)

**درخواست کاربر (2026-12-18):** «لاگین و ساخت سشن را بهینه کن؛ یک‌بار لاگین کند، یک‌بار به Business و
یک‌بار به Personal سوییچ کند و حتماً غیر Free باشد.» پیش از این، هر sibling یک لاگین کامل جدا
(chooser + TOTP) انجام می‌داد.

### پیاده‌سازی
- **`hub/patches/workspace_choose.js` (`ninja:workspace-scan` + `ninja:workspace-session-snapshot-v2`):**
  - یک صفحهٔ موقت بین ورک‌اسپیس‌ها **بازاستفاده** می‌شود و به‌جای sleep ثابت ۴٫۵ ثانیه‌ای، تا دیده‌شدن
    متن `Plan …` (پلن Settings) به‌صورت polling تا ۱۵s صبر می‌شود (میانگین اسکن زنده ~۱۰–۱۸s برای دو
    ورک‌اسپیس).
  - برای سوییچ به هر ورک‌اسپیس، **UUID دقیق دکمهٔ chooser** ست می‌شود (`_account=<UUID>`) — نه alias
    `personal`؛ در تست زنده دیده شد که ست‌کردن `_account=personal` هنگام سوییچ از Business باعث شد
    Settings برای Personal هم Business نشان دهد و پلن حساب منبع اشتباه (`business`) ذخیره شود. با UUID
    واقعی، Personal دوباره `Plus` خوانده شد (`7dc061e0-…`).
  - فقط اگر پلن Settings همان لحظه یکی از `PAID_PLANS` باشد (Enterprise/Business/Team/Pro/Plus)،
    `context.storageState({path})` در `gateway/auth/workspaces/<key>.json` ذخیره می‌شود (key: `personal`
    یا UUID؛ chmod ۰۶۰۰). برای Free/unknown هیچ snapshot ذخیره نمی‌شود و snapshotهای قبلی همان
    workspace حذف می‌شوند؛ در پایان هر فایل snapshot خارج از مجموعهٔ پولی همین اسکن هم prune می‌شود.
  - در پایان، کوکی `_account` ورک‌اسپیس انتخاب‌شده بازگردانده و سپس `saveSession()` سشن منبع را
    ذخیره می‌کند. خروجی snapshot فقط شامل cookieهای معتبر همان ورک‌اسپیس است؛ هیچ محتوایی log نمی‌شود.
- **`hub/workspaces.py`:**
  - `_read_paid_snapshot` فقط snapshot یک ورک‌اسپیس `paid` را می‌پذیرد و کوکی `_account` آن را بررسی
    می‌کند: Personal با UUID chooser یا alias `personal`، Business با UUID دقیق. snapshot ناسازگار/
    خراب/Free هرگز استفاده نمی‌شود.
  - `_prune_session_snapshots` هر snapshot مربوط به Free/unknown/قدیمی را از منبع حذف می‌کند.
  - هنگام ساخت حساب sibling جدید، snapshot پیش از insert ردیف در `gateway/auth/session.json` نصب
    می‌شود؛ worker sibling با همان سشن ذخیره‌شده بالا می‌آید و **هیچ auto-login دومی** اجرا نمی‌کند.
  - یک sibling قدیمی و متوقف که `session.json` ندارد هم از snapshot همین لاگین ترمیم می‌شود؛ اگر
    worker در حال اجرا باشد، سشن آن هرگز بازنویسی نمی‌شود. نبود/خرابی snapshot همان fallback
    auto-login هدفمند قبلی را دارد.
  - `audit account.workspace_added` فقط `session_snapshot: true/false` را اضافه می‌کند (بدون secret).
- **پچ upgrade-aware:** مارکر `ninja:workspace-session-snapshot-v2` اجباری شد؛ `_patch_workspace_choose`
  همهٔ بلوک‌های قدیمی chooser/scan (شامل scan تکراریِ ناشی از ارتقای قدیمی) را حذف وasset جاری را
  یک‌بار درج می‌کند؛ idempotent است. workerهای موجود با همان Start بعدی upgrade می‌شوند.

### تأیید زنده (2026-12-18)
- هر دو worker متوقف و `session.json` هر دو حذف شد؛ auto-login اکانت Business هم دست‌نخورده ماند تا
  fallback آن تست شود. سپس فقط **منبع Personal** Start شد:
  - یک بار `[auto-login] Starting headless login...` (count=1)، TOTP و انتخاب Personal در chooser.
  - اسکن: Business → `Plan … Business` و Personal (UUID `7dc061e0-…`) → `Plan … Plus`؛ هر دو
    `[paid session saved]`؛ `Workspace scan complete in 18407 ms; paid workspace sessions: 2`.
  - snapshotها: `workspaces/ae73f19f-….json` (`_account=ae73f19f-…`) و `workspaces/personal.json`
    (`_account=7dc061e0-…`)؛ سشن منبع `_account=personal`.
  - منبع در `+72.6s` `connected` شد؛ snapshot در `+82.5s` در پوشهٔ sibling Business نصب شد؛ سپس با
    Start دستی Business، worker آن **بدون هیچ auto-login** در `+17.4s` `connected` شد
    (`[startup] session ready — state=in`؛ `business new log auto-login starts: 0`). مجموع از شروع
    منبع تا اتصال هر دو `110.0s` (قبلاً sibling یک لاگین کامل جدا در ~۸۸s اضافه داشت).
  - وضعیت نهایی: `accounts=2`, `accounts_paid=2`, `accounts_plan_stale=0`, `running_workers=2`؛
    Personal `plus/paid` و Business `business/paid`؛ هر دو `online + connected`, identity `verified`.
- **تست‌ها:** `tests/test_workspaces.py` حالا ۱۲ تست دارد (از جمله snapshot فقط برای paid، prune
  snapshotهای Free/stale، رد snapshot با کوکی اشتباه، ترمیم sibling متوقف بدون session، عدم
  بازنویسی session worker در حال اجرا، پذیرش UUID/alias برای Personal، و upgrade حذف scan تکراری)؛
  JS scan test یک `pages==1` و صرفاً دو snapshot پولی را assert می‌کند. کل suite محلی
  **545 passed, 2 skipped**، coverage `86.84%`؛ CI لینوکس پس از push.

### محدودیت‌ها
- snapshot فقط در auto-login تازه (زمان اسکن) ساخته/به‌روزرسانی می‌شود؛ سشن ذخیره‌شدهٔ قدیمی تا لاگین
  بعدی گسترش نمی‌یابد. اگر سشن یک sibling منقضی شود، همان sibling یک auto-login هدفمند کامل می‌زند
  (سشن sibling دیگر دست‌نخورده می‌ماند). ورود دستی `/accounts/<id>/login` اسکن نمی‌کند.
- در لحظهٔ ثبت، provider quota/cooldown هر دو حساب را تا `13:15Z` روی `accounts_cooldown=2` نگه داشته
  است (`selftest` هشدار cooldown می‌دهد)؛ این موضوع مستقل از سشن/لاگین است.

### به‌روزرسانی v0.23.1 — تأیید زندهٔ Overlay تطبیقی و نخستین تولید موفق روی ورک‌اسپیس Business

- **تأیید زندهٔ Overlay پس از انقضای cooldown (13:15Z):** Job `75480a1b` با `text_overlay=true` و
  `quality_rounds=1` روی «Thomas Plus» در **۵۵٫۴s** `completed` شد:
  - `quality_verdict=skipped` (مسیر Overlay+Quality طبق طراحی؛ `quality_meta` صریح)؛
    `thinking_requested/applied=high`, `thinking_verified=1`؛ `error=None`؛ تصویر PNG **۴۷۷٬۹۲۹ بایت**.
  - مقایسهٔ خام/نهایی: `original-1.bin` **۸۷۵٬۳۸۳ بایت** → نهایی ۴۷۷٬۹۲۹؛ **diff_max=۲۳۷**،
    **۶۳٬۸۳۶ پیکسل** با تغییر قابل‌مشاهده؛ extrema روشنایی `(0, 255)`.
  - مدل این‌بار به‌جای «پوستر سفید» یک پوستر **تیره** ساخت؛ کد تطبیقی درست جوهر **سفید** را انتخاب کرد
    و متن فارسی «خبر فوری ۱۵» و «۰۲۱-۱۲۳۴۵۶۷۸» روی تصویر خوانا و شارپ است (بررسی تصویری انجام شد).
    یعنی انتخاب خودکار جوهر بر اساس روشنایی/کنتراست روی خروجی واقعی تأیید شد؛ حالت پوستر سفید با
    جوهر تیره همچنان روی `original-1.bin` واقعی Job `4df70721` (diff ۲۳۸ / ۶۳٬۸۲۵ پیکسل) اثبات شده است.
- **نخستین تولید موفق روی ورک‌اسپیس Business:** Job `febc3757` روی حساب
  «Thomas Plus · Không gian làm việc của GDC» (workspace `ae73f19f-…`, Business/paid) که worker آن
  idle بود، در **۴۸٫۳s** `completed` شد: ۱ تصویر PNG **۶۰۹٬۵۹۸ بایت** (`/api/images/febc3757…` HTTP 200)،
  `thinking_requested/applied=high`, `thinking_verified=1`, `error=None`.
  - لاگ worker Business نشان می‌دهد بیدارشدن از idle **بدون auto-login کامل** انجام شد:
    `[startup] session ready — state=in` + `GET /login/plan`/`/login/settings` و سپس
    `Image generation detected` (`ready_card` detect ۱۴٫۶s + extract ۲٫۳s). یعنی سشن snapshot
    ساخته‌شده در لاگین واحد v0.23.0 روی sibling متوقف به‌درستی نصب و استفاده شده و حساب Business
    عملاً تصویر تولید کرد.
- **وضعیت زنده (13:20Z):** `accounts=2`, `accounts_paid=2`, `accounts_cooldown=0` (cooldownها منقضی)،
  هر دو اکانت `online/connected/paid`؛ `completed=364`, `unknown=105` (تاریخی/resolveشده)،
  `rate_limited=7`, `unresolved_unknown=0`.
- **تست کامل محلی روی درخت تمیز v0.23.0:** `545 passed, 2 skipped` در **۱۰m۵۸s** با coverage
  **۸۶٫۸۶٪** (CI لینوکس: `546 passed, 1 skipped`, coverage `86.05%`)؛ `watch.py --once` روی حالت
  cooldown هر دو اکانت، هشدار `provider_cooldown` («All 2 paid account(s) are in provider
  cooldown…») را همان‌طور که طراحی شده تولید کرد (تأیید زندهٔ v0.21.7).
- CI: **CI روی `2487d3f`: سبز** — هر سه job (`static`، `full-suite` لینوکس **546 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50303587770`، 13:21:21Z).

### به‌روزرسانی v0.23.2 — تأیید زندهٔ نهایی Overlay روی پوستر سفید (جوهر تیره) + جمع‌بندی شواهد P3

- **Job زندهٔ `7a927daf`** (`text_overlay=true`, پرامپت «پس‌زمینهٔ سفید خالص #FFFFFF … متن فارسی خبر فوری ۱۵
  و شماره ۰۲۱-۱۲۳۴۵۶۷۸») در **۴۷٫۸ ثانیه** `completed` شد:
  - تصویر خام (`original-1.bin`) **۵۳۰٬۳۳۸ بایت** با میانگین روشنایی **۲۵۳٫۹** و **۱۰۰٪ پیکسل‌های روشن**
    (>۲۰۰) → پس‌زمینه واقعاً سفید خالص؛ تصویر نهایی PNG **۲۵۱٬۲۲۱ بایت**.
  - **diff_max=۲۳۸** و **۶۳٬۸۳۶ پیکسل** تغییر قابل‌مشاهده؛ extrema نهایی `(17, 255)`؛ ۳٫۸٪ پیکسل‌های
    تیره (<۸۰) و ۹۵٫۹٪ روشن (>۲۴۰). بازبینی تصویری: متن فارسی درشت مشکی «خبر فوری ۱۵» و
    «۰۲۱-۱۲۳۴۵۶۷۸» روی سفید، خوانا و شارپ است.
  - `thinking_requested/applied=high`, `thinking_verified=1`, `error=None`, `image_count=1`.
  - این **اولین Job زنده‌ای است که مسیر جوهر تیره روی پس‌زمینهٔ سفید را در تولید واقعی trigger کرد**
    (قبلاً Job `75480a1b` پوستر تیره ساخت و مسیر جوهر سفید را تأیید کرد).
- **جمع‌بندی P3 (تأیید زندهٔ هر دو مسیر Overlay + Quality Loop):**
  | مسیر | شاهد زنده |
  |---|---|
  | Overlay روی پس‌زمینهٔ تیره → جوهر سفید | `75480a1b` (۴۷۷٬۹۲۹ بایت، diff ۲۳۷، متن سفید خوانا) |
  | Overlay روی پس‌زمینهٔ سفید → جوهر تیره | `7a927daf` (۲۵۱٬۲۲۱ بایت، raw ۲۵۳٫۹ luminance، diff ۲۳۸، ۳٫۸٪ پیکسل تیره) |
  | Overlay روی تصویر انتزاعی چند‌بخشی/شلوغ | تست‌های `test_text_overlay_contrast.py` + `test_text_overlay_busy.py` (۴+۳ تست) |
  | Quality Loop pass (۱۰/۱۰) | `a74f5947`, `a3c3a0c1` |
  | Quality Loop fix → اصلاح same-chat → بازبینی | `8a283464` (attempts=1، refined=true، same_chat) |
  | Overlay + Quality → skip صریح | `4df70721`, `75480a1b` (`quality_verdict=skipped`) |
- **وضعیت زنده (13:28Z):** `completed=365`, `unknown=105` (تاریخی/resolveشده)، `rate_limited=7`,
  `accounts_cooldown=0`, هر دو اکانت `online/connected/paid`, `unresolved_unknown=0`.
- CI: **CI روی `9c79f40`: سبز** — هر سه job (`static`، `full-suite` لینوکس **546 passed, 1 skipped** با coverage **86.05٪**، `browser`) موفق (run `50305198714`، 13:30:59Z).

### به‌روزرسانی v0.23.3 — جلوگیری از خواب میزبان در soak طولانی (`scripts/keep_awake.py`)

- **مشکل واقعی soak ۲۴h:** میزبان ویندوزی روی AC با timeout یک‌ساعتهٔ idle می‌خوابد و پروسهٔ busy
  soak/worker آن را «فعالیت کاربر» حساب نمی‌کند؛ در همین soak ۲۴h یک gap **۳۱۰ دقیقه‌ای** (00:21Z→05:31Z)
  ثبت شد و پوشش مؤثر را پایین آورد. `powercfg /requests` هم بدون دسترسی admin قابل بررسی نیست.
- **ابزار جدید `scripts/keep_awake.py`:**
  - بدون نیاز به admin، `SetThreadExecutionState(ES_SYSTEM_REQUIRED|ES_CONTINUOUS)` (flags
    `0x80000001`) را برای `--hours` نگه می‌دارد و در خروج عادی یا Ctrl+C فقط `ES_CONTINUOUS` را
    برمی‌گرداند (هیچ تنظیم power scheme را تغییر نمی‌دهد؛ AWAYMODE درخواست نمی‌شود).
  - `--tick` برای heartbeat در `--log` (هر ۶۰ ثانیه یک خط `awake remaining_min=…`) و `--dry-run`
    برای نمایش flags بدون خوابیدن.
  - روی لینوکس/مک فقط راهنمای جایگزین چاپ می‌کند (`systemd-inhibit --what=sleep:idle -- …` /
    `caffeinate -i`) و هیچ‌وقت نمی‌خوابد. `soak.py --analyze` همچنان تنها منبع حقیقت برای gap/effective
    coverage است.
- **استفاده در این soak:** پس از 13:37Z پروسهٔ `keep_awake` با `--hours 10.5 --tick 60
  --log data/soak/keep_awake.log` راه‌اندازی شد (PID 7316) تا تا ~00:08Z (بعد از پایان soak در
  `23:15:40Z`) میزبان بیدار بماند. هر زمان می‌توان با بستن پروسه یا `taskkill /PID 7316 /F` متوقفش کرد.
- **تست‌ها:** `tests/test_keep_awake.py` (۶ تست: flags صحیح و بدون AWAYMODE؛ نگه‌داشتن/آزادکردن درخواست
  + heartbeat log؛ پاک‌کردن درخواست هنگام KeyboardInterrupt؛ چاپ راهنمای غیرویندوز بدون sleep؛ dry-run؛
  رد hours غیرمثبت). اجرا: **۶ passed**؛ ruff پاک. (یک باگ در حین تست پیدا و رفع شد: `run()` به‌جای
  `sleep` تزریقی از `time.sleep` سراسری استفاده می‌کرد و تست را ۳۰ دقیقه معطل کرد.)
- **وضعیت فعلی:** `C:` فقط ~۲٫۷GB آزاد و `D:` ~۲۸٫۵GB؛ `RAM` آزاد ~۱GB؛ هر دو اکانت online/connected
  و `accounts_cooldown=0`؛ soak تا 13:34Z: ۱۱۰ چرخه، ۰ unreachable، `effective_hours=9.05`
  (پوشش ۶۳٫۶٪). CI: **CI روی `cb88866`: سبز** — هر سه job (`static`، `full-suite` لینوکس **552 passed, 1 skipped** با coverage **86.14٪**، `browser`) موفق (run `50306987022`، 13:41:41Z).

### به‌روزرسانی v0.23.4 — هشدار doctor برای فضای کم درایو سیستم (`C:`)

- **شکاف واقعی (13:45Z):** درایو `C:` فقط ~۲٫۵GB آزاد داشت در حالی که `D:` (دیتا) ~۲۹GB آزاد بود و
  `doctor` هیچ هشداری برای `C:` نمی‌داد؛ حادثهٔ ۲۰۲۶-۱۲-۱۷ (از دست رفتن vendor/outage) با پر شدن `C:`
  شروع شده بود و pip/npm/Chrome temp/vendor همچنان از درایو سیستم استفاده می‌کنند.
- **رفع:** `scripts/doctor.py`:
  - `system_drive_warning(free_mb, warn_mb=4096)` (تابع خالص؛ < ۴۰۹۶MB → پیام، ≥ ۴۰۹۶ → None).
  - `check_system_drive()` فضای آزاد درایو سیستم (`%SystemDrive%` روی ویندوز، `/` جای دیگر) را
    می‌خواند و در صورت کمبود **WARN** می‌دهد (هرگز FAIL؛ چون دیتای Hub ممکن است روی درایو دیگری باشد و
    گیت `min_free_disk_mb` پنل همان را پوشش می‌دهد). خطا در خواندن درایو هم WARN است.
  - در `main()` بعد از `check_ports()` ثبت شد. اگر `SystemDrive` خالی باشد روی `/` fallback می‌کند.
- **تأیید زنده:** `python scripts/doctor.py` روی همین میزبان اکنون
  `[WARN] system drive: C:\ 2533 MB free … (< 4096 MB)` را نشان می‌دهد: **۲۵ pass / ۲ warn / ۰ fail**
  (warnها: RAM budget و system drive).
- **تست‌ها:** `tests/test_doctor_system_drive.py` (۴ تست: آستانه‌ها/ورودی بد → None؛ WARN و OK در
  `check_system_drive` با monkeypatch `disk_usage`؛ درایو ناخوانا → WARN؛ ثبت‌شدن چک در `main()`).
  ۴ passed؛ ruff پاک. کل suite تمیز v0.23.3: ۵۵۱ passed/۲ skipped/coverage ۸۶٫۷۵٪ (۹m۴۹s).
- CI: **CI روی `5b62b2c`: سبز** — هر سه job (`static`، `full-suite` لینوکس **556 passed, 1 skipped** با coverage **86.12٪**، `browser`) موفق (run `50310107334`، 13:59:58Z).

### به‌روزرسانی v0.23.5 — هشدار `watch.py` برای فضای کم درایو سیستم (opt-in)

- **تکمیل هشدار v0.23.4:** doctor فقط دستی اجرا می‌شود؛ برای پایش خودکار (timer/webhook) اکنون
  `scripts/watch.py` هم می‌تواند فضای درایو سیستم محلی (C: روی ویندوز، `/` جای دیگر) را ببیند:
  - پرچم جدید `--system-drive-min-mb` (پیش‌فرض `0` = خاموش). با مقدار مثبت مثلاً `4096`، اگر فضای
    آزاد درایو سیستم کمتر از آن باشد هشدار `system_drive_low` با متن «<label> has only N MB free
    (< M MB); pip/npm/Chrome temp files can fail when it fills. The Hub's data volume may still be
    fine.» تولید می‌شود.
  - چون `watch.py` روی میزبان Hub اجرا می‌شود، فضای درایو را مستقیم از `shutil.disk_usage` می‌خواند
    (تابع‌های `system_drive_free_mb()` / `system_drive_label()`، فقط‌خواندنی و بدون خطا)؛ در نتیجه
    سالم بودن `disk_free_mb` پنل (حجم دیتا) مانع دیده‌شدن پرشدن `C:` نمی‌شود. با `--once`/webhook در
    timer هم کار می‌کند؛ اگر `health` None باشد همچنان فقط `unreachable` گزارش می‌شود.
- **تست‌ها:** `tests/test_wave4_ops.py` (+۲ تست: opt-in gate/threshold/unknown/unreachable و helper
  دیسک). کل `watch`: ۵ تست watchی pass؛ ruff پاک.
- **تأیید زنده:** `watch.py --once --system-drive-min-mb 4096` با `C:` حدود ۵٫۹GB آزاد اجرا شد و آلارم
  درایو نداد (فقط `effort_downgrade` تاریخی ۵ Job)؛ شبیه‌سازی `evaluate` با C: 2500MB → `system_drive_low`
  و با 5943MB → هیچ؛ helper روی میزبان `C:\` و ۵۶۱۷MB برگرداند.
- **وضعیت:** `C:` از ۲٫۵GB به ~۶GB رسیده (آزادسازی/پاک‌سازی سیستم)؛ doctor حالا `[PASS] system drive:
  C:\ 5943 MB free` می‌دهد (۲۵ pass/۱ warn RAM) و فقط playbook `keep_awake`/`soak` فعال‌اند.
  keep_awake (PID 7316) تا ~00:08Z و soak (PID 48588) تا `23:15:40Z` زنده‌اند.
- CI: `__CI_LINE__`

## مجموعهٔ رفرنس‌دار برای Gemini و Qwen

در Studio و بخش Web providers یک تصویر PNG، JPEG یا WebP اختیاری، متن یک تصویر، تعداد ۱ تا ۱۰ و نسبت تصویر را انتخاب کنید. نسبت‌های پشتیبانی‌شده 1:1، 4:5، 5:4، 4:3، 3:4، 3:2، 2:3، 16:9 و 9:16 هستند. درخواست تعداد را داخل متن تکرار نکنید. هاب به هر خروجی یک شناسه و یک حرف متفاوت نسبت می‌دهد. هر بار یک تصویر می‌خواهد. رعایت نسبت و تفاوت بصری به سرویس بستگی دارد. هاب فایل را نمی‌بُرد و تغییر اندازه نمی‌دهد. ضلع کوتاه حداقل ۵۱۲ پیکسل و خطای نسبت حداکثر ۳٫۵ درصد است. سقف بارگذاری هاب و محدودیت مرورگر نیز اعمال می‌شوند.

مسیر POST /v1/provider-tasks عدد صحیح n را با پیش‌فرض ۱ می‌پذیرد. خروجی task_ids به ترتیب ساخت است. در مجموعه، batch_id شناسهٔ اولین کار است. فیلد status متعلق به همان عضو است. وضعیت و تصویر هر شناسه را جداگانه بخوانید. هر تصویر تأیید مستقل لازم دارد. کل گروه در یک تراکنش جا می‌گیرد یا رد می‌شود. کلید تکراری با پارامتر یکسان همان فهرست را برمی‌گرداند. مجموع اعضای waiting و review حداکثر ۸۰ است. تغییر تعداد با همان کلید خطای ۴۰۹ دارد. مرجع مشترک تا بازنشستگی آخرین عضو حفظ می‌شود.

برای کار مجاز، یک بار در برنامهٔ مدیر گروه را انتخاب کنید. برنامهٔ مدیر باید تا پایان باز بماند. اعضای waiting را یکی‌یکی روی سرور اجرا می‌کند. خروجی‌های دریافت‌شده منتظر اعضای دیگر نمی‌مانند. پس از خطای مبهم، مجموعه متوقف می‌شود. برای ادامه همان گروه را انتخاب کنید. اگر درخواست قبلاً ارسال شده و فایل ثبت نشده است، بررسی دستی لازم است. در حالت تحویل دستی از Gemini-VPS.cmd یا Qwen-VPS.cmd هر بار یک عضو را انتخاب کنید. این درگاه‌ها خودکار وارد صف انتشار نمی‌شوند. تست بدون حساب فقط رفتار هاب و شبیه‌ساز مرورگر را می‌سنجد.

## درگاه اختیاری Qwen در سرور لینوکس

کد انتخاب حالت تصویر، تشخیص چالش و دانلود با حفظ مجوز MIT از [Qwen Chat Gateway](https://github.com/yuga-hashimoto/qwen-chat-gateway/tree/bb47eedfe97cb4590077c9ed02df00d592e782b2) اقتباس شده است. این بازبینی فایل لازم src/artifacts/artifactStore را در گیت ندارد. برای ذخیره از desk_inbox و مخزن هاب استفاده می‌کنیم. سرور HTTP، MCP، مدیریت حساب و پوشهٔ scratch پروژهٔ بالادستی نصب نمی‌شوند.

[شرایط استفاده Qwen](https://qwen.ai/termsservice) تعامل و دانلود خودکار را منع می‌کند. مسیر خودکار فقط برای محیط دارای مجوز ارائه‌دهنده است. پیش‌فرض هاب تحویل دستی است. هیچ زمان‌بند یا جایگزینی خودکاری به صف ChatGPT، NPN یا DentRaya اضافه نشده است.

- نصب نیازمند همان سرویس هاب روی VPS، پروفایل اختصاصی Qwen، Chrome، Xvfb، flock، Node 22 در /usr/local/bin و playwright-core نصب‌شده با gateway هاب است. برای ورود تعاملی از Qwen-VPS.cmd استفاده شود. کد ورود و رمز فقط داخل مرورگر ارائه‌دهنده وارد شود.
- مدیر در ویندوز با scripts/Qwen-Gateway.cmd یک مجموعه از فهرست منتظر را انتخاب می‌کند. فرمان سرور از ریشهٔ نصب .venv/bin/python -B -m scripts.qwen_gateway --task UUID است. --probe فقط آمادگی صفحه را بررسی می‌کند. هرگز شناسهٔ دیگری برای درخواست نامعلوم نسازید.
- همان واحد systemd و قفل پروفایل دسکتاپ اجازهٔ یک اجرا را می‌دهند. مرورگر با کاربر مجزا، نمایشگر مجزا، سقف ۱۰۵۰ مگابایت و sandbox اجرا می‌شود. هیچ پورت عمومی یا کلید API ارائه‌دهنده لازم نیست. هر عضو می‌تواند یک رفرنس داشته باشد. چند خروجی غیرمنتظره در یک نوبت نیاز به بررسی دستی دارد.
- پیش از اولین کلیک، فایل claim به‌صورت انحصاری در StateDirectory/gateway ثبت و روی دیسک همگام می‌شود. اگر فایل کامل با هش ثبت شده موجود باشد، اجرای همان شناسه فقط همان فایل را برمی‌گرداند. پس از خطای مبهم، وضعیت unknown در ابزار مدیر یعنی بررسی دستی لازم است. وضعیت waiting در پنل به تنهایی دلیل ارسال‌نشدن نیست. فایل بازیابی و رسید قفل روی دیسک می‌مانند. مصرف فضا باید پایش شود. فایل claim را پاک نکنید.
- نتیجه پس از تطبیق شناسه، اندازه، نسبت و SHA-256 به review می‌رود. انتشار خودکار انجام نمی‌شود. آزمون ایزولهٔ لینوکس با NIH_QWEN_FIXTURE=1 و node --test tests/qwen.test.mjs زیر xvfb-run، مرورگر بدون پروفایل حساب و با صفحهٔ محلی شبیه‌سازی‌شده را اجرا می‌کند.

## اتصال اختیاری Gemini وب

آداپتور scripts/gemini/browser.mjs اقتباس از [GeminiProvider در browser-llm-api](https://github.com/StaticB1/browser-llm-api/blob/7923314bfadd8fac8aea751cf538af33eaa2a548/browser_llm/providers/gemini.py) با مجوز MIT در scripts/gemini/LICENSE.txt است. فقط منطق مرورگر اقتباس شده است. این مسیر به API یا کلید گوگل وابسته نیست و وب‌سرور جدیدی راه نمی‌اندازد.

این درگاه آزمایشی به انتخاب صریح مدیر محدود است. [شرایط گوگل](https://policies.google.com/terms?hl=en) و [قواعد دسترسی](https://gemini.google.com/robots.txt) باید رعایت شوند. از اجرای خودکار در مسیری که مجاز نیست خودداری کنید. مسیر دستی Gemini-VPS.cmd فعال می‌ماند. این تغییر اتصال خودکار به NPN و DentRaya ایجاد نمی‌کند.

- روی ویندوز، در صورت مجاز بودن استفاده، scripts/Gemini-VPS.cmd برای ورود تعاملی روی VPS و scripts/Gemini-Gateway.cmd برای انتخاب یک درخواست است. برنامهٔ مدیر از همان SSH و پیش‌نیازهای نصب Qwen استفاده می‌کند. در سرور، از پوشهٔ نصب دستور .venv/bin/python -B -m scripts.qwen_gateway --provider gemini --task UUID فقط همان درخواست را می‌خواند. شناسه باید در فهرست waiting ارائه‌دهندهٔ Gemini باشد. فرمان --probe مرورگر حساب را باز می‌کند و جزو تست آفلاین نیست.
- نام کاربر سیستم، قفل، پوشهٔ مرورگر و فایل‌های بازیابی Gemini زیر nih-desk-gemini از Qwen جداست. فقط یک دسکتاپ در لحظه اجرا می‌شود. هر مجموعه شامل یک تا ده درخواست مستقل با یک رفرنس اختیاری است. عبارت انگلیسی تعیین تعداد و نسبت پیش از متن درخواست قرار می‌گیرد. تا رسیدن به review، فایل باید از محدودیت‌های حجم، ابعاد و هش هاب بگذرد.
- ابزار فقط تصویر بارگذاری‌شده در پاسخ همان نوبت را به‌صورت blob هم‌مبدأ دریافت می‌کند. برابری آن با نسخهٔ Download full size گوگل بررسی نشده است. در صورت تغییر رابط، پاسخ چندگانه یا نشانی دیگر، از ارسال دوباره خودداری کنید. اگر نتیجه unknown شد همان شناسه را بررسی کنید. در صورت وجود فایل اصلی ثبت‌شده، اجرای همان شناسه آن را بدون کلیک روی ارسال بازیابی می‌کند. اگر فایل ثبت نشده باشد کار نیازمند بررسی دستی است.
- آزمون مرورگر فقط روی ماشین تست با پروفایل موقت و شبکهٔ مجزا اجرا شود. NIH_GEMINI_FIXTURE=1 و NIH_GEMINI_PNG حاوی دادهٔ PNG آزمایشی به شکل data URL است. سپس xvfb-run -a node --test tests/gemini.test.mjs را اجرا کنید. آزمون از صفحه و فایل ساختگی استفاده می‌کند و اثبات سازگاری زندهٔ Gemini نیست.

## ورود و ساخت با رفرنس در وب Qwen

- ورود با scripts/Qwen-Login.cmd فقط نمایشگر خصوصی را باز می‌کند. در صفحهٔ Qwen وارد حساب شوید. سپس در پنجرهٔ فرمان Enter بزنید. ورود در مرورگر همان VPS باقی می‌ماند.
- در Studio > Web providers یک کار Qwen با رفرنس بسازید. با scripts/Qwen-VPS.cmd شمارهٔ همان کار را انتخاب کنید. صفحهٔ راهنما در تب دوم باز می‌شود. تنها رفرنس همان شناسه در مسیر موقت سرویس قرار می‌گیرد. بسته شدن سرویس پوشهٔ موقت را برمی‌دارد.
- در تب سایت نام Qwen4-Max را بررسی کنید. در همان مرورگر متن گام اول را کپی کنید و رفرنس را با مسیر نشان‌داده‌شده در راهنما پیوست کنید. پاسخ را در کادر دوم راهنما قرار دهید. در گفت‌وگوی تازه، نام Qwen-Image-3.0 را بررسی و متن نهایی را با همان رفرنس ارسال کنید. در صورت نبود برچسب دقیق، انتخاب آن نسخه تأیید نمی‌شود.
- فقط فایل اصلی همان خروجی را دستی دانلود کنید. پیش از خروج، رسید review را بررسی کنید. انتخاب مدل، تأیید پرامپت و ارسال دستی است. هاب محتوای سایت یا حساب را استخراج نمی‌کند. اگر دانلودی نامعلوم بود، ابتدا همان گفتگو و وضعیت کار را بررسی کنید.

## ورود Qwen از پنل خصوصی

- در پنل خصوصی پیوند /#qwen بخش Accounts را روی کارت Qwen باز می‌کند. باز کردن لینک به تنهایی مرورگر سرور را اجرا نمی‌کند. ابتدا در صورت لزوم وارد پنل شوید و Sign in to Qwen on VPS را بزنید. همین دکمه در Studio → Web providers هم هست. قبل از ترک صفحه کار ذخیره‌نشده را بررسی کنید.
- همان تب، نمایشگر خصوصی Chrome روی VPS را باز می‌کند. در Chrome نشانی https://chat.qwen.ai/ را بررسی کنید و خودتان وارد شوید. دکمهٔ 100% برای مشاهده در اندازهٔ واقعی و Fit برای جا دادن تصویر در پنجره است. Browser connected فقط اتصال نمایشگر را نشان می‌دهد. بعد از دیدن حساب، Disconnect & return را بزنید. برای بررسی پایداری ورود می‌توانید همان پروفایل را باز کنید. رمز یا کد را در پنل وارد نکنید.
- اگر کپچا پذیرفته نشد، درخواست‌های متوالی نفرستید. از گزینه‌های ارائه‌شدهٔ خود Qwen یا پشتیبانی آن استفاده کنید. برای کار دستی، در Other ways to open Qwen گزینهٔ Open Chat on this device را بزنید. این گزینه فقط در مرورگر محلی وارد می‌شود و پروفایل VPS را تغییر نمی‌دهد.
- به پنل برگردید و Continue to Qwen tasks را بزنید. در فرم خالی Qwen انتخاب می‌شود. اگر پیش‌نویس قبلی باز است، قبل از Prepare handoff نام سرویس را بررسی کنید. برای هر تصویر با Copy brief متن را بردارید و در صورت نیاز از View reference فایل را بگیرید. در Qwen متن و فایل را وارد کنید و تصویر نهایی را ذخیره کنید.
- Copy return link روی هر درخواست در انتظار، نشانی همان کار را در پنل می‌دهد. لینک حاوی شناسهٔ کار است و ورود به پنل را لازم دارد. در همان کارت فایل را با Import original بارگذاری و نتیجه را پیش از تأیید بازبینی کنید. برای هر تصویر در مجموعه، لینک خودش را بردارید. هیچ لینک تأیید ورود، کد، کوکی یا رمز سرویس را به پنل ندهید.
- این نصب به نمایشگر موجود، Tailscale، noVNC، پوشهٔ desktop-origin با نشانی HTTPS خصوصی و پروفایل nih-desk-qwen نیاز دارد. قبل از نصب، در فایل deploy/nih-qwen-login@.service مسیر /opt/ninja-image-hub/current را به مسیر انتشار فعال از systemctl show ninja-image-hub -p WorkingDirectory --value تغییر دهید، مگر اینکه پیوند current به همان انتشار اشاره کند. با هر جابه‌جایی انتشار، این مسیر را تطبیق دهید. فایل سرویس و deploy/nih-qwen-login.socket را با مالک root و مجوز 0644 در /etc/systemd/system قرار دهید. با systemd-analyze verify بررسی کنید، سپس systemctl daemon-reload و systemctl enable --now nih-qwen-login.socket را اجرا کنید. برای بستن ورودی جدید، systemctl disable --now nih-qwen-login.socket را پس از پایان نشست بزنید.
- راه‌اندازی فقط از مبدأ خصوصی با نشست مدیر و CSRF معتبر مجاز است. سوکت یونیکس مجوز 0600 برای ninja-image دارد. بلیت ۶۰ ثانیه اعتبار دارد، یک‌بار و فقط در همان نشست پنل قابل استفاده است. نمایشگر با قطع اتصال یا پس از ۲۰ دقیقه بسته می‌شود. در صورت ابهام در ورود، دوباره پروفایل را باز کنید و وضعیت را از خود سایت ببینید. درخواست ساخت یا دانلودی با این دکمه اجرا نمی‌شود.

## نگهداری رمز پنل

مقدار ADMIN_PASSWORD می‌تواند رمز قدیمی با حداقل طول ۱۲ یا خروجی تابع hub.security.admin_verifier باشد. هنگام تنظیم مقدار دوم، ورودی را از getpass بگیرید. مقدار خروجی را فقط در فایل تنظیمات خصوصی وارد کنید. نه ورودی و نه مقدار ذخیره‌شده را در لاگ، فرمان یا مخزن ثبت نکنید. قالب nih-scrypt-v1 برای این روش رزرو شده است. مقدار هش به تنهایی برای ورود قابل استفاده نیست. تعویض آن، کوکی‌های قبلی پنل را باطل می‌کند. رمز تازه را هنگام استقرار انتخاب کنید و بعد از راه‌اندازی دوباره، ورود و وضعیت نشست را بسنجید.

## ثبت خودکار پروفایل Qwen در Accounts

پس از اولین تأیید نشست در مرورگر اختصاصی سرور، یک کارت Qwen · VPS در Active accounts و Overview نمایش داده می‌شود. شمارندهٔ رابط تعداد حساب‌های فعال ChatGPT را با این یک پروفایل جمع می‌کند. فهرست انتخاب صف ChatGPT و ظرفیت آن مستقل می‌مانند. این مسیر یک پروفایل مشترک سرور دارد. ورود با حساب دیگر همین پروفایل را تغییر می‌دهد.

برای نصب کنار سرویس ورود، دو فایل deploy/nih-qwen-check.socket و deploy/nih-qwen-check@.service را با مالک root و مجوز 0644 در /etc/systemd/system نصب کنید. در فایل سرویس، /opt/ninja-image-hub/current باید به مسیر انتشار فعال اشاره کند. همان الزامات Chrome، Node، Xvfb و کاربر اختصاصی ورود را رعایت کنید. با systemd-analyze verify اعتبارسنجی و بعد systemctl daemon-reload و systemctl enable --now nih-qwen-check.socket را اجرا کنید. برای برگشت، پس از خروج از نمایشگر و پایان بررسی، systemctl disable --now nih-qwen-check.socket را اجرا کنید.

پس از خروج از نمایشگر پنل یا با Check session بررسی انجام می‌شود. برای نشست‌هایی که از قبل وجود دارند، Check session را یک بار بزنید. Refresh فقط نتیجه را بازخوانی می‌کند. بررسی دستی بین دو شروع حداقل ۳۰ ثانیه فاصله دارد. این بررسی تصویر نمی‌سازد. فقط وضعیت، برچسب پلن مجاز و زمان بررسی و آخرین موفقیت در DATA_DIR/qwen-profile.json ثبت می‌شوند. با گذشت ۲۴ ساعت یا بروز خطا، نتیجهٔ تأیید قبلی به عنوان اتصال فعلی نمایش داده نمی‌شود. اگر نشان پلن قابل تشخیص نبود، UNKNOWN باقی می‌ماند. نشست منقضی را از همان کارت با Sign in تمدید کنید.
