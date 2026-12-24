```bash
git reset --soft HEAD~1
```

This removes the last commit and leaves its changes staged. Anything else you had staged or modified stays as it was.

If that was the repository's very first commit, there's no `HEAD~1`, so use `git update-ref -d HEAD` instead.
