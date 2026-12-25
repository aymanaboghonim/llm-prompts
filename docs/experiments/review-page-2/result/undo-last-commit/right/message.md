اكتب ده:

```bash
git reset --soft HEAD~1
```

ده بيلغي آخر commit، وكل التغييرات اللي كانت فيه بتفضل staged. ملفاتك نفسها مش بتتغير، وبما إنك ماعملتش push فمفيش مشكلة.

- لو عايز تعمل الـ commit تاني بنفس الرسالة القديمة بعد ما تكمل تعديلاتك: اعمل `git add` للتعديلات الجديدة، وبعدين `git commit -c ORIG_HEAD`.
- لو الـ commit ده هو أول commit في الـ repo، فـ `HEAD~1` هيطلع error. ساعتها استخدم `git update-ref -d HEAD`.
