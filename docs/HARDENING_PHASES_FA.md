# فازهای سخت‌گیرانهٔ سخت‌سازی — Ninja Image Hub

> هدف نهایی: تولید تصویر **بدون خطای خاموش**، بدون از دست رفتن تصویر، بدون ارسال دوبارهٔ ناخواسته،
> بدون تولید با حساب اشتباه، با بازیابی خودکار نشست و با خروجی قابل‌ردیابی.
>
> «ضدضربه» یعنی هر خرابی یا به یک نتیجهٔ صریح می‌رسد یا **fail-open** با دلیل ثبت‌شده؛
> هیچ‌چیز با حدس «موفق» حساب نمی‌شود.
>
> محدودیت صادقانه: وابستگی به UI غیررسمی ChatGPT با پچ‌های selector-based همیشه شکننده است؛
> هدف این فازها بستن تمام نقاط شکستِ **قابل‌کنترل** در هاب و دروازه است، نه تضمین رفتار آیندهٔ provider.

## قواعد مشترک (Definition of Done هر فاز)

1. **تست منفی** برای همان خرابی که قبلاً خطا می‌داد (حداقل یکی، در تست‌های موجود یا فایل جدید).
2. `python -m pytest -q` کامل سبز (بدون تست flaky؛ نرخ تکرار).
3. `node --test tests/frontend.test.mjs` و `node --check` همهٔ ماژول‌های فرانت و patchهای JS.
4. `python scripts/doctor.py` بدون FAIL.
5. مستند مرتبط به‌روز؛ لینک‌های `docs/` سالم.
6. کامیت + پوش؛ `preview/dist` همگام با فرانت.
7. شاهد اجرایی (لاگ/دیتابیس/Job واقعی) یا برچسب صریح «تأییدنشده».

## ترتیب و خطوط موازی

| موج | فازها | موازی‌سازی |
|---|---|---|
| ۰ | P0 | تک‌نفره |
| ۱ | P1 + P3-بخش‌ها + P5-پاکسازی | فایل‌های جدا (بدون تضاد) |
| ۲ | P2 + P4 + P6 | P2 به P1 وابسته؛ P4/P6 مستقل |
| ۳ | P5-معماری + P7 | بعد از تثبیت P1–P4 |

---

## P0 — تثبیت پایه و بهداشت انتشار

**هدف:** نقطهٔ شروع تمیز و قابل‌اعتماد قبل از هر تغییر ساختاری.

- [x] بررسی و کامیت تغییرات در انتظار: پرچم `independent_images`، پچ‌های `ready_image`،
  `single_image_turn`، `reference_output_scope`، تحویل فشرده (compact) و مسیر temp ویندوز
  (`6b09467`).
- [x] رفع خرابی فرمت README (literal `\n` در جدول) — `Quality Loop / Project` و `Quality Loop` دو ردیف جدا.
- [ ] به‌روزرسانی `REPORT_FA.md` تا آخرین تغییرات (Quality Loop، Overlay، پچ‌های ورود، multi-image، فازهای سخت‌سازی).
- [x] راه‌اندازی مجدد پنل و ثبت وضعیت پایه (`/api/health`، ۴ حساب، ۹ صف معلق، ۱۱۱ unknown).
- [ ] `python scripts/seal_manifest.py` و بررسی `--check`.

**نکتهٔ محیطی (ویندوز):** `%TEMP%` روی درایو C: بود و C: پر (۰ بایت آزاد) شد؛ تست‌ها با خطای
«database or disk is full» شکست خوردند. با `TEMP=D:\AAA\tmp` اجرای کامل سبز شد (۲۷۲ pass, ۱ skip).
پروژه و داده‌ها روی D: هستند؛ برای تست/Python روی C: پر، `TEMP/TMP` را به D: بده یا C: را خالی کن
(Chrome profile و کش‌ها بزرگ‌ترین مصرف‌کننده‌ها بودند).

**خروج:** درخت تمیز، تست سبز، پنل بالا، مستندات سازگار.

---

## P1 — گیت هویت و یکپارچگی حساب (P0 — بحرانی)

**هدف:** «لاگین با حساب اشتباه» باید **جلوگیری** شود، نه فقط گزارش.

- [x] وضعیت‌های `mismatch` / `workspace_changed` dispatch را برای آن حساب **متوقف** می‌کنند
  (مثل `dispatch_enabled=0`، Job در صف می‌ماند)؛ شمارندهٔ `accounts_identity_blocked` در
  `/api/health` و توقف `_wake_for_queue` هم اضافه شد.
- [x] `verified` فقط وقتی معنی دارد که **هویت موردانتظار** (ایمیل auto-login یا برچسب ایمیل) وجود
  داشته باشد و با حساب واردشده بخواند؛ در غیر این صورت `unknown`.
- [x] پس از **auto-login میان‌اجرا** (تغییر session به `connected`)، هویت در پس‌زمینه دوباره
  خوانده و ثبت می‌شود (بدون بلاک‌کردن tick).
- [x] جلوگیری از اکانت تکراری: نام یکسان، `email_label` یکسان، و ایمیل auto-login یکسان بین دو حساب
  → `409` با پیام واضح (در add/edit/auto-login).
- [x] اعتبارسنجی سخت `project_url`: فقط `https://chatgpt.com/g/g-p-.../project` بدون query/fragment/userinfo/port.
- [x] حذف منطق تکراری تشخیص هویت (`accounts.py` و `workers.py` — حالا `workers.py` به `accounts.py` واگذار می‌کند).
- [x] پاک‌شدن `overlay_originals/<job>/` هنگام purge حساب.

**خروج:** تست‌های منفی برای هر بند؛ Job با هویت ناسازگار اصلاً dispatch نمی‌شود.
**شاهد:** `tests/test_account_integrity.py` (۴۴ تست) — همه سبز؛ full suite ۲۷۲ passed / ۱ skipped.

> نکتهٔ تست قدیمی: `tests/test_delivery.py` در هر فراخوانی حساب هم‌نام می‌ساخت؛ حالا نام یکتا می‌سازد.

---

## P2 — ماشین حالت صف و Job (P0/P1)

**هدف:** هیچ Jobی گم، دوبار ارسال، یا بی‌دلیل در صف معلق نماند.

- نمایش «چرا در صف است» (حساب متوقف/پاوز، cooldown، هویت مسدود، منتظر worker) + شمارنده‌های
  سلامت `queued_blocked_*`/`queued_older_than`.
- ابزار/دکمهٔ **لغو گروهی صف یک حساب** (فقط queued) و راهنمای ۹ Job معلق فعلی.
- ماتریس خطای تزریقی: ۴xx/۵xx/تایم‌اوت/JSON خراب/partial/timeout وسط batch/قطع شبکه؛ اثبات
  طبقه‌بندی `failed`/`unknown`/`rate_limited` و **عدم retry خودکار**.
- تست بازیابی کرش پنل: `queued` می‌ماند، `running` → `unknown`، orphan reclaim، عدم تکرار پرامپت.
- یکسان‌سازی idempotency (کلید + fingerprint) و پوشش `independent_images`/`quality_rounds`/`text_overlay`.

**خروج:** هر Job همیشه یکی از وضعیت‌های مجاز با دلیل خوانا؛ تست‌های crash/kill.

---

## P3 — درستی خروجی: Quality Loop، Overlay، چندتصویری (P1)

**هدف:** تصویر تحویلی همان چیزی باشد که تولید شده؛ هیچ نسخهٔ خراب/تکراری/ناقصی جایگزین نشود.

- **Quality Loop:** برای `n>1` نمرهٔ هر تصویر جدا یا تصمیم صریح «batch-level» با شفافیت؛
  پذیرش اصلاح فقط با نمرهٔ بهتر + تصویر واقعاً متفاوت + کامل (پیاده شده، تست دارد).
- **Overlay تضمینی:** پاک‌سازی `overlay_originals` در maintenance و purge؛ تست‌های shaping
  فارسی/عدد/گیومه؛ سقف‌ها و برخورد متن (کنترل layout)؛ حفظ فونت+لایسنس.
- **چندتصویری:** `independent_images` (یک نوبت، چند خروجی) — تست duplicate-sha rejection،
  partial batch، و شمردن فقط تصاویر تأییدشده؛ `generation_percent` فقط از کارت فعال.
