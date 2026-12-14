# مزامنة VIP من باتريون إلى VRChat

كل 10 دقائق يسحب البرنامج المشتركين النشطين من باتريون، ويكتب أسماءهم في VRChat داخل `vip.txt`.
سكربت `VipGate` في العالم يقرأ هذا الملف من GitHub Pages ويفتح غرفة الـ VIP لهم.

- **تلقائي:** الاشتراك والإلغاء وانتهاء الدفع.
- **يدوي، مرة واحدة لكل مشترك:** تكتب اسمه في VRChat في الـ note حقه في باتريون.

---

## 1) جهّز باتريون

1. افتح https://www.patreon.com/portal/registration/register-clients وسوّ **Client جديد (API v2)**.
2. انسخ **Creator's Access Token**. لا ترسله لأحد ولا تحطه في أي ملف.
3. لكل مشترك VIP: افتح صفحته من Audience في باتريون، وفي خانة **Note** اكتب سطر بهذا الشكل:
   ```
   vrc: اسمه في VRChat بالضبط
   ```
   لو عنده حساب ثاني، أو غيّر اسمه، أضف سطر `vrc:` ثاني تحت الأول. كل الأسطر تنحسب.
   نصيحة: في رسالة الترحيب للـ Tier اكتب: "أرسل لي اسمك في VRChat عشان أفعّل لك الـ VIP".

## 2) سوّ مستودع GitHub

1. سوّ مستودع **Public** جديد في حسابك (مثلاً `dewan-vip`).
   الملف ما فيه إلا أسماء VRChat، والتوكن محفوظ كـ Secret ما يطلع لأحد.
2. ارفع محتويات مجلد `vip-sync` كلها إلى جذر المستودع (`sync_patreon.py` و `vip.txt` و `.nojekyll` ومجلد `.github`).
3. **Settings ← Secrets and variables ← Actions:**
   - في تبويب **Secrets**: أضف `PATREON_TOKEN` = التوكن اللي نسخته.
   - في تبويب **Variables** (اختياري): أضف `VIP_TIERS` = اسم الـ Tier اللي يعطي VIP، مثلاً `VIP`. لو أكثر من واحد افصل بينها بفاصلة. لو تركته فاضي، كل مشترك يدفع يصير VIP.
4. **Settings ← Pages:** خل Source على `Deploy from a branch`، والفرع `main`، والمجلد `/ (root)`.
5. **Actions ← Patreon VIP sync ← Run workflow** عشان تجربه أول مرة.
   في السجل يطلع لك عدد فقط، مثل: `Active patrons: 12 | in VIP tiers: 8 | missing 'vrc:' note: 2 | VIP names: 6`.
   `missing 'vrc:' note` معناها مشتركين ما كتبت لهم اسم في الـ note.

## 3) اربطه بالعالم

في Unity، داخل سكربت `VipGate`، حط في خانة `vipListUrl` هذا الرابط:
```
https://اسم-حسابك.github.io/dewan-vip/vip.txt
```
روابط `github.io` موثوقة في VRChat، فاللاعب ما يحتاج يفعّل Allow Untrusted URLs.

---

## حماية مدمجة
- البرنامج ما يطلب ولا يطبع الإيميلات ولا الأسماء الحقيقية.
- إذا فشل الاتصال بباتريون يتوقف، وتبقى القائمة القديمة.
- إذا طلعت القائمة فاضية فجأة (مثلاً اسم Tier غلط) يرفض يمسح القائمة القديمة.
- العالم يحدّث القائمة كل 5 دقائق. GitHub Pages ممكن يتأخر لين 10 دقائق بعد التحديث.

## تجربة بدون توكن
```
python sync_patreon.py --mock ملف-تجريبي.json --dry-run
```
