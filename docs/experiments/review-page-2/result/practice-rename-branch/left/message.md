لو انت واقف على الـ branch نفسه:

```bash
git branch -m fix/login
```

ولو كنت رافع الاسم القديم على الـ remote قبل كده:

```bash
git push -u origin fix/login
git push origin --delete old-name   # بدّل old-name بالاسم القديم
```

الأمر التاني بيمسح الـ branch القديم من الـ remote، فاتأكد إن محدش تاني شغال عليه ومفيش PR مفتوح منه.