- **تأیید زنده روی provider:** چرخهٔ عادی، چت پروژه، مسیر refine (نمرهٔ پایین → تصویر واقعاً
  متفاوت)، Overlay؛ روی اکانت دارای نشست سالم.

**خروج:** شواهد زنده + تست‌های رگرسیون برای «اصلاح بایت‌یکسان»، «partial»، «تصویر کهنه».

---

## P4 — نشست، ورود خودکار و مسدودکننده‌ها (P1)

**هدف:** انقضای نشست بی‌صدا نماند و بازیابی بدون دخالت انجام شود؛ شکست با دلیل روشن.

- تست انقضا (session.json حذف/جابه‌جا) به‌صورت اسکریپت/تست ثبت‌شده؛ auto-login: ایمیل →
  Continue with password → رمز → TOTP (iframe) → session ذخیره.
- از دست رفتن نشست **میان اجرا**: gateway باید بدون ارسال دوبارهٔ پرامپت بازیابی کند؛
  تست/شاهد برای نبود پرامپت تکراری.
- تاکسونومی `login_blocker` (device_verification / mfa_required / cloudflare_challenge /
  credentials_rejected) با متن راهنمای اپراتور در UI و شمارنده‌های سلامت.
- throttle پس از شکست ورود؛ عدم حلقهٔ تلاش؛ اعتبارسنجی ایمیل/پسورد در auto-login.

**خروج:** تست‌های شبیه‌سازی blocker و انقضا + شاهد زنده؛ عدم auto-retry نامعلوم حفظ شود.

---

## P5 — پایداری اجرا و منابع (P1)

**هدف:** مرورگر/worker خراب، RAM/دیسک/پورت، و on-demand بدون اثر مخرب روی Jobها.

- طبقه‌بندی `browserType.launch: Target page, context or browser has been closed` (در لاگ فعلی
  `unknown` دیده شده) به `failed` قطعی در صورت pre-send، بدون retry.
- `doctor` مقدار زندهٔ DB را بخواند نه env (هشدار گمراه‌کنندهٔ ۲ در برابر ۳).
- چرخهٔ reclaim orphan / پورت اشغال / kill درخت Node+Chrome؛ تست race از stop/start.
- هم‌ترازی config زنده با RAM (۳ worker در برابر ۱٫۴GB آزاد)؛ هشدار واقع‌بینانه.
- بررسی Xvfb/Linux و `deploy/` در همگامی؛ تست روی Linux در CI.

**خروج:** تست‌های kill/restart و doctor هم‌خوان؛ بدون zombie و بدون پورت گم‌شده.

---

## P6 — امنیت اسرار و سطح حمله (P1)

**هدف:** نشتی نباشد؛ روی ویندوز امنیت فایل واقعی باشد.

- `auto-login.json` روی ویندوز: ACL/DPAPI یا حداقل محدودسازی NTFS و هشدار مستند (chmod 0600
  روی ویندوز بی‌اثر است — تست شد).
- تست redaction لاگ‌ها/پیام‌های خطا (token، password، cookie، Bearer) و `/api/health` بدون نشتی.
- محدودیت نرخ ورود ادمین / قفل موقت پس از تلاش‌های ناموفق.
- بازبینی بکاپ (آیا `auto-login.json` در بکاپ رمزنگاری‌شده/امن است؟).
- `project_url` سخت، SSRF تصاویر، اعتبارسنجی آپلود (موجود) و تست negative.

**خروج:** تست‌های امنیتی منفی + سند صریح دربارهٔ رمزنگاری در حالت سکون.

---

## P7 — پایداری، مشاهده‌پذیری و انتشار (P2)

**هدف:** اثبات در طول زمان و انتشار تمیز.

- Soak واقعی (24–48h در صورت امکان) با `scripts/soak.py`؛ ثبت در `docs/MEASUREMENTS_FA.md`.
- شمارنده‌های سلامت جدید (هویت مسدود، blocker ورود، صف کهنه، Quality/Overlay) و هشدارهای `watch.py`.
- بازبینی مستقل و دشمنانه (adversarial) + چک‌لیست پذیرش نهایی.
- `REPORT_FA.md`/`README.md`/`docs/` به‌روز، seal، تگ انتشار (در صورت درخواست اپراتور).

**خروج:** شواهد پایدار + مستندات هم‌خوان + seal معتبر.

---

## وضعیت اجرا

| فاز | وضعیت | یادداشت |
|---|---|---|
| P0 | ✅ کامل | baseline (`6b09467`)، README، پنل، REPORT و seal؛ در v0.20.0 بازبینی و seal نهایی شد |
| P1 | ✅ کامل (موج ۱ + ۲) | گیت هویت، verified مشروط، رفرش پس از auto-login، یکتایی، project URL سخت، purge overlay؛ ۴۴ تست |
| P2 | ✅ کامل (موج ۲/۳/۴/۷) | رقابت DELETE/resolve، requeue `queue_full`، رد ترکیب independent+quality، ثبت skip؛ `queue_reason` سروری + نمایش دلیل صف/هویت مسدود در UI؛ reaper زمان اجرا برای Job گیرکرده در `running` (۱۲۰s → `unknown`) + `_settle_job` با retry محدود؛ TTL ۲۴h پلن (`plan_stale`) + رفع حذف اشتباه اکانت Plus |
| P3 | ✅ کامل (موج ۲/۳/۴) | fallback فقط برای شکست قطعی، پچ `refine_no_stale`، scope متن، رد هش نامعلوم، Overlay غیرخاموش، کیفیت چندتصویری؛ `collectHubGallery` با scrollIntoView و کلیک post-scroll + تشخیص تصویر اول از download-URL؛ ready-image محافظه‌کار (بدون preview ۵۱۲px/A-B/Stop)؛ Overlay+Quality صریحاً skip؛ نمره per-image هنوز نیست (batch-level) |
| P4 | ✅ کامل (موج ۳/۴/۷) | TOTP خالی حفظ می‌شود + خطای فایل خراب؛ TOTP سگمنتی iframe + submit فریم؛ تاکسونومی `login_blocker` + راهنمای فارسی؛ چرخهٔ انقضای نشست زنده در ۷۲s با انتخاب خودکار ورک‌اسپیس Personal تأیید شد؛ fallback مودال لاگین unit/JS تست شده (نه زنده) |
| P5 | ✅ کامل (موج ۳/۷) | doctor از DB زنده + همهٔ markerها؛ طبقه‌بندی `browserType.launch` قطعی؛ reclaim موجود و تست‌شده؛ رفع حلقهٔ idle-reap/supervisor (`idle_stopped` دیگر revive نمی‌شود)؛ vendor با upstream v2.16.11 pin و هات‌فیکس مستند؛ RAM وابسته به میزبان (هشدار محیطی) |
| P6 | ✅ کامل (موج ۳/۴) | ACL مالک‌محور ویندوز (icacls) برای `auto-login.json`/پوشه؛ env تمیز برای فرزندان Chrome؛ URL فریم بدون query در لاگ؛ throttling ورود با Retry-After و prune؛ بکاپ: `--exclude-credentials`، هشدار اسرار، مجوز آرشیو ۰۶۰۰/ACL |
| P7 | 🟡 بخش عمده (موج ۴/۷) | watch/هشدارها، selftest زنده، audit_integrity، browser smoke + axe (۰ تخلف)، coverage ۸۶٫۷۸٪، REPORT/seal/انتشار؛ **soak ۲۴–۴۸h هنوز اجرا نشده** |

---

## موج ۲ — انجام‌شده (پس از ممیزی موج ۱)

