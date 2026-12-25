```bash
git branch -m fix/login
```

الأمر ده بيغيّر اسم الفرع اللي إنت واقف عليه.

لو كنت عملت push للفرع بالاسم القديم، الـ remote مش هيتغير لوحده. ساعتها ارفع الاسم الجديد وامسح القديم (غيّر `old-name` للاسم القديم):

```bash
git push -u origin fix/login
git push origin --delete old-name
```
