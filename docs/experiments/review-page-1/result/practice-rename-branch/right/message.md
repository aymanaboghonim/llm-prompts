`git branch -m fix/login`

This renames only the local branch. If you've already pushed the old name, run `git push -u origin fix/login`, then `git push origin --delete <old-name>` to remove the old remote branch.