| یافته | رفع |
|---|---|
| fallback به Image Edit بعد از خطای نامعلوم اصلاح (خطر دو تولید) | `_classify_refinement` + فقط شکست‌های قطعی/بایت‌تکراری/partial/URL تکراری؛ timeout/۵۰۰ نامعلوم/هش نامعلوم → `refine_uncertain` و حفظ تصویر. `no_new_image` و `conversation_not_found` در `certain` |
| هش نامعلوم پذیرفته می‌شد | نامعلوم = رد؛ URL تکراری قبل از هش رد می‌شود |
| `refine_no_stale` در چت reuse بی‌اثر بود | عبارت انتخاب `newImageId` در reuse به `null` می‌رسد؛ upgrade-aware برای workerهای قدیمی |
| `reference_output_scope` با متن چندنودی/مارک‌داون/emoji | `ninjaReferencePromptMatches` + انتخاب آخرین پیام کاربر از DOM؛ تست Node + upgrade از نسخهٔ قدیمی |
| عبارت «Image generation failed» در پرامپت کاربر | اسکن فقط روی نوبت assistant؛ `image_generation_failed`/`generation_failed`/`no_new_image` در metrics و ۴۲۲ |
| DELETE صف‌شده در رقابت با dispatch | لغو شرطی داخل `queue_guard` با rowcount؛ اگر running شد ۴۰۹ و آپلود حفظ می‌شود |
| resolve هم‌زمان | UPDATE شرطی با `resolved_at IS NULL` و rowcount؛ فقط یک برنده و یک audit |
| کیفیت درخواست‌شده بی‌صدا رد می‌شد | `quality_verdict=skipped` و error در `quality_meta`؛ ترکیب independent+quality_rounds در صف ۴۲۲ |
| Overlay ناموفق بی‌صدا `completed` | خطا در جمع‌آوری و status `partial`/`failed` + پیام؛ تصاویر ذخیره‌شده می‌مانند |
| `queue_full` با ۴۲۹ → cooldown provider | Job به صف برمی‌گردد، بدون cooldown |
| TOTP ذخیره‌شده با ذخیرهٔ رمز پاک می‌شد | خالی = حفظ TOTP؛ `clear_totp` برای حذف؛ نمایش وضعیت TOTP/ایمیل/فایل خراب در UI؛ `auto_login_configured` از فایل قابل‌خواندن |
| doctor فقط چند marker را می‌دید | همهٔ markerهای ثبت‌شده روی همهٔ فایل‌های worker بررسی و warn (exit 0)؛ `PATCH_MARKERS` کامل شد |
| باگ پنجرهٔ آنالیتیکس (رویداد دقیقاً روی `end` در سطل آخر نیفتد / مقایسهٔ رشته‌ای زمان) | `_event_in_window` + `_bucket_slot` با datetime و clamp سطل آخر؛ تست |

**خروجی تست موج ۲:** ۳۲۹+ تست سبز (جزئیات در گزارش کامیت)؛ `node --test` ۶/۶؛ ruff پاک.

### باقی‌ماندهٔ ممیزی (موج ۴)
- P2: reaper زمان اجرا برای Job گیرکرده در `running` (شکست نوشتن وضعیت نهایی).
- P3: `collectHubGallery` با scrollIntoView/کلیک عنصری و `first.url` از download؛ ready-image fast path پیش از انتظار Stop/A-B؛ نمرهٔ per-image یا شفافیت batch؛ Quality+Overlay با پرامپت no-text.
- P4: اسکریپت/تست ثبت‌شدهٔ انقضا (session.json جابه‌جا → auto-login خودکار) و README آن.
- P6: یادداشت امنیتی و رفتار بکاپ برای `auto-login.json`/session (رمزنگاری یا هشدار و priv).
- P7: soak ۲۴–۴۸h، شمارنده/هشدارهای `watch.py` برای هویت مسدود و blocker، REPORT/seal/release، بازبینی دشمنانهٔ نهایی.

---

## موج ۳ — انجام‌شده

| یافته | رفع |
|---|---|
| دلیل صف نامشخص؛ حساب identity-blocked شبیه blocked نبود | `hub/jobs.py::queue_reason` سروری (`queue_reason`/`queue_reason_text`) برای هر Job صف‌شده + نمایش در جدول Jobs؛ چیپ «identity blocked» و «blocked by identity» در کارت/جزئیات؛ انتخاب حساب Studio بر اساس `online/starting`؛ دکمهٔ confirm فقط با ایمیل تشخیص‌داده‌شده |
| خطاهای 409/422 گذرا و غیرقابل‌فهم؛ double-submit | `accountFormError` درون‌فرم + فوکوس فیلد مربوطه + غیرفعال‌کردن دکمه حین ارسال + اعتبارسنجی سمت کاربر `project_url`؛ `api.js` خطای آرایه‌ای FastAPI را خوانا می‌کند؛ `refreshData` با `allSettled`؛ `showAuth` دیالوگ‌ها را می‌بندد |
| TOTP سگمنتی در iframe و submit فریم | `ninja:totp-all-frames-v2`: اسکن ۶ فیلد `maxlength=1` در همهٔ frameها + submit در فریم مالک (یا Enter)؛ upgrade-aware |
| طبقه‌بندی `browserType.launch` | `browser_launch_failed` در `CERTAIN_GATEWAY_FAILURE_KINDS` با fallback پیام (failed قطعی، بدون retry) |
| راهنمای `login_blocker` | `blocker_guidance()` فارسی برای device_verification/mfa_required/cloudflare_challenge/credentials_rejected/session_unverifiable + `session_blocker_hint` در `account_status` |
| env حساس به فرزندان Chrome | پچ `ninja:browser-clean-env` روی `launch`/`launchPersistentContext` با حذف `API_KEY`، `CHATGPT_*`، `APP_SECRET`، `ADMIN_PASSWORD`، `AGENT_API_KEY`، `DATABASE_URL` |
| لاگ URL خام فریم | `frameUrlSafe()` فقط origin+pathname (بدون query/hash) |
| امنیت فایل روی ویندوز | `_restrict_file_permissions()`: روی POSIX 0600/0700؛ روی ویندوز `icacls /inheritance:r /grant:r "<user>:(F)"` برای پوشه، tmp و فایل (best-effort، بدون لاگ) |
| throttle ورود ادمین | ۶ شکست/۶۰۰s، `Retry-After` دقیق، prune و سقف ۱۰۰۰ IP، `unknown` برای بدون client، پاک‌شدن با ورود موفق |

**خروجی تست موج ۳:** `393 passed, 1 skipped` (TEMP روی D: چون C: پر است)؛ `node --test` ۹/۹؛ ruff/node --check/preview parity پاک.

### باقی‌ماندهٔ ممیزی (موج ۳ قدیمی — انجام شد در بالا)
- P2: شکست نوشتن وضعیت نهایی/Job گیر در `running`؛ دلایل صف و لغو گروهی؛ UI هویت مسدود و دلیل صف؛ Quality+Overlay prompt no-text؛ ready-image fast path پیش از Stop/A-B؛ `collectHubGallery` بدون scrollIntoView و first.url از download.
- P4: تست خودکار انقضا، تاکسونومی `login_blocker` و متن راهنما، TOTP سگمنتی/iframe و دکمهٔ submit در frame.
- P5: طبقه‌بندی `browserType.launch` پیش از ارسال، reclaim/پورت، هم‌ترازی RAM.
- P6: ویندوز ACL/DPAPI برای `auto-login.json`، env حساس فرزندان Chrome، لاگ `frame.url()`، rate-limit ورود، بکاپ امن.
- P7: soak ۲۴–۴۸h، هشدارهای `watch.py`، REPORT/seal/release، بازبینی دشمنانهٔ نهایی.


---

## یافته‌های ممیزی موج ۱ (ورودی موج ۲)

ممیزی دشمنانهٔ خط تولید تصویر (بدون تغییر کد) و ممیزی UX فرانت:

### خط تولید / دروازه (P1)
1. **افت کیفیت بعد از خطای نامعلوم:** در `_apply_quality_gate` هر خطای بازسازی (timeout/۵۰۰
   نامعلوم) به «بازسازی ناموفق» ترجمه و بعد به Image Edit می‌رود → اگر درخواست اول به ChatGPT
   رسیده باشد، دو تولید. باید فقط برای شکست قطعی pre-send/`generation_failed` به edit برویم؛
   timeout/ریسرچ نامعلوم → `unknown`/`refine_unknown` و نگه‌داشتن تصویر اول.
2. **پچ `refine_no_stale` بی‌اثر در چت reuse:** `newImageId` قبلاً از آخرین کانتینر موجود پر
   می‌شود و بلوک `else if (context.reuseChat)` هرگز اجرا نمی‌شود؛ باید در reuse با نبود ID جدید
   `newImageId=null` شود تا خطای `no_new_image` واقعاً بیاید.
3. **`reference_output_scope` با متن چندنودی:** مقایسهٔ تک‌نودی با هدر ۷۲ کاراکتری (شامل خط
   aspect) در متن‌های شکسته/markdown/emoji شکست می‌خورد → موفقیت غیرفعال و تایم‌اوت `unknown`.
