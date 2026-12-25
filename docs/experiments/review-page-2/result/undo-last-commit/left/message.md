لإلغاء آخر commit مع إبقاء التغييرات staged:

```bash
git reset --soft HEAD~1
```

- `HEAD~1` معناها ارجع commit واحد للخلف.
- `--soft` بتحرّك الـ branch بس، ومابتلمسش الـ staging area ولا ملفاتك.

بعدها `git status` هيوريك التغييرات جاهزة للـ commit تاني.

لو ده أول commit في الـ repo، `HEAD~1` مش موجود والأمر هيفشل. استخدم بداله:

```bash
git update-ref -d HEAD
```
