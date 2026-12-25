```bash
git branch -m fix/login
```

الأمر ده بيغيّر اسم الـ branch اللي إنت واقف عليه.

لو كنت عملت push للاسم القديم قبل كده، حدّث الـ remote كمان (بدّل `old-name` بالاسم القديم):

```bash
git push -u origin fix/login
git push origin --delete old-name
```

الأمر التاني بيمسح الـ branch القديم من على الـ remote، فاتأكد الأول إن مفيش حد شغّال عليه ولا PR مفتوح منه.
