وانت واقف على الـ branch:

```bash
git branch -m fix/login
```

لو كنت عملت `push` للاسم القديم قبل كده، حدّث الـ remote كمان (حط الاسم القديم مكان `old-name`):

```bash
git push -u origin fix/login
git push origin --delete old-name
```

السطر التاني بيمسح الـ branch القديم من على الـ remote، فاتأكد إن محدش تاني شغال عليه. ولو فيه PR مفتوح منه، مسحه هيقفل الـ PR، فالأحسن ساعتها تغيّر الاسم من GitHub نفسه.