4. **هش نامعلوم پذیرفته می‌شود:** `_same_image_bytes` وقتی fetch ممکن نیست `None` برمی‌گرداند و
   کد `None` را قبول می‌کند؛ باید نامعلوم = رد، و URLهای یکسان هم رد شوند.
5. **رقابت DELETE با dispatch:** حذف Job صف‌شده خارج از قفل وضعیت را می‌خواند و در لحظهٔ dispatch
   ممکن است «لغو شد» گزارش کند ولی Job اجرا شود. باید خواندن/بررسی/به‌روزرسانی داخل قفل و با
   rowcount باشد.

### خط تولید / دروازه (P2)
6. **شکست نوشتن وضعیت نهایی:** Job در `running` گیر می‌کند؛ reaper زمان اجرا ندارد و
   `saved_count` در مسیر عادی ست نمی‌شود.
7. **Overlay خرابِ خاموش:** اگر دانلود یا رندر متن شکست بخورد، Job با تصویر بدون متن `completed`
   می‌شود. باید خطا ثبت و Job partial/failed شود.
8. **`queue_full` با 429:** به‌جای requeue، cooldown ۳۰ دقیقه‌ای provider می‌خورد.
9. **Quality gate بی‌صدا رد می‌شود** وقتی `conversation_url/id` نبود؛ و `independent_images` قبل از
   gate return می‌کند.
10. **TOTP سگمنتی داخل iframe:** `ninjaFindCodeField` فقط تک‌فیلد را پوشش می‌دهد و دکمهٔ submit
    main-frame است.
11. **عبارت «Image generation failed» در پرامپت کاربر** می‌تواند false positive بدهد (fallback به
    body tail)؛ و `image_generation_failed` در `errors_total` gateway نیست.
12. **`collectHubGallery` بدون scrollIntoView** کلیک می‌کند؛ و `first.url` ممکن است `download.url()` باشد.
13. **پچ‌های fail-open بی‌صدا** و doctor فقط marker `fast-prompt-insert` و render cap را می‌بیند
    (keys برای refine/ready/single/totp در `PATCH_MARKERS` نیست).
14. **تست‌های اطمینان کاذب:** تست‌های فعلی رشته‌ای‌اند/مocked؛ تست واقعی روی worker پچ‌شده برای
    refine/single/totp/password v7 وجود ندارد.
15. **ورود متغیرهای حساس به فرزندان مرورگر** (Chrome env شامل `API_KEY`/`CHATGPT_PASSWORD`) و
    لاگ `frame.url()` خام در `totp_all_frames` (ممکن است کوئری auth داشته باشد).
- همچنین: رقابت `resolve_job` (شرط `resolved_at IS NULL` ندارد)، کیفیت + overlay (پرامپت no-text به
  reviewer داده می‌شود)، ready-image fast path پیش از انتظار Stop و انتخاب A/B برمی‌گردد.

### فرانت‌اند / UX (P2)
- **دلیل صف نامشخص:** Job در صف فقط «queued» نشان می‌دهد؛ ۹ Job زنده پشت دو حساب paused/stopped
  مانده‌اند. باید `queue_reason` سروری و چیپ دلیل (stopped/paused/cooldown/identity-blocked/
  waiting worker/disk) نمایش داده شود.
- **حساب blocked شبیه blocked نیست:** با `identity_state=mismatch` هنوز «dispatching» است؛
  ایمیل موردانتظار vs تشخیص‌داده‌شده و workspace قبلی/فعلی نمایش داده نمی‌شود؛ دکمهٔ confirm
  همیشه فعال است (باید فقط با هویت تشخیص‌داده‌شده فعال باشد). `dispatch_paused` عدد ۰/۱ است و
  چک `=== false` کار نمی‌کند.
- **`unknown` همیشه «not checked yet»** حتی وقتی e-mail/time ثبت شده؛ باید پیام «ایمیل موردانتظار
  تنظیم نشده» یا «هویت تشخیص داده نشد» نشان دهد.
- **فرم افزودن/ویرایش:** خطاهای 409/422 فقط toast گذرا هستند (۸ ثانیه)؛ دکمه غیرفعال نمی‌شود و
  خطای فیلد فیلد مشخص نمی‌شود؛ رقابت double-submit (بدون unique در DB)؛ `novalidate` خطای آرایهٔ
  422 را خام نشان می‌دهد.
- **Auto-login:** ذخیرهٔ رمز بدون پرکردن TOTP، TOTP ذخیره‌شده را پاک می‌کند؛ `has_totp`/ایمیل
  ذخیره‌شده نمایش داده نمی‌شود؛ هشدار فایل خراب دیده نمی‌شود.
- **رفرش هویت پس از Start دستی** انجام نمی‌شود و دیالوگ‌ها stale می‌مانند؛ Restart با sleep ثابت
  ۱٫۲s.
- **خطاهای رفرش:** `Promise.all` با یک endpoint خراب کل رفرش را متوقف می‌کند؛ در ۴۰۱ دیالوگ‌ها
  بسته نمی‌شوند.
- **Archive/Restore/Purge:** با Job فعال ۴۰۹؛ بعد از archive حساب ناپدید می‌شود؛ toast حذف Job
  صف‌شده اشتباه است؛ پیام purge نادیده گرفته می‌شود.
- **جدول Jobها** به ۱۰۰ مورد آخر محدود است در حالی که ۶۰۰ Job وجود دارد (بدون صفحه‌بندی/راهنمای
  بیشتر).

---

## موج ۴ — انجام‌شده (پایانی‌سازی P2/P3/P6/P7)

| یافته | رفع |
|---|---|
| Job گیرکرده در `running` پس از شکست نوشتن وضعیت نهایی | `_settle_job` با ۳ تلاش + backoff و fallback حداقلی (`status/finished_at/error`)؛ اگر همه شکست بخورد ردیف `running` می‌ماند (هرگز `failed/partial` دروغین) و `_reap_stale_running` بعد از ۱۲۰s آن را `unknown` با پیام صریح می‌کند (فقط jobهای خارج از `active_jobs`) |
| `collectHubGallery` بدون scroll؛ `first.url` download | scrollIntoView + کلیک post-scroll + تطبیق با `src/currentSrc` یا آخرین تصویر بزرگ؛ حفظ `first.b64_json`؛ fail-open `[first]` |
| ready-image fast path (preview/A-B/Stop) | فقط کاندید ≥۷۶۸px، بدون Stop/progressbar/loading/A-B chooser؛ probe مجدد پیش از canvas |
| Quality Loop روی Overlay | صریحاً `quality_verdict=skipped` + `quality_meta.error` (پرامپت no-text دیگر باعث اصلاح ناخواسته نمی‌شود) |
| بکاپ حاوی credentials/session | `backup.py create --exclude-credentials`؛ هشدار stderr در حالت پیش‌فرض؛ مجوز ۰۷۰۰/۰۶۰۰ (icacls روی ویندوز) |
| هشدار هویت مسدود | `watch.py`: `identity_blocked` از `accounts_identity_blocked` |

**تست:** ۴۰۸+ تست (full suite پس از موج ۴)، `node --test`، ruff، `doctor`، seal.

### محدودیت‌های صادقانهٔ باقی‌مانده
- soak ۲۴–۴۸ ساعته روی ۱۰ اکانت واقعی اجرا نشده (ابزار `scripts/soak.py` آماده است).
- نمرهٔ Quality Loop برای `n>1` یک نمرهٔ batch است، نه per-image.
- تشخیص/کلیک‌های gateway مبتنی بر DOM غیررسمی ChatGPT است؛ پچ‌ها fail-open و تست‌شده روی کپی vendor و DOM ساختگی‌اند، نه تضمین UI آینده.
- روی این میزبان C: پر است؛ تست‌ها فقط با `TEMP` روی D: اجرا می‌شوند (مستند در P0).

---

## موج ۵ — تأیید زنده و رفع باگ‌های واقعی (v0.18.1 / v0.18.2)

