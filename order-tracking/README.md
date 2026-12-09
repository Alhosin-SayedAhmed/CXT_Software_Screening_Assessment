# موقع تتبع الطلبات (مراحل التصنيع)

موقع صغير منفصل عن متجرك على **EasyOrders**، وبيترفع **ببلاش**:

- **صفحة العميل** (`/`): العميل بيكتب رقم الطلب ويشوف طلبه في أنهي مرحلة (تم الاستلام ← جاري التجهيز ← جاري التصنيع ← فحص الجودة ← تم الانتهاء ← جاري الشحن ← تم التوصيل)، بأيقونات متحركة.
- **لينك مباشر لكل طلب** (`/track/10234`): تبعته للعميل على واتساب ويفتح على طلبه علطول.
- **لوحة التحكم** (`/admin`): بتدخلها بإيميل وباسورد. فيها بتضيف الطلبات وتغيّر المرحلة، وتبعت للعميل لينك التتبع على واتساب بضغطة.
- **الطلبات بتيجي أوتوماتيك من EasyOrders**: كل طلب جديد على متجرك بيظهر في لوحة التحكم لوحده، ولما تشحنه أو يتسلّم على EasyOrders، المرحلة بتتحدّث لوحدها.
- **الداتا كلها على Supabase**: لو عدّلت حاجة من Supabase نفسه، صفحة العميل بتتحدّث لوحدها خلال 20 ثانية، ولوحة التحكم خلال 30 ثانية.

> من باب الخصوصية، العميل مش بيشوف اسم ولا رقم موبايل. اللي بيظهر له بس: رقم الطلب، والمنتج، والمرحلة، وتواريخ المراحل، والملاحظة.

---

## 1) الأدوات (كلها مجانية)

| الجزء | الأداة | التكلفة |
|---|---|---|
| الواجهة | HTML + CSS + JavaScript (ملفات جاهزة في فولدر `public`) | — |
| الداتابيس وتسجيل الدخول | **Supabase** | مجاني |
| الاستضافة | **Cloudflare Pages** | مجاني، ومسموح بيه للاستخدام التجاري |
| الدومين | `track.zerocut.shop` (دومين فرعي من الدومين اللي انت شاريه) | مجاني |
| الكود | **GitHub** | مجاني |

**مفيش سيرفر خالص.** الصفحات بتكلّم Supabase مباشرة، والحماية متطبّقة جوه الداتابيس نفسها. علشان كده الموقع مش "بينام" زي الاستضافات المجانية التانية، وبيفتح بسرعة على طول.

---

## 2) تجهيز Supabase (مرة واحدة)

### أ) اعمل المشروع
1. ادخل على https://supabase.com واعمل حساب، وبعدين **New project**.
2. اختار **Region** قريب منك، زي **Frankfurt (eu-central-1)**.

### ب) اعمل الجداول
**SQL Editor** ← **New query** ← الصق محتوى ملف `supabase/schema.sql` كله ← **Run**.

> لو كنت شغّلته قبل كده، شغّله تاني بعد أي تحديث. الملف آمن، ومش بيمسح أي بيانات.

### ج) اعمل حساب الأدمن
1. **Authentication ← Users ← Add user ← Create new user**
   اكتب إيميلك وباسورد قوي، وفعّل **Auto Confirm User**.
2. ارجع لـ **SQL Editor** وشغّل السطر ده، بعد ما تكتب إيميلك مكان `you@example.com`:
   ```sql
   insert into public.admins (user_id) select id from auth.users where email = 'you@example.com';
   ```
3. **اقفل التسجيل الجديد** عشان محدش يعمل حساب لنفسه:
   **Authentication ← Sign In / Providers** ← اقفل **Allow new users to sign up**.
   حتى لو نسيت تقفله، اللي هيعمل حساب جديد مش هيقدر يشوف أي طلب، لأنه مش في جدول `admins`.

### د) هات بيانات الاتصال
**Project Settings ← API Keys** (أو **Data API**). هتحتاج حاجتين:
- **Project URL**: شبه `https://abcdefgh.supabase.co`
- **المفتاح العام**: يا إما **Publishable key** (بيبدأ بـ `sb_publishable_`)، يا إما **anon public** من تبويب Legacy API Keys.

حطهم في ملف **`public/config.js`**:
```js
SUPABASE_URL: 'https://abcdefgh.supabase.co',
SUPABASE_KEY: 'sb_publishable_xxxxxxxx',
STORE_NAME: 'ZeroCut',
STORE_URL: 'https://www.zerocut.shop',
```

