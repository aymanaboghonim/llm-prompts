```bash
git branch -m fix/login
```

الأمر ده بيغيّر اسم الـ branch اللي إنت واقف عليه.

لو كنت عملت push للاسم القديم قبل كده، الـ remote هيفضل بالاسم القديم، وعشان تحدّثه:

```bash
git push -u origin fix/login
git push origin --delete <old-name>
```