| یافته | رفع |
|---|---|
| `httpx.Timeout(read=…, connect=…)` در `_download_image_bytes`، `_image_digest` و `request_edit` در httpx 0.28 `ValueError` می‌داد و داخل `except` بی‌صدا `None` می‌شد (Overlay همیشه failed، هش همیشه unverifiable، Edit fallback هرگز کار نمی‌کرد) | زمان‌ها با default/چهار فیلد اصلاح شد؛ تست بدون mock با HTTP server محلی (`tests/test_timeout_regression.py`) |
| تست زندهٔ Overlay+Quality: ۴۳s `completed`، Quality صریحاً `skipped`، تصویر نهایی با `overlay_originals` متفاوت | تأیید زنده (v0.18.1) |
| تست زندهٔ Quality Loop: بازبینی سالم؛ درخواست اصلاح same-chat با پاسخ متنی مدل («Please upload the previously generated banner…») به ۲۴۰s timeout/504 می‌رسید و fallback Edit را می‌بست | پچ `ninja:refine-text-reply-fastfail` (۴۲۲ `no_new_image` سریع در reuse با تصویر موجود) + تست Node/واحد؛ fallback Edit ایمن |
| Overlay + Quality هم‌زمان | `quality_verdict=skipped` صریح (موج ۴) |

**وضعیت زنده:** پس از هشدار کاربر دربارهٔ استفاده‌نکردن از اکانت‌های فری‌شدهٔ قبلاً Plus، همهٔ
workerها Stopped، `dispatch_enabled=0` و `dispatch_paused=true` است؛ تأیید زندهٔ نهایی مسیر Edit
تا تعیین اکانت‌های مجاز متوقف است. تست‌های mock (۴۳۷ passed، ۲ skipped) هیچ اکانت/provider واقعی را لمس نمی‌کنند.

---

## موج ۶ — سیاست پلن، حذف خودکار اکانت فری، اعلان مالک و ورک‌اسپیس شخصی (v0.19.0)

| یافته/الزام | پیاده‌سازی |
|---|---|
| «با اکانت فری کار نکن اصلاً» | گیت dispatch روی `plan_status == paid` در `_dispatch_available` و `_wake_for_queue`؛ `queue_reason` های `plan_free`/`plan_unverified`؛ `accounts_paid`/`no_paid_accounts` در health |
| پلن فقط از خوانش واقعیِ signed-in | `signed_in` در `parse_entitlement`؛ `plan_snapshot` خوانش logged-out (guest) را ذخیره نمی‌کند؛ regex جدید Settings برای خط توضیحی Plan + رفع باگ fallback ایمیل (بدون capture group) |
| «فری‌ها را خودت خودکار پاک کن و به مالک خبر بده» | `hub/plan_policy.py`: sweep ۱۵ثانیه‌ای؛ حذف اکانت Free تأییدشده (queued→canceled، worker/auto-login/workspace حذف، تاریخچه/گالری حفظ)، defer برای Job در حال اجرا؛ `hub/notices.py` + `owner_notices` + API ادمین + بنر `#ownerNotice`؛ notice `free_accounts_removed` و `no_paid_accounts` (با تأیید paid بعدی auto-ack) |
| «ورک‌اسپیس عادی نه بیزینس؛ توی چت عادی نه Work» | پچ `ninja:workspace-choose` (انتخاب Personal/چندزبانه + fallback محافظه‌کار + blocker `workspace_choice_required`)؛ forced Chat در UI adapter تأیید زنده شد؛ اکانت جدید بدون `project_url` |
| `/auth/login` گاهی خالی برمی‌گردد | پچ `ninja:login-modal-fallback`: home → Log in modal → email (placeholder/aria-label) → Continue دقیق |
| pytest داخل `data/` را جمع می‌کرد | `testpaths=["tests"]` + `norecursedirs` در `pyproject.toml` |
| شواهد زنده | Thomas Plus: auto-login کامل + انتخاب Personal + `plan=plus/paid` + `identity=verified` + Job `fa5e3772…` completed در ۵۹s با forced Chat؛ حذف خودکار Main/Deen با حفظ تاریخچه |

**تست:** full suite پس از رفع vendor ناقص → **۴۵۹ passed، ۲ skipped**؛ Node ۲۶/۲۶؛ ruff/node/seal پاک.

---

## موج ۷ — سه فاز سخت‌گیرانه (v0.20.0)

| فاز | کارها | شواهد |
|---|---|---|
| ۱. زیرساخت و اعتماد | `C:` ۰٫۴۲GB→~۲۰٫۵GB (junction کش‌های HuggingFace/Codex به D:، پاک‌سازی کش ۳۳ پروفایل Chrome، Temp/Update/Logs)؛ vendor pin به upstream `v2.16.11` (`40dca726…`) + ثبت هات‌فیکس محلی `chatgpt.js`؛ نصب مجدد `node_modules` با `npm ci` روی D: | `doctor`: `[PASS] gateway revision`، ۲۴ pass/۱ warn (RAM)؛ `PINNED_COMMIT.txt` + `LOCAL_PATCH_chatgpt_inUserTurn.diff` |
| ۲. ایمنی و تأیید زنده | رفع حذف اشتباه اکانت Plus (Settings-confirmed Free + retry Settings + None در نبود تأیید؛ supervisor دیگر `idle_stopped` را زنده نمی‌کند)؛ TTL ۲۴h پلن؛ چرخهٔ انقضای نشست زنده؛ Quality Loop زنده (review 10/10 و fault-injected same-chat refine ۹۳s + review دوم ۶۴s)؛ `scripts/selftest.py` | حساب بازیابی‌شده با همان id/تاریخچه؛ selftest زنده **۱۴ PASS/۱ WARN/۰ FAIL**؛ تست‌های جدید `test_plan_policy`/`test_idle_supervision`/`test_selftest` |
| ۳. ممیزی و انتشار | `scripts/audit_integrity.py`؛ اجرای browser smoke + axe روی پنل زنده؛ coverage gate؛ نسخه `0.20.0` + seal + push | audit زنده **۱۰ PASS/۲ WARN/۰ FAIL**؛ browser smoke: ۸ ویو، axe **۰**، overlap **۰**؛ `482 passed`، coverage **۸۶٫۷۸٪** |

### حادثهٔ واقعی ثبت‌شده (برای آیندگان)
در `2026-12-17T20:46:10Z` حساب workspace-Plus به‌خاطر snapshot «Free» که فقط از entitlement شخصی
(guest) آمده بود و Settings در آن لحظه خوانده نشد، خودکار حذف شد. حالا: Free فقط با `settings_confirmed`
تازه حذف می‌شود؛ entitlement-only فقط «blocked» است؛ `plan_snapshot` در نبود Settings `None` می‌دهد؛
supervisor دیگر `idle_stopped` را revive نمی‌کند. رگرسیون‌تست‌ها این سه مسیر را قفل کرده‌اند.

**باقی‌مانده:** soak ۲۴–۴۸h، ۱۰۲ unknown، تک‌اکانت بودن/مقیاس ۱۰ اکانتی، هشدار RAM میزبان، و
مسیرهای fallback که فقط unit تست شده‌اند (مودال لاگین، fast-fail متن→Edit).

---

## موج ۸ — تثبیت CI، pin دروازه، بک‌لاگ و soak (v0.21.0)

| کار | شواهد |
|---|---|
| **زنجیرهٔ تأمین دروازه:** `prepare_gateway.py` به tag `v2.16.11` (commit `40dca726…`) pin شد؛ clone با `--branch` + تأیید sha (mismatch → abort)، tarball از commit، `--revision` برای ارتقای آگاهانه، resolve شدن `npm`/`npx` روی ویندوز؛ vendor محلی pristine از همان tag + `npm ci` | `tests/test_gateway_pin.py` (۵ تست)؛ `doctor`: `[PASS] gateway revision`؛ ۲۸/۲۸ پچ روی درخت پاک؛ ۱۷/۱۷ patch tests |
| **CI browser seed با گیت واقعی پلن:** fake gateway پاسخ `/login/plan` + `/login/settings` عضو signed-in Plus؛ `seed_demo.py` `email_label=demo@example.test` + probe صریح `/api/accounts/{id}/plan` + assert `paid` | `tests/test_ci_seed.py` (۳ تست)؛ اجرای محلی seed روی پنل تازهٔ موقت: plan=plus/paid، ok job complete، unknown job، exit 0 |
| **بک‌لاگ unknown و صفحه‌بندی:** `/api/jobs` حالا `offset` + فیلتر `status` دارد؛ `resolve_unknown.py` همهٔ صفحه‌های `status=unknown` را می‌پیماید؛ `selftest` `unresolved_unknown` را می‌شمارد؛ ۱۰۲ unknown تاریخی (۳۶+۶۶) به‌صورت `abandoned` و audit‌شده reconcile شد | `tests/test_unknown_backlog.py` (۵ تست)؛ `unresolved_unknown=0`؛ selftest زنده **۱۵ PASS/۰ WARN/۰ FAIL**؛ audit **۱۱ PASS/۱ WARN/۰ FAIL** |
| **soak ۲۴ ساعته:** `scripts/soak.py --hours 24 --interval 300 --submit --yes --jobs 3` detached (PID 48588) | `data/soak/soak.csv`؛ ۳ probe job (`f6ea173f`، `85a3e54e`، `f0535257`) همگی completed؛ **هنوز در حال اجرا** |
| **انتشار:** `495 passed, 2 skipped`، coverage **86.94٪**؛ نسخه `0.21.0`؛ seal؛ push | CI روی `1becc65` هر سه job سبز شد (run `50183969145`) |