> ⚠️ المفتاح العام ده معمول عشان يتحط في الموقع، فعادي يبقى ظاهر. **أوعى تحط مفتاح `service_role` أو `secret`** في الموقع أبداً.

---

## 3) رفعه على الإنترنت ببلاش (Cloudflare Pages)

1. ارفع الكود على **GitHub** (الفولدر ده موجود بالفعل في الريبو بتاعك)، بعد ما تعدّل `public/config.js`.
2. ادخل على https://dash.cloudflare.com واعمل حساب مجاني.
3. **Workers & Pages ← Create ← Pages ← Connect to Git**، واختار الريبو.
   لو الصفحة فتحتلك على Workers، دوّر على لينك **Pages** في نفس الصفحة.
4. في إعدادات البناء:
   | الخانة | القيمة |
   |---|---|
   | Production branch | الفرع اللي فيه الكود |
   | Framework preset | **None** |
   | Build command | سيبها **فاضية** |
   | Build output directory | `order-tracking/public` |
5. **Save and Deploy**. بعد دقيقة هيبقى عندك لينك شغال، زي `https://اسم-مشروعك.pages.dev`.

من هنا ورايح، أي تعديل ترفعه على GitHub بيتنشر على الموقع لوحده.

> **أسهل بديل:** **Netlify Drop** على https://app.netlify.com/drop. اسحب فولدر `public` وارميه في الصفحة، والموقع يبقى أونلاين علطول. ده مجاني برضه، وبيدعم ربط الدومين.

---

## 4) ربط الدومين

### دومينك: `zerocut.shop` ← موقع التتبع على `track.zerocut.shop`

متجرك على EasyOrders هيفضل على `www.zerocut.shop` زي ما هو، وموقع التتبع هيبقى على **`https://track.zerocut.shop`**. ده مجاني لأن الدومين بتاعك أصلاً.

> ليه مش `zerocut.shop/track`؟ لأن المتجر نفسه مستضاف عند EasyOrders، ومحدش يقدر يضيف صفحات جوه موقعهم غيرهم. علشان كده بنستخدم **دومين فرعي** (`track.`)، وبنحط لينك ليه في المتجر.

1. في Cloudflare Pages: مشروعك ← **Custom domains ← Set up a custom domain** ← اكتب `track.zerocut.shop`.
2. Cloudflare هيطلب منك تضيف سجل **CNAME**. ادخل لوحة الـ DNS في **المكان اللي اشتريت منه `zerocut.shop`** وضيف:
   | Type | Name/Host | Value |
   |---|---|---|
   | CNAME | `track` | `اسم-مشروعك.pages.dev` (Cloudflare هيقولك القيمة بالظبط) |
3. استنى من دقايق لكام ساعة، وبعدين افتح `https://track.zerocut.shop`. شهادة HTTPS بتتعمل لوحدها ببلاش.

> ⚠️ **متلمسش السجلات الموجودة** (بتاعة `www` و`@`) اللي EasyOrders طلبتها لمتجرك، وإلا المتجر يقع. انت بس بتضيف سجل **جديد** اسمه `track`.
> لو مش عارف الدومين متسجّل فين، أو لو اشتريته من EasyOrders نفسها ومش لاقي لوحة DNS، كلّم دعم EasyOrders واطلب منهم يضيفوا سجل CNAME لـ `track`.

### لو معندكش دومين
- استخدم اللينك المجاني `https://اسم-مشروعك.pages.dev`، وده شغال عادي وعليه HTTPS.
- **الدومين نفسه مش بيبقى ببلاش.** دومين `.com` بيتكلف حوالي 10 دولار في السنة، والمواقع اللي كانت بتدّي دومينات مجانية مبقتش موثوقة.

---

## 5) ربطه بمتجر EasyOrders (zerocut.shop)

### أ) لينك "تتبع طلبك" في المتجر
من لوحة EasyOrders، ضيف في **القائمة (Menu)** أو **الفوتر** لينك اسمه **"تتبع طلبك"** يودّي على:
```
https://track.zerocut.shop
```
العميل يدوس عليه، يكتب رقم طلبه، ويشوف المرحلة. ولو بتبعت رسالة تأكيد على واتساب، ضيف فيها:
`تقدر تتابع طلبك من هنا: https://track.zerocut.shop/track/رقم_الطلب`

### ب) الطلبات تيجي أوتوماتيك (من غير ما تكتب حاجة)

كل ما طلب جديد ييجي على EasyOrders، بيتضاف لوحده في لوحة التحكم بمرحلة "تم استلام الطلب"، ومعاه اسم العميل والموبايل والمنتجات. وانت بس بتحرّك مرحلة التصنيع.

