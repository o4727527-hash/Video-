# SETUP_INSTRUCTIONS.md — رسالة لكلود: تثبيت Video Factory

## رسالة لكلود — تثبيت Video Factory

مرحباً Claude،

هذا أرشيف ZIP فيه المشروع الكامل "Video Factory" — نظام أتمتة إنتاج
فيديوهات YouTube على GitHub Actions + النشر عبر Make.com.

- المستودع: https://github.com/o4727527-hash/Video-
- Branch: `main` | Type: Public

### الخطوة 1: فك الضغط

فك `video-factory-full.zip`.

### الخطوة 2: الرفع

انسخ كل الملفات لجذر المستودع (root). حافظ على البنية:

```
.github/  scripts/  scripts/utils/  config/prompts/  config/prompts/examples/
assets/  docs/  tests/  output/.gitkeep  data/.gitkeep  reports/.gitkeep
```

لا تنسى الملفات الجذرية المخفية: `.gitignore` و `.env.example`.

### الخطوة 3: Commit

```
🎉 Video Factory v1.0.0 — full pipeline
```

### الخطوة 4: Secrets (Settings → Secrets → Actions)

| Secret | المصدر |
|---|---|
| `OPENROUTER_API_KEY` | openrouter.ai/keys |
| `GROQ_API_KEY` | console.groq.com/keys |
| `GH_MODELS_TOKEN` | GitHub PAT (بصلاحية `models:read`) |
| `GH_PAT` | GitHub PAT (صلاحيات `repo` + `workflow`) |
| `MAKE_WEBHOOK_URL` | رابط سيناريو Make.com |
| `NOTIFY_EMAIL` | إيميلك |
| `GMAIL_APP_PASSWORD` | Gmail App Password |

### الخطوة 5: Variables

| Variable | القيمة |
|---|---|
| `DRY_RUN` | `true` |
| `MUSIC_VOLUME` | `0.30` |
| `VIDEO_LONG_BITRATE` | `6M` |
| `VIDEO_REELS_BITRATE` | `8M` |

### الخطوة 6: Assets (مهم)

حمّل الملفات ثنائية يدوياً وضعها داخل `assets/`:

- `soundfonts/FluidR3_GM.sf2` (من musical-artifacts.com)
- `fonts/BebasNeue-Regular.ttf` (من Google Fonts)
- `fonts/Oswald-Regular.ttf` (من Google Fonts)
- `logo.png` (لوجو القناة أو استخدم الـ placeholder المرفق)

### الخطوة 7: اختبار

1. افتح Actions → "Long Video Factory" → Run workflow.
2. انتظر 20–40 دقيقة.
3. تحقق من ظهور `output/YYYY-MM-DD/topic.json` و `run.json` بحالة `success`.

### الخطوة 8: Production

من Settings → Variables غيّر `DRY_RUN = false`.
سيبدأ التشغيل الأوتوماتيكي كل يوم الساعة 6:00 PM EST.

### الخطوة 9: Make.com

اقرأ `docs/setup.md` — فيه خطوات إنشاء webhook واستقبال الفيديو ورفعه
على YouTube.

### ملاحظات

- `DRY_RUN=true` = لا يُنشر أي شيء، فقط توليد محلي وتجريبي.
- Manim يأخذ 5–10 دقائق أثناء الـ render.
- في حال غاب الـ soundfont أو fluidsynth، النظام يستخدم موسيقى صامتة
  كـ fallback ولا يتوقف.
- المستخدم عربي — رد عليه بالعربية.