**یافتهٔ صادقانه:** CI v0.20.0 به‌دلیل clone شدن `main` جدید در `prepare_gateway` (۲.۱۸.۰، drift چهار
anchor) و نبود پلن paid در seed مرورگر قرمز بود؛ هر دو رفع و با تست قفل شدند. soak ۲۴h هنوز کامل نشده و
فقط سه probe واقعی تا این لحظه اجرا شده؛ bک‌لاگ unknown تاریخی تسویه شد ولی تاریخچهٔ ۵۶۳ Job اکانت‌های
حذف‌شده طبق سیاست حفظ می‌شود. RAM میزبان همچنان هشدار doctor است.

---

## موج ۸.۱ — صداقت soak: gap خواب میزبان و گزارش پوشش مؤثر (v0.21.1)

- مشاهده در میان‌دورهٔ soak ۲۴h: پنجرهٔ دیواری ۸٫۲۶h بود اما **۳۱۰٫۴ دقیقه gap خواب میزبان**
  (`00:21:01Z→05:31:23Z`) وجود داشت؛ پوشش مؤثر ۳٫۰۹h (۳۷٫۴٪) و cycle coverage ۳۹٪. CSV قبلی این gap را
  فقط با اختلاف timestamp نشان می‌داد.
- `soak.py`: افزودن `analyze_rows`/`read_rows`، حالت `--analyze CSV` (بدون پنل/رمز)،
  `--gap-factor`، ثبت `gap_s=` در `note` و هشدار زنده وقتی فاصلهٔ دیواری از آستانه بگذرد؛
  `summarize` هم `submitted_probes`/`unreachable_cycles`/`online_worker_cycles` را در تحلیل دارد.
- ۵ تست جدید (`tests/test_soak.py` → ۱۳ تست؛ کل ۵۰۲ passed، ۲ skipped، coverage ۸۶٫۹۱٪).
- CI روی `de14480` سبز شد (هر سه job؛ run `50251046273`). ثبت میان‌دوره در `docs/MEASUREMENTS_FA.md` و `docs/OPERATIONS_FA.md`. **soak ۲۴h هنوز در حال اجراست**
  (پایان `2026-12-18T23:15:40Z`)؛ تحلیل نهایی باید پس از پایان با `--analyze` ثبت شود.

---

## موج ۸.۲ — رفع deadlock پلن کهنه: بیدارکردن برای re-verify و audit دوره‌ای (v0.21.2)

- **شکاف:** اکانت idle/stopped با snapshot کهنهٔ >۲۴h توسط `_wake_for_queue` (شرط fresh paid)
  skip می‌شد؛ Job صف‌شده هرگز probe نمی‌خورد و dispatch نمی‌شد و اکانت Free‌شده هم بدون بیدارشدن
  خودکار حذف نمی‌شد.
- **رفع:** `_wake_for_queue` snapshot کهنه را بیدار می‌کند (fresh Free/never-verified نه)؛
  `_audit_stale_plans` (پس از reap، قبل از refresh health) اکانت‌های stopped با snapshot کهنه را
  حداکثر هر ۶ ساعت (`PLAN_AUDIT_RETRY_SECONDS`) بیدار می‌کند؛ Stop اپراتور/worker در حال اجرا
  skip؛ dispatch تا خوانش تازه بسته است.
- **تست‌ها:** `tests/test_plan_audit.py` (۵ تست) + به‌روزرسانی تست stale پلن در `test_plan_policy.py`.
- CI: **CI روی `6acdb63`: سبز** — هر سه job (`static`، `full-suite`، `browser`) موفق (run `50254380972`).؛ soak ۲۴h در حال اجرا (پایان `2026-12-18T23:15:40Z`).

---

## موج ۸.۳ — اعتبارنامهٔ auto-login در حالت سکون با DPAPI (v0.21.3)

- **شکاف P6:** `auto-login.json` فقط ۰۶۰۰/ACL بود و متن ساده (رمز و TOTP) در فایل دیسک ذخیره می‌شد.
- **رفع:** `hub/secure_store.py` (stdlib، بدون وابستگی): روی ویندوز پاکت DPAPI در محدودهٔ کاربر جاری
  `{"v":1,"dpapi":"<base64>"}`؛ فایل‌های plaintext قدیمی در اولین خواندن مهاجرت می‌کنند؛ هر دو خواننده
  (`accounts.read_auto_login` و `worker_setup._read_auto_login`) از یک decoder استفاده می‌کنند؛
  `worker_env` فقط `CHATGPT_*` را می‌دهد؛ API هیچ‌وقت secret برنمی‌گرداند.
- **محدودیت:** لینوکس DPAPI ندارد → plaintext ۰۶۰۰ (مستند)؛ بکاپ ویندوزی روی کاربر/ماشین دیگر
  قابل decryption نیست (اعتبارنامه دوباره وارد شود).
- **تست‌ها:** `tests/test_secure_store.py` (۸ تست؛ fake-seal روی همهٔ پلتفرم‌ها + DPAPI واقعی ویندوز)
  و به‌روزرسانی `test_auto_login_totp.py`/`test_wave3_security.py` برای خواندن از طریق decoder.
- **تأیید زنده:** فایل زندهٔ `auto-login.json` با `GET /api/accounts/{id}/auto-login` از plaintext به پاکت DPAPI مهاجرت کرد (`v=1`، `dpapi=true`، `password` plaintext دیگر در فایل نیست، ۰ افشای email/password/TOTP). سپس `session.json` حذف و worker ری‌استارت شد: لاگ `Session check returned "out" — triggering auto-login` → `Entering TOTP code`/`Submitted TOTP` (رمزگشایی موفق فایل مهرشده) → `Workspace chooser — selecting personal workspace` → `Login flow finished — chat interface rendered` → `Session saved` → حساب `connected/paid/identity=verified`؛ پس از تأیید، backupهای plaintext حذف شدند؛ `selftest` ۱۵ PASS/۰ WARN/۰ FAIL و `audit_integrity` ۱۱ PASS/۱ WARN/۰ FAIL.
- CI: **CI روی `33c4124`:** `full-suite` (لینوکس: **516 passed, 1 skipped**، coverage **86.38٪**) و `browser` سبز بودند ولی `static` در mypy (`no-any-return` در `worker_setup`) شکست خورد؛ با `cast` در commit `d46ef04` رفع شد و **CI روی `d46ef04` هر سه job سبز** شد (run `50258712829`).

---

## موج ۸.۴ — cache نشست پس از reap، تأیید زندهٔ audit و سقف مصرف provider (v0.21.4)

- **باگ:** `_track_session_states` وضعیت `connected` workerهای متوقف را در `ctx.session_states`
  نگه می‌داشت؛ worker بیدارشده `connected→connected` می‌شد و probe پلن/هویت زمان‌بندی نمی‌شد
  (stale audit بی‌اثر). **رفع:** حذف idهای غیر-running قبل از early-return + تست
  `test_wake_after_stop_reprobes_plan_and_identity`.
- **تأیید زنده (بدون Job):** idle reap ۲٫۱s → کهنه‌سازی هر دو timestamp → `unknown/stale/no_paid`;
  audit worker را بیدار کرد: `t=4s online`، `t=11s connected`، **`t=15s paid/fresh/verified`**؛
  `no_paid_accounts` خودکار ack؛ `selftest` ۱۵/۰/۰، `audit` ۱۱/۱/۰.