**1) اعمل الدالة في Supabase (Edge Function):**
1. **Edge Functions ← Deploy a new function ← Via Editor**
2. اسم الدالة: **`easyorders-webhook`** (لازم بالظبط كده)
3. امسح الكود اللي موجود، والصق محتوى ملف `supabase/functions/easyorders-webhook/index.ts` كله ← **Deploy**
4. ادخل على الدالة ← **Details** (أو Settings) ← **اقفل "Verify JWT" / "Enforce JWT verification"** ← Save.
   ⚠️ الخطوة دي مهمة، لأن EasyOrders مش بتبعت مفتاح Supabase، فلو سبتها مفتوحة كل الطلبات هتترفض.
5. انسخ لينك الدالة، هيبقى شبه:
   ```
   https://abcdefgh.supabase.co/functions/v1/easyorders-webhook
   ```

**2) اعمل الـ Webhook في EasyOrders:**
1. لوحة البائع في EasyOrders ← **Public API ← Webhooks** ← اعمل webhook جديد.
2. حط لينك الدالة اللي نسخته.
3. EasyOrders هتديك **Secret key**. انسخه.

**3) حط الـ Secret في Supabase:**
**Edge Functions ← Secrets** (أو Manage secrets) ← Add new secret:
| Name | Value |
|---|---|
| `EASYORDERS_WEBHOOK_SECRET` | الـ Secret اللي EasyOrders اديتهولك |

**4) جرّب:** اعمل طلب تجريبي على `www.zerocut.shop`. خلال ثواني المفروض يظهر في لوحة التحكم وجنبه علامة **EasyOrders**.

> لو فتحت لينك الدالة في المتصفح وظهرلك `EasyOrders webhook is running`، يبقى الدالة شغالة.

**الحالة في EasyOrders ← المرحلة عندنا:** لما تغيّر حالة الطلب في EasyOrders، المرحلة هنا بتتحرك حسب جدول **`easyorders_status_map`** في Supabase:

| حالة EasyOrders | المرحلة عندنا |
|---|---|
| `shipped`, `shipping`, `in_delivery`, `out_for_delivery`, `with_delivery_company` | جاري الشحن |
| `delivered`, `completed` | تم التوصيل |
| `canceled`, `cancelled` | **ملغي** (المرحلة بتفضل زي ما هي) |

أي حالة تانية (زي `pending` أو `confirmed`) **مش بتغيّر المرحلة**، لأن مراحل التصنيع انت اللي بتحركها. والمرحلة **عمرها ما بترجع لورا**. تقدر تزوّد حالات في الجدول ده من Table Editor.

**لو الطلب ماظهرش أو ظهر برقم غريب:**
- افتح جدول **`easyorders_webhook_log`** في Table Editor. فيه كل رسالة EasyOrders بعتتها، ومعاها اللي حصل فيها (`result`).
- ⚠️ **الرقم اللي بيظهر:** توثيق EasyOrders مش واضح في أنهي رقم العميل بيشوفه. لو الرسالة فيها رقم قصير (`short_id` أو `order_number`) بنستخدمه، ولو مفيش بنستخدم الـ `id` الطويل. **العميل يقدر يتتبع بأي واحد فيهم.** لو بعد أول طلب حقيقي الرقم طلع طويل ومش هو اللي العميل بيشوفه، ابعتلي صف من جدول `easyorders_webhook_log` (عمود `payload`) وأظبطه على الحقل الصح.
- لو الـ `result` فاضي والجدول مفيهوش حاجة خالص، يبقى الرسالة ماوصلتش. اتأكد من خطوة **Verify JWT** ومن الـ Secret.

### ج) الشغل اليومي
1. يجيلك طلب على EasyOrders ← **يظهر لوحده** في `/admin`.
2. كل ما الطلب يتنقل لمرحلة تصنيع، غيّرها من القائمة.
3. لما تشحنه من EasyOrders ← المرحلة تبقى "جاري الشحن" لوحدها.
4. زرار **واتساب** بيفتح رسالة جاهزة للعميل فيها اللينك.

> الطلبات اللي بتضيفها بإيدك لسه شغالة عادي. ولو ضفت طلب بإيدك وبعدين جه نفس الرقم من EasyOrders، مش هيتكرر، هيترَبط بنفس الطلب.

