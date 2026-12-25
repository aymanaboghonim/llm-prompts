```bash
git branch -m fix/login
```

الأمر ده بيغيّر اسم الـ branch اللي إنت واقف عليه حتى لو عملت منه commits.

لو كنت عملت له push قبل كده، الاسم على الـ remote مش هيتغيّر لوحده:

```bash
git push -u origin fix/login
git push origin --delete old-name
```

حط اسم الـ branch القديم مكان `old-name`. خد بالك إن مسحه من على الـ remote ممكن يقفل أي PR مفتوح عليه.