- **سقف مصرف تصویر provider:** Job آزمایشی `aa74a9f3` پاسخ «not enough usage available on your plan
  to create images right now» گرفت → پس از ۲۴۰s `unknown` → با resolver به `not_delivered` حل شد
  (`unresolved_unknown=0`، `unknown=103` تاریخی). محدودیت سهمیهٔ provider، نه باگ کد؛ تا ریست
  سهمیه Job زندهٔ جدید ارسال نشود. (soak ۳ probe خود را قبلاً با موفقیت تمام کرده است.)
- **soak تا 09:07Z:** ۵۸ چرخه، ۰ unreachable، ۲ login_issue گذرا (warm-up restart)، ۱ gap خواب
  میزبان ۳۱۰٫۴m، effective ۴٫۶۸h (۴۷٫۵٪). **هنوز در حال اجرا** تا `23:15:40Z`.
- CI: **CI روی `992c560`: سبز** — هر سه job (`static`، `full-suite` با لینوکس **517 passed, 1 skipped** و coverage **86.39٪**، `browser`) موفق (run `50263601075`).

---

## موج ۸.۵ — fast-fail متن usage limit و بازگردانی refusal در predicate (v0.21.5)

- **شکاف ۱:** متن سقف مصرف ChatGPT («not enough usage available on your plan to create images…»)
  در predicate تطبیق نمی‌خورد → ۲۴۰s انتظار → ۵۰۴ → `unknown` (نیاز به resolve دستی).
- **شکاف ۲ (رگرسیون):** پچ refine قدیمی خط `refusalPatterns → 'refused'` را حذف کرده بود؛ refusalها
  هم تا timeout می‌رفتند.
- **رفع:** `usageLimitPatterns` + خروجی `'limit'` در asset refine؛ برگرداندن خط refusal؛
  `_patch_refine_text_reply_fastfail` ارتقای درجای workerهای قدیمی در Start بعدی (idempotent).
- **تأیید زنده:** worker ارتقا یافت؛ Job `a66f797b` در **۲۷٫۲s** `rate_limited` شد (نه ۲۴۰s →
  `unknown`)؛ حساب cooldown ۳۰ دقیقه‌ای گرفت (`10:01:45Z`)، `unknown` تاریخی ۱۰۴ ثابت،
  `unresolved_unknown=0`؛ selftest ۱۵/۰/۰، audit ۱۱/۱/۰.
- **تست‌ها:** `tests/test_usage_limit_fastfail.py` (۴ تست)؛ کل ۵۲۰ passed/۲ skipped (ویندوز)،
  CI لینوکس ۵۲۱ passed/۱ skipped. CI: **CI روی `746e10a`:** `static` و `full-suite` (لینوکس: **521 passed, 1 skipped**، coverage **86.42٪**) در اجرای اول سبز بودند؛ `browser` در اجرای اول با timeout ورود («login did not reach the app») شکست خورد و در rerun (attempt 2) کامل سبز شد — flake زیر بار runner، نه رگرسیون کد؛ هر سه job اکنون سبزند (run `50268709264`).

---

## موج ۸.۶ — نمایان‌کردن cooldown provider در health و selftest (v0.21.6)

- **شکاف:** در cooldown بودن اکانت‌ها (rate_limited/429/usage-limit) در health/selftest دیده نمی‌شد؛
  `accounts_paid=2` و selftest سبز بود در حالی که dispatch تا پایان cooldown ممکن نبود.
- **رفع:** شمارندهٔ `accounts_cooldown` در `/api/health` (فقط عدد)؛ WARN اکانتی و WARN «همهٔ
  اکانت‌های قابل‌استفاده در cooldown» در `scripts/selftest.py`؛ FAIL نیست چون محدودیت موقت provider
  است و پلن/هویت تغییر نمی‌کند.
- **تأیید زنده:** health `accounts_cooldown=2`؛ selftest **۱۷ PASS/۳ WARN/۰ FAIL** (cooldownهای
  `10:01:45Z` و `13:15:00Z`)؛ audit ۱۱/۱/۰؛ doctor ۲۴/۱ (RAM).
- **تست‌ها:** `tests/test_selftest.py` (+۲)؛ کل ۵۲۲ passed/۲ skipped (ویندوز)، CI لینوکس ۵۲۳ passed/۱ skipped.
  CI: **CI روی `add4177`: سبز** — هر سه job (`static`، `full-suite` لینوکس **523 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50271025461`).

---

## موج ۸.۷ — هشدار بیرونی cooldown در watch و بازیابی زنده پس از cooldown (v0.21.7)

- **watch:** هشدار `provider_cooldown` فقط وقتی همهٔ اکانت‌های paid cooling هستند
  (`accounts_cooldown >= accounts_paid > 0`)؛ cooldown جزئی/پنل قدیمی بدون شمارنده هشدار نمی‌دهد؛
  با سایر هشدارها جمع می‌شود (`tests/test_wave4_ops.py` +۱ تست).
- **تأیید زندهٔ بازیابی:** پس از انقضای cooldown (`10:01:45Z`)، Job `74a4da6b` در `10:06Z`
  `completed` در **۳۳٫۳s** با ۱ تصویر PNG (۶۱۷٬۵۰۸ بایت)، `thinking high verified=1`؛
  `completed` ۳۵۶؛ `unknown` ۱۰۴ تاریخی ثابت؛ `unresolved_unknown=0`؛ `rate_limited=6`؛
  cooldown حین ارسال رعایت شد و هیچ auto-retry نبود.
- **تست‌ها:** ۳۷ passed/۱ skipped در modules مرتبط؛ CI لینوکس ۵۲۴ passed/۱ skipped، coverage
  `86.36٪`؛ CI: **CI روی `ae3233c`: سبز** — هر سه job (`static`، `full-suite` لینوکس **524 passed, 1 skipped** با coverage **86.36٪**، `browser`) موفق (run `50273102345`).

---

## موج ۸.۳ — اکانت چند ورک‌اسپیس: بررسی همه، اضافه‌کردن فقط پولی‌ها (v0.22.0)

- **قاعده:** هر ورک‌اسپیس در chooser ثبت و پلنش از Settings خودش خوانده می‌شود؛ فقط **PAID**ها به‌صورت
  حساب مستقل (سشن/worker/پورت جدا) اضافه می‌شوند. Free/unknown هرگز اضافه/استفاده نمی‌شود؛ اگر personal
  Free باشد ردیفش خودکار حذف می‌شود و Business پولی می‌ماند.
- **پیاده‌سازی:** پچ `ninja:workspace-choose` (ثبت `workspaces.json`، انتخاب target با
  `CHATGPT_WORKSPACE`، blocker در نبود target)، مرحلهٔ `ninja:workspace-scan` (probe پلن هر ورک‌اسپیس با
  سوئیچ موقت `_account` و بازگرداندن آن)، `hub/workspaces.py` (طبقه‌بندی + ساخت idempotent حساب‌های
  پرداختی + کلون اعتبارنامه‌های DPAPI + audit بدون secret)، ستون‌های workspace در DB/API، یکتایی
  ایمیل/auto-login به ازای ورک‌اسپیس، `workspace_key` (`""` ≡ personal)، sync در `save_detected_plan`
  و پیش از حذف Free، و `CHATGPT_WORKSPACE` در `worker_env`.
- **تست‌ها:** `tests/test_workspaces.py` (۹ تست) + ۸ تست قدیمی workspace chooser + کل suite.
- **تأیید زنده:** هر دو ورک‌اسپیس این اکانت (Plus + Business) لاگین و اضافه شدند؛
  `accounts=2`, `accounts_paid=2`, `selftest 17/0/0`, `audit 11/1/0`. Business probe فعلاً با پیام مصرف
  provider (`rate_limited` در ۱۶s) مواجه شد — سهمیهٔ تصویر Personal تا 1:02 PM و Business تا 4:45 PM
  (وقت مرورگر) بازنشانی می‌شود؛ سشن/پلن/دسترسی سالم است.

---

## موج ۸.۸ — طبقه‌بندی قطعی `tier_limit` و `empty_turn`، رفع `unknown` بی‌مورد (v0.22.1)

- **کشف:** audit همهٔ `error_kind`های gateway علیه `CERTAIN_GATEWAY_FAILURE_KINDS`: `tier_limit`
  (503) و `empty_turn` (502) از قلم افتاده بودند → `unknown` + resolve دستی، در حالی که gateway
  خودش fallback/retry را انجام داده و تصویری تحویل نشده است.
- **رفع:** افزودن هر دو به `CERTAIN_GATEWAY_FAILURE_KINDS` با پیام «safe to re-submit» و بدون
  auto-retry/cooldown (برای `tier_limit` cooldown سراسری اشتباه است چون سرویس سالم است)؛
  fallback پیام برای gateway قدیمی. `rate_limit`/429 همچنان `rate_limited` + cooldown.
- **تست‌ها:** `tests/test_failure_classification.py` (+۳ تست)؛ ۲۱ passed در دو فایل مرتبط؛
  CI لینوکس ۵۳۶ passed/۱ skipped (coverage `86.09٪`). CI: **CI روی `dd32e8f`: سبز** — هر سه job (`static`، `full-suite` لینوکس **536 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50278582353`، 10:45:04Z).

