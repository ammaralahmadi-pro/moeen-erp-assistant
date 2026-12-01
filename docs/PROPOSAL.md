# مقترح المشروع النهائي: "مُعين" مساعد ذكي لنظام ERP

**المتدرب:** عمار بن لافي الأحمدي · **الدورة:** AE-203 بناء أنظمة وكلاء الذكاء الاصطناعي · **نوع الحالة:** حالة خاصة (own case)

## الوصف (فقرة للعرض على المدربة)

"مُعين" مساعد ذكي ثنائي اللغة (عربي وإنجليزي) يجلس فوق نظام ERP لشركة وهمية اسمها **"شركة رواسي للتجارة"**،
ويستقبل طلبات الموظفين بلغتهم الطبيعية في ثماني وحدات: طلبات الشراء، والفواتير، والموارد البشرية، ومطالبات
المصروفات، والدعم الفني، والاجتماعات، والمهام، والصادر والوارد. يحوّل كل رسالة إلى **كائن مهيكل** (Pydantic) يحدد
الوحدة والحقول مع التحقق والإصلاح مرتين ثم طابور بشري، ثم ينفذ **workflow ثابت بالكود** لكل وحدة يستدعي أدوات ERP
اصطناعية (الميزانية، أوامر الشراء، أرصدة الإجازات، التذاكر، القاعات...) بوسائط مُتحقق منها وأخطاء ومهلة زمنية.
**القرارات تُتخذ بالكود لا بالنموذج**: مصفوفة صلاحيات الاعتماد، والمطابقة الثلاثية للفواتير، وأهلية الإجازة، وسقوف
المصروفات. ويجيب عن أسئلة السياسات من **لائحة داخلية اصطناعية ثنائية اللغة** مع استشهاد يتحقق منه الكود (موجود،
مُرسَل، ساري، يدعم الإجابة) وامتناع عن الإجابة بحد مقاس. ويخفي البيانات الشخصية (الهوية، الآيبان، الجوال) قبل
النموذج والسجل، ويكشف التعليمات المدسوسة في الفواتير والخطابات الواردة.

## البيانات

كل البيانات **اصطناعية** ومصنوعة لهذا المشروع على نمط بيانات "درب"، ولا تحوي أي بيانات شخصية أو سرية حقيقية:
لائحة داخلية بالعربي والإنجليزي (قسم لكل قاعدة، مع صفحة ملغاة وصفحة فيها تعليمة مدسوسة)، وملف ERP (موظفون،
مراكز تكلفة وميزانيات، موردون، أوامر شراء واستلامات، أرصدة إجازات، قاعات)، ورسائل موظفين بالعربي والإنجليزي
والعامية.

## التقييم

مجموعة تقييم من 48 حالة على الأقل (استخراج، استخدام أدوات، قرارات بالكود محسوبة يدوياً، أسئلة لائحة، أسئلة بلا
جواب، وحالات أمان)، مع سجل `runs.jsonl` وتشغيلتين مقاستين قبل وبعد تغيير واحد، وتكلفة كل 1,000 طلب.

---

# Capstone proposal: "Moeen", an AI assistant for an ERP system (English)

Moeen is a bilingual (Arabic/English) assistant on top of the ERP of a fictional company, **Rawasi Trading Co.** It
takes employees' requests in eight modules (purchase requests, invoices, HR leave, expense claims, IT support,
meetings, tasks, incoming/outgoing correspondence), turns each into a validated typed object (repair twice, then a
human queue), and runs a fixed per-module workflow over synthetic ERP tools with validated arguments, errors and
timeouts. Decisions are made by code, never the model: the approval matrix, three-way invoice matching, leave
eligibility and expense caps. Policy questions are answered from a synthetic bilingual handbook with citations checked
by code and a measured abstention threshold. Personal data (national ID, IBAN, phone) is masked before the model and
the log, and instructions planted in invoices or letters are flagged. All data is synthetic.
