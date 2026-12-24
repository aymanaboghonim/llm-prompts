Run this while on the branch:

```bash
git branch -m fix/login
```

If the old branch was already pushed, the remote keeps the old name. To update it, push the new one and delete the old one:

```bash
git push -u origin fix/login
git push origin --delete <old-name>
```