---

## موج ۸.۹ — ساخت اتمیک sibling ورک‌اسپیس و پاک‌سازی حالت نیمه‌ساخته (v0.22.2)

- **شکاف:** در `sync_workspace_accounts` ردیف حساب پیش از نوشتن پوشه/اعتبارنامه insert می‌شد؛ خطای
  store → ردیف یتیم بدون credential (که اسکن بعدی آن را «موجود» می‌دید) و توقف کل حلقه.
- **رفع:** نوشتن credential/پوشه → سپس insert ردیف؛ خطا per-workspace با پاک‌کردن پوشهٔ نیمه‌ساخته و
  `continue`؛ audit/start worker فقط پس از موفقیت؛ retry پس از رفع خطا sibling را می‌سازد.
- **تست:** `tests/test_workspaces.py` (+۱ تست، ۱۰ passed در فایل)؛ CI لینوکس ۵۳۷ passed/۱ skipped،
  coverage `86.09٪`. CI: **CI روی `4137f09`: سبز** — هر سه job (`static`، `full-suite` لینوکس **537 passed, 1 skipped** با coverage **86.09٪**، `browser`) موفق (run `50280015281`، 10:53:37Z).

---

## موج ۸.۱۰ — Overlay با جوهر تطبیقی؛ رفع متن نامرئی روی پس‌زمینهٔ روشن (v0.22.5)

- **کشف زنده:** Job `4df70721` (پوستر سفید + متن فارسی) `completed` شد و overlay اجرا شد، اما متن
  ثابت سفید روی سفید **نامرئی** بود: diff تصویر اصلی/نهایی max ۲/۲۵۵ و ۰ پیکسل تغییر قابل‌مشاهده.
  `quality_verdict=skipped` مسیر Overlay+Quality را زنده تأیید کرد.
- **رفع:** `render()` رنگ جوهر را per-band از میانگین luminance تصویر اصلی انتخاب می‌کند (تیره روی
  روشن، سفید روی تیره)؛ deterministic؛ fallback میانگین کل تصویر.
- **اثبات:** روی همان `original-1.bin` واقعی، diff از max ۲ به max ۲۳۸ و ۶۳٬۸۳۶ پیکسل تغییر رسید؛
  extrema تصویر ترکیبی `(17, 255)`. چهار تست جدید (`tests/test_text_overlay_contrast.py`)؛ ۷۲ passed
  در تست‌های مرتبط؛ CI لینوکس ۵۴۱ passed/۱ skipped، coverage `86.06٪`. CI: **CI روی `0d0ae69`: سبز** — هر سه job (`static`، `full-suite` لینوکس **541 passed, 1 skipped** با coverage **86.06٪**، `browser`) موفق (run `50287551524`، 11:40:59Z).

---

## موج ۸.۱۱ — Overlay روی تصاویر شلوغ: نمونه‌گیری از مستطیل متن + حاشیهٔ خودکار (v0.22.7)

- **شکاف روی v0.22.5:** جوهر از میانگین کل باند انتخاب می‌شد؛ سوژهٔ تیره وسط پوستر روشن یا
  پس‌زمینهٔ شلوغ می‌توانست متن را ناخوانا کند.
- **رفع:** `_text_ink(image, rect)` از روشنایی/انحراف معیار **مستطیل واقعی glyphها** استفاده می‌کند
  (آستانه ۱۳۶: تیره/سفید) و برای مستطیل شلوغ (stddev ≥ ۳۵) حاشیهٔ ۲px در رنگ مخالف می‌کشد؛ باند تخت
  بی‌حاشیه؛ deterministic و fail-safe.
- **تست‌ها:** `tests/test_text_overlay_busy.py` (+۳ تست)؛ overlay/quality ۴۳ passed؛ روی تصویر واقعی
  `original-1.bin`: diff max ۲۳۸، ۶۳٬۸۲۵ پیکسل، extrema `(17,255)`.
- **انتشار:** CI لینوکس ۵۴۴ passed/۱ skipped، coverage `86.05٪`؛ CI: **CI روی `62b4e17`: سبز** — هر سه job (`static`، `full-suite` لینوکس **546 passed, 1 skipped** با coverage **86.05٪**، `browser`) موفق (run `50293565465`، 12:19:35Z).
---

## موج ۸.۱۰ — یک لاگین برای همهٔ ورک‌اسپیس‌های پولی، ذخیرهٔ snapshot سشن (v0.23.0)

- **قبل:** هر sibling ورک‌اسپیس یک لاگین کامل جدا (ایمیل/رمز/TOTP/chooser) می‌زد؛ زمان ساخت دو سشن
  حدود دو برابر و هر بار ریسک چالش لاگین داشت.
- **بعد:** auto-login منبع در همان مرحلهٔ `workspace-scan` با UUID دقیق هر ورک‌اسپیس یک‌بار سوییچ
  می‌کند، پلن هرکدام را از Settings می‌خواند و فقط برای ورک‌اسپیس تأییدشدهٔ **PAID** همان storage state
  را در `gateway/auth/workspaces/<key>.json` (0600) ذخیره می‌کند. Free/unknown snapshot ندارد و
  snapshotهای قدیمی آن prune می‌شوند.
- **Hub:** `workspaces.py` snapshot را validate می‌کند (کوکی `_account` = UUID دقیق؛ Personal: UUID یا
  `personal`)، در ساخت sibling جدید یا ترمیم sibling متوقف بدون session آن را روی `session.json`
  می‌نشاند؛ worker بدون لاگین دوم start می‌شود. worker در حال اجرا هرگز بازنویسی نمی‌شود.
- **باگ زنده و رفع:** استفاده از alias `_account=personal` در سوییچ اسکن باعث شد Settings پلن
  Personal را `Business` برگرداند و پلن منبع اشتباه ذخیره شود؛ با UUID دقیق chooser
  (`ninja:workspace-session-snapshot-v2` + اجباری‌شدن مارکر برای upgrade) رفع و زنده تأیید شد
  (Personal → Plus، Business → Business).
- **scan بهینه:** یک صفحهٔ موقت بازاستفاده + polling برای `Plan …` (به‌جای sleep ثابت ۴٫۵s)؛ اسکن زندهٔ
  دو ورک‌اسپیس ۱۰٫۵–۱۸٫۴s. پچ upgrade-aware همهٔ بلوک‌های قدیمی (از جمله scan تکراری) را حذف و asset جدید
  را یک‌بار درج می‌کند.
- **تأیید زنده:** یک `Starting headless login` فقط برای منبع؛ snapshotها برای Business و Personal؛
  Business از snapshot در `+17.4s` بدون auto-login متصل شد؛ Personal در `+72.6s`؛ کل `110s` (قبلاً
  لاگین دوم sibling ~۸۸s اضافه داشت). `accounts=2`, `accounts_paid=2`، هر دو
  `online/connected/verified`؛ `accounts_cooldown=2` (quota مستقل provider تا 13:15Z).
- **تست‌ها:** `tests/test_workspaces.py` (۱۲ تست) شامل: snapshot فقط paid، حذف snapshotهای
  Free/stale، رد کوکی اشتباه، ترمیم sibling متوقف، عدم بازنویسی worker فعال، پذیرش UUID/alias
  Personal و upgrade حذف scan تکراری؛ total محلی 545 passed/2 skipped، coverage `86.84%`.
  CI لینوکس پس از push.
