# اندازه‌گیری‌ها و ظرفیت واقعی — Ninja Image Hub

این سند فقط **اعداد اندازه‌گیری‌شده** را ثبت می‌کند. هیچ عدد برآوردی، شبیه‌سازی‌شده یا
حاصل از mock در اینجا به‌عنوان ظرفیت provider نوشته نمی‌شود. تست‌های repository از
gateway ساختگی استفاده می‌کنند و «ظرفیت واقعی» نیستند.

## قواعد ثبت

1. هر اندازه‌گیری با دستور، تاریخ UTC، نسخهٔ پنل، تعداد اکانت، پلن و سهمیهٔ مصرف‌شده ثبت می‌شود.
2. خروجی JSON فایل `scripts/capacity_report.py --out` ذخیره می‌شود
   (پیشنهاد: `docs/measurements/capacity-YYYYMMDD-HHMM.json`).
3. تا زمانی که اندازه‌گیری ۱۰ اکانت واقعی انجام نشده، هیچ ادعای ظرفیت ۱۰ اکانت مجاز نیست.

## روش اندازه‌گیری ۱۰ اکانت (روی سرور)

```bash
# 1) همهٔ ۱۰ اکانت باید online/connected باشند (session تازه، پلن مشخص)
python scripts/capacity_report.py --password "$ADMIN_PASSWORD" \
  --submit --yes --accounts 10 --jobs-per-account 1 --n 1 \
  --timeout 3600 --interval 3 \
  --json --out docs/measurements/capacity-$(date -u +%Y%m%d-%H%M).json
```

برای اندازه‌گیری batch (n>1) همان دستور با `--n 4` تکرار می‌شود؛ سهمیهٔ واقعی مصرف می‌شود.

### فیلدهای اجباری گزارش

| فیلد | چرا |
|---|---|
| `wall` | زمان کل تا تسویهٔ همهٔ Jobها |
| `queue_wait_p50_sec` / `p95` | اثر صف و fairness، نه سرعت مدل |
| `generation_p50_sec` / `p95` | زمان واقعی تولید هر Job |
| `images` و `sustained images/h` | خروجی واقعی، نه تعداد درخواست |
| `status counts` | failed/unknown/rate_limited — کیفیت، نه فقط سرعت |
| `effort_below_requested_24h` | آیا High واقعاً اعمال شده |
| `worker RAM` | هزینهٔ هر worker برای برنامه‌ریزی ۱۰ اکانت |
| ثانیه/تاریخ/نسخه/پلن | تکرارپذیری |

## ثبت فعلی (Baseline — نه ۱۰ اکانت)

این عدد **ظرفیت ۱۰ اکانت نیست**؛ فقط عکس فوری محیط توسعه است.

| مورد | مقدار |
|---|---|
| تاریخ | 2026-11-12 (UTC) |
| نسخه | 0.15.0 |
| اکانت‌ها | ۲ (Main: online/connected، دوم: stopped/unknown) |
| workerهای در حال اجرا | ۱ |
| RAM worker | ~۱۵۳۴.۷ MB برای Main |
| limits | `max_running_accounts=2` · `global_max_inflight=4` · `max_batch_images=4` · tabs=3 |
| صف | ۰ queued · ۱ running (در لحظهٔ snapshot) |
| unresolved unknown | ۱۷ (از تلاش‌های قبلی، نیازمند resolve) |
| disk free | ۶۵۳۰ MB · disk_low=false |
| effort downgrade 24h | ۰ · mixed ۰ |
| JSON | `docs/measurements/capacity-20261112-local.json` |

## Soak 48 ساعته

```bash
python scripts/soak.py --password "$ADMIN_PASSWORD" --hours 48 --interval 900 \
  --out logs/soak-48h.csv --summary logs/soak-48h.json \
  --submit --yes --jobs 3        # اختیاری: حداکثر ۳ Job واقعی
```

- پیش‌فرض بدون Job واقعی است (فقط health/session/queue) تا سهمیه مصرف نشود.
- `login_issue` فقط برای workerهای **online** که session آن‌ها connected نیست ثبت می‌شود؛
  اکانت stopped هشدار کاذب نمی‌سازد.
- معیار پذیرش: ۴۸ ساعت بدون login دستی، یا مستند دقیق زمان انقضا و بازیابی.

## وضعیت واقعی فعلی (صادقانه)

| ادعا | وضعیت |
|---|---|
| ۱۰ اکانت / ۱۰ تولید هم‌زمان | **اندازه‌گیری نشده** — نیازمند ۱۰ اکانت واقعی و سهمیه |
| ۲۴–۴۸h auto-login | **اندازه‌گیری نشده** — `scripts/soak.py` آماده است |
| ظرفیت sustained images/h | **ندارد** — فقط بعد از اجرای بالا ثبت شود |
| رفتار High effort در پلن‌های مختلف | فقط از echo گیت‌وی تست شده؛ نه همهٔ پلن‌ها |

