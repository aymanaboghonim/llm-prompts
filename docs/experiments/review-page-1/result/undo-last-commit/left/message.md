```
git reset --soft HEAD~1
```

This removes the last commit and leaves all its changes staged. Your files aren't touched.

If that was the repository's very first commit, `HEAD~1` doesn't exist, so use `git update-ref -d HEAD` instead.