### د) الطلبات الملغية
- **من EasyOrders:** لو لغيت الطلب هناك، بيتلغي هنا لوحده. ولو رجّعته (غيّرت حالته من ملغي لأي حالة تانية)، بيرجع هنا لنفس مرحلته.
- **من لوحة التحكم:** زرار **إلغاء الطلب** جنب كل طلب، وزرار **رجّع الطلب** للملغي.
- الطلب الملغي عليه علامة **ملغي**، ومرحلته متقفلة لحد ما ترجّعه، وليه زرار فلتر لوحده فوق القائمة.
- **العميل** بيشوف "تم إلغاء الطلب" بالأحمر وتاريخ الإلغاء.
- لو EasyOrders بتسمّي الإلغاء باسم تاني، زوّده في جدول `easyorders_status_map` وعلّم على `cancels`.

### هـ) رسالة واتساب أوتوماتيك للعميل (اختياري، بفلوس)
لما طلب جديد يوصل من EasyOrders، العميل بيوصله على واتساب:

> أهلاً محمد، شكراً لطلبك من ZeroCut 🔋
> رقم طلبك: 10234
> المنتجات: باور بانك 20000 ×2
>
> تقدر تتابع طلبك خطوة بخطوة من هنا:
> https://track.zerocut.shop/track/10234

ده شغال بـ **WhatsApp Cloud API** الرسمي من Meta. الكود جاهز ومقفول لحد ما تحط البيانات تحت.

**التكلفة (تقريبية، اتأكد من صفحة الأسعار في Meta):** حوالي **0.0036 دولار للرسالة** في مصر (رسالة "Utility")، يعني تقريباً **20 قرش للرسالة**. 100 طلب في الشهر ≈ 0.36 دولار، و1000 طلب ≈ 3.6 دولار. محتاج تضيف كارت (Visa/Mastercard) في حساب Meta.

**الخطوات:**
1. **رقم موبايل للمتجر:** رقم مش متسجّل على تطبيق واتساب أو واتساب بيزنس دلوقتي (أو امسح حساب واتساب منه الأول). هيوصله كود تفعيل SMS أو مكالمة.
2. **حساب بيزنس:** ادخل على https://business.facebook.com واعمل **Business portfolio** باسم المتجر.
3. **التطبيق:** https://developers.facebook.com ← **My Apps** ← **Create App** ← اختار استخدام **WhatsApp** (Connect with customers through WhatsApp) ← اربطه بالـ Business portfolio.
4. **الرقم:** في التطبيق ← **WhatsApp ← API Setup** ← **Add phone number** ← دخّل الرقم وفعّله. انسخ الـ **Phone number ID** اللي بيظهر.
5. **الدفع:** https://business.facebook.com/wa/manage ← **Payment settings** ← ضيف الكارت.
6. **القالب:** في WhatsApp Manager ← **Message templates** ← **Create template**:
   - Category: **Utility**
   - Name: `order_tracking`
   - Language: **Arabic**
   - Body (انسخه زي ما هو):
     ```
     أهلاً {{1}}، شكراً لطلبك من ZeroCut 🔋
     رقم طلبك: {{2}}
     المنتجات: {{3}}

     تقدر تتابع طلبك خطوة بخطوة من هنا:
     {{4}}
     ```
   - لو طلب أمثلة: `محمد` و `10234` و `باور بانك 20000` و `https://track.zerocut.shop/track/10234`
   - **Submit**، واستنى الموافقة (من دقايق لساعات).
7. **التوكن الدائم:** https://business.facebook.com/settings ← **Users ← System users** ← **Add** (دور Admin) ← **Assign assets**: التطبيق وحساب واتساب ← **Generate new token** ← اختار التطبيق، وصلاحيات `whatsapp_business_messaging` و `whatsapp_business_management`، والمدة **Never**. انسخ التوكن (بيظهر مرة واحدة بس).
8. **في Supabase:** **Edge Functions ← Secrets** ← ضيف:
   - `WHATSAPP_TOKEN` = التوكن
   - `WHATSAPP_PHONE_NUMBER_ID` = الـ Phone number ID
9. اعمل طلب تجريبي برقمك، وافتح جدول **`whatsapp_log`** في Supabase. لو `status` = `sent` يبقى تمام، ولو `failed` السبب مكتوب في `detail`.