## ثبت کوتاه soak در v0.18.0 (۱۳۹۵/۰۹/۲۶ — 2026-12-17 UTC)

اجرای کوتاهِ فقط-پایش (بدون submit، بدون ادعای ظرفیت) برای صحت ابزار و پنل:

```bash
python scripts/soak.py --password ... --cycles 2 --interval 2 --out D:\\AAA\\tmp\\soak.csv --summary D:\\AAA\\tmp\\soak.json
```
- ۲ سیکل، `reachable=2`، `availability_percent=100.0`، `workers=2`, `queued=9`, `unknown=111`، `submitted_jobs=0`.
- `login_issue_cycles=2`: در لحظهٔ ثبت، نشست هیچ‌کدام از دو workerِ online در گِیج `connected` نبود (Main نشستش منقضی است و auto-login ذخیره‌شده ندارد؛ Deen در حال بازیابی خودکار بود). این یک یافتهٔ محیطی/اپراتوری است، نه ظرفیت.
- **soak بلندمدت ۲۴–۴۸ ساعته و ۱۰ اکانت واقعی هنوز اجرا نشده است.** ابزار `scripts/soak.py` و `deploy/ninja-soak.service` آماده‌اند؛ عدد بالا فقط smoke ابزار است و نباید به‌عنوان ظرفیت provider نقل شود.
- یادآوری میزبان توسعه: درایو `C:` پر است و تست‌ها با `TEMP/TMP` روی `D:` اجرا شدند؛ RAM آزاد در زمان تست ~۰٫۳–۲٫۲GB بود.

## ثبت soak ۲۴ ساعته — v0.21.0/0.21.1 (در حال اجرا؛ 2026-12-18)

اجرای detached با بودجهٔ ۳ Job واقعی (بدون submit اضافه) روی تنها اکانت Plus فعال:

```bash
python scripts/soak.py --password ... --hours 24 --interval 300 --submit --yes --jobs 3 \
  --out data/soak/soak.csv --summary data/soak/summary.json
python scripts/soak.py --analyze data/soak/soak.csv --interval 300   # analysis (no panel/password)
```

**میان‌دوره تا `2026-12-18T07:31:25Z`** (شروع `2026-12-17T23:15:40Z`؛ پایان برنامه‌ریزی‌شده
`2026-12-18T23:15:40Z`):

- ۳۹ چرخه؛ **۱۰۰٪ reachable** (۰ unreachable)؛ ۰ `login_issue`؛ ۰ `disk_low`؛ `max_unknown=0`؛
  `max_effort_below=5`؛ ۳ probe Job (`f6ea173f`، `85a3e54e`، `f0535257`) همگی `completed` با ۱ تصویر.
- ۸ چرخه worker آنلاین/متصل و ۳۱ چرخه on-demand idle (idle reaper ۲۰ دقیقه‌ای) — رفتار مورد انتظار.
- **gap خواب میزبان: ۳۱۰٫۴ دقیقه** از `00:21:01Z` تا `05:31:23Z` (سوسپند/خواب دستگاه). پنجرهٔ دیواری
  ۸٫۲۶ ساعت بود ولی پوشش مؤثر فقط **۳٫۰۹ ساعت (۳۷٫۳۹٪)** و cycle coverage **۳۹٪** (۳۹ از ۱۰۰ چرخهٔ
  مورد انتظار). این gap در CSV قدیمی فقط از اختلاف timestampها قابل کشف بود؛ از v0.21.1 اجرای زنده
  `gap_s=` را در `note` ثبت و `--analyze` gap/effective_hours را گزارش می‌کند.
- **این اعداد ظرفیت provider نیستند** و پنجرهٔ ۲۴h هنوز کامل نشده؛ پس از `23:15:40Z` تحلیل نهایی با
  `--analyze` ثبت شود. اگر دستگاه در طول شب چند بار بخوابد، «۲۴h دیواری» با پوشش مؤثر کمتر باید گزارش
  شود (یا برای soak واقعی، سوسپند میزبان غیرفعال شود).

**به‌روزرسانی `2026-12-18T08:13Z`:** ۴۷ چرخه، ۴۷ reachable، ۰ unreachable؛ ۱ `login_issue` گذرا در
`08:06:32Z` (warm-up پس از restart پنل: worker آنلاین ولی session هنوز unverified؛ ردیف بعدی
`08:11:37Z` نسخه `0.21.2` دوباره `connected=1/1`). تنها gap همان خواب میزبان ۳۱۰٫۴ دقیقه‌ای است؛
`effective_hours=3.76` از پنجرهٔ ~۸٫۹h تا این لحظه. soak همچنان در حال اجراست.