> - الرسالة بتتبعت **للطلبات الجديدة بس**، مرة واحدة، ومش بتتبعت للطلب اللي جاي ملغي.
> - لو الإرسال فشل، الطلب بيتسجل عادي. الواتساب عمره ما بيوقف استقبال الطلبات.
> - أرقام مصر (`01xxxxxxxxx`) بتتحوّل لوحدها لـ `201xxxxxxxxx`.
> - لو غيّرت اسم القالب أو لغته، ضيف `WHATSAPP_TEMPLATE` أو `WHATSAPP_TEMPLATE_LANG` في Secrets. ولو لينك الموقع مختلف، ضيف `TRACK_SITE_URL`.
> - ⚠️ التوكن ده سر: يتحط في Supabase Secrets بس، أوعى تحطه في `config.js` أو أي ملف في الموقع.

---

## 6) تعديل المراحل والداتا من Supabase

من **Table Editor**:
- **`stages`**: المراحل. تقدر تغيّر الاسم (`label`) والوصف (`description`) والترتيب (`position`) والأيقونة (`icon`)، والتغيير بيظهر في الموقع علطول.
  الأيقونات المتاحة: `clipboard`, `box`, `gear`, `shield`, `package`, `truck`, `home`, `check`.
- **`orders`**: الطلبات. لو غيّرت `stage` بإيدك، اكتب الاسم الإنجليزي (`key`):

  | `stage` | اللي بيظهر للعميل |
  |---|---|
  | `received` | تم استلام الطلب |
  | `preparing` | جاري التجهيز |
  | `manufacturing` | جاري التصنيع |
  | `quality` | فحص الجودة |
  | `completed` | تم الانتهاء |
  | `shipping` | جاري الشحن |
  | `delivered` | تم التوصيل |

- **`stage_history`**: تاريخ المراحل. بيتملي **لوحده**، فماتعدّلش فيه.
- **إلغاء طلب من هنا:** حط وقت في عمود `cancelled_at` في جدول `orders`. ولو فضّيته (NULL) الطلب يرجع.
- **`whatsapp_log`**: كل رسالة واتساب اتبعتت أو فشلت.

---

## 7) تجربته على جهازك

1. نزّل **Node.js** (نسخة 20 أو أحدث) من https://nodejs.org
2. جوه فولدر `order-tracking` شغّل:
   ```bash
   npm start
   ```
3. افتح http://localhost:3000 و http://localhost:3000/admin

الموقع هيتصل بـ Supabase الحقيقي بتاعك، حسب القيم اللي في `public/config.js`.

**الاختبارات** (`npm install` وبعدين `npm test`) بتجرب قواعد الحماية على داتابيس Postgres **للتجربة بس**، لأنها بتمسح الجداول.
حط رابطها في `TEST_DATABASE_URL`، و**أوعى تحط رابط Supabase الحقيقي**.

---

## 8) الأمان

- العميل (الزائر) **مايقدرش يقرا جدول الطلبات**. بيقدر بس يسأل عن رقم طلب واحد (دالة `track_order`)، وبيرجعله حالة الطلب من غير الاسم أو الموبايل.
- **الأدمن بس** (اللي في جدول `admins`) يقدر يشوف الطلبات أو يضيف أو يعدّل أو يحذف. ده متطبّق بقواعد **Row Level Security** جوه Supabase.
- لو أرقام الطلبات متسلسلة (10234، 10235...)، أي حد ممكن يجرب أرقام ويشوف مرحلة طلبات تانية. ده سبب إن الصفحة مش بتعرض أي بيانات شخصية.
- **الخطة المجانية في Supabase:** المشروع ممكن **يتوقف مؤقتاً** لو مفيش أي نشاط عليه حوالي أسبوع. بترجّعه بضغطة **Restore**، والبيانات مش بتضيع.
- **نسخة احتياطية:** من **Table Editor ← Export to CSV**.

---

## هيكل الملفات

```
order-tracking/
├── public/              ← ده الموقع كله (اللي بيترفع على Cloudflare)
│   ├── config.js        ← ⭐ إعدادات Supabase واسم المتجر (عدّل ده)
│   ├── index.html       ← صفحة العميل
│   ├── track.js
│   ├── admin.html       ← لوحة التحكم
│   ├── admin.js
│   ├── common.js        ← الاتصال بـ Supabase
│   ├── styles.css
│   ├── vendor/supabase.js ← مكتبة Supabase (نسخة ثابتة)
│   ├── _redirects       ← عشان لينكات /track/رقم تشتغل
│   └── _headers         ← إعدادات أمان للمتصفح
├── supabase/
│   ├── schema.sql       ← الجداول وقواعد الحماية (بتشغّله في Supabase)
│   └── functions/easyorders-webhook/index.ts ← بتستقبل الطلبات من EasyOrders
├── test/                ← اختبارات الحماية واستقبال الطلبات
└── dev-server.js        ← لتجربة الموقع على جهازك بس
```
